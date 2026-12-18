#!/usr/bin/env python3
"""The revision loop — spec, draft, check, revise flagged lines, re-check.

CLAUDE.md has specified this since the first commit and it has never been
built. It is the thing that makes the rest of the project usable for writing
rather than for measuring.

WHAT THIS IS NOT

It does not generate text. "The model proposes; these tools grade" is the whole
architecture, so this module produces a BRIEF and then VERIFIES a response. A
caller — an MCP client, a person, a model — does the writing. Nothing here
writes a line of verse.

THE THREE RULES IT ENFORCES

1. **The model never self-certifies.** `verify()` decides whether a revision is
   accepted, by re-running the checks. A revision that claims to fix line 4 is
   accepted only if line 4's finding is actually gone.

2. **A revision may not introduce a new defect.** This is the one a naive loop
   always breaks: a model told "line 4's rhyme is weak" rewrites line 4, fixes
   the rhyme, and silently breaks the metre or repeats a word from line 2.
   `verify()` diffs the finding sets and rejects a net-negative revision even
   when the targeted finding is gone.

3. **THE BRIEF PUSHES AWAY FROM THE OPTIMUM.** Doctrine 9, and the reason this
   module is not trivial:

       "Optimizing toward the phonetic maximum is the slop direction. Handing a
       model 'L2-L4 below theta' makes it reach for the highest-scoring rhyme,
       which is the most predictable one. A revision protocol must push away
       from the optimum: pass the band, but not by taking the modal candidate."

   So when a rhyme needs fixing, the brief does not say "make it rhyme better".
   It supplies the candidate field, and then NAMES ~~THE MOST FREQUENT MEMBERS
   OF THAT FIELD~~ THE MOST PREDICTABLE MEMBERS OF THAT FIELD AS FORBIDDEN, in
   two tiers: tier 1 bans the same-spelled class without limit, and tier 2
   bans at most `modal_exclusion` differently-spelled partners, ranked by the
   song-corpus conditional and EVIDENCE-GATED since 2026-09-25 (`ff740121`,
   written 2026-09-24 as the ban-repair panel's candidate A): only partners
   the song table has seen realised as the call's rhyme can enter it
   (`MISSING.md` M-310). Struck 2026-09-25: "most frequent" had been false
   since 2026-08-11, when the ranking became the conditional, and the struck
   sentence survived the gate's own rewrite of the comments below it. Passing
   the band by taking `fire`/`desire` is exactly the failure the whole quality
   layer was built to detect, and a revision loop that recommends it would
   manufacture the slop the floor rejects.

   `verify()` enforces the exclusion: a revision that lands on a modal
   candidate is REJECTED even though it passes the band.

WHAT IT IS GRADED AGAINST — and the defect that was here until 2026-08-11

`brief(lines, scheme)` and `verify(before, after, scheme, targeted)` took
`scheme` as a LETTER STRING and nothing else, which put this module in direct
contradiction with doctrine 2. The doctrine says the pairwise graph is the
primary object, that letter schemes are LOSSY PROJECTIONS of it, and that
maximal cliques may OVERLAP — giving structures with NO LETTER REPRESENTATION
AT ALL. So the loop could grade only the projections the doctrine calls lossy,
and the projection is exactly the thing that sometimes does not exist.

Both halves reproduce on any real draft whose rhyme graph's maximal cliques
overlap: `partition` reports NO LETTER SCHEME EXISTS, and `brief` on the same
file with no scheme declared reports "nothing flagged" — not because the
draft is clean, but because nothing was mandated for it to violate.
NOTHING WAS MANDATED,
so it passed VACUOUSLY — doctrine 20 in a new place, inconclusive by
construction dressed as a pass. A grader whose answer to "check this against
nothing" is "looks fine" is worse than no grader, because it prints a
certificate.

So the loop now grades against a `quality.schemes.Mandate`, which a caller may
declare as a letter string, a list of line groups, a `Cover`, or a canonical
RGS code — and which REFUSES when it is handed none of them. The letter string
survives as one input among four, correctly labelled as the lossy one.

Read `quality/schemes.py` for what a mandate MEANS on an overlapping cover.
The short version, because it is a declaration and not a detail: a line in k
groups must answer ALL k of them, and every finding says which group it is
about.
"""

import collections
import contextlib
import copy
import hashlib
import os
import sys
from dataclasses import dataclass, field, replace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from lyric_harness import (NEAR_RELATIONS, NO_ANCHOR,  # noqa: E402
                           RHYME_RELATIONS, THETA_COLLISION,
                           CandidateEngine, Declaration,
                           Lexicon, admits, best_score, bron_kerbosch,
                           line_anchors, line_readability, readability_records,
                           refusals_for_pairs, spans_note, spelled_rime,
                           theta_for, admitted_relations, admits_decl,
                           relation_label, ADMITTABLE_RELATIONS)
from quality import fit as FT  # noqa: E402
from quality import grid as GR  # noqa: E402
from quality import frequency as FREQ  # noqa: E402
from quality import letter_sound as _LS  # noqa: E402
from quality import readability as RD  # noqa: E402
from quality import sentencehood as SH  # noqa: E402
from quality import schemes as SC  # noqa: E402
from quality import slots as _SL  # noqa: E402
from quality.floor import Finding, SlopFloor  # noqa: E402
from quality.schemes import Mandate, NoMandate  # noqa: E402

#: `Mandate` and `NoMandate` are re-exported: a caller of this loop should not
#: have to import two modules to declare what a draft is held to, or to catch
#: the refusal when it declares nothing.
__all__ = ["Brief", "Mandate", "NoMandate", "ReviseDeclaration", "Reviser",
           "COLLISION_FINDINGS", "RHYME_FINDINGS", "SATISFACTION_FINDINGS",
           "THETA_COLLISION", "draft_fingerprint"]


def _end_key(word):
    """-> an end word as the rhyme judge reads it: typographic apostrophes
    folded, lower case, edge punctuation and quote marks stripped (the fold
    `lyric_harness.line_anchors` applies). The pair bans look their words up
    by this key, so they ask about the same word the judge heard."""
    from lyric_harness import fold_apostrophes
    return fold_apostrophes(str(word or "")).lower().strip("'\".,;:!?()[]")


#: Findings that mean "this line's RHYME needs replacing". Each earns a
#: candidate field with the modal region excluded.
#:
#: NO COLLISION CODE IS IN HERE, AND THAT IS A DECISION RATHER THAN AN
#: OVERSIGHT — see `Reviser.brief`'s "WHY A COLLISION EARNS NO FIELD".

RHYME_FINDINGS = {"SCHEME_VIOLATION", "CLICHE_PAIR", "PREDICTABLE_RHYME",
                  "SHARED_SUFFIX", "REPEAT_IN_VERSE", "MODAL_RHYME",
                  "HOMEOTELEUTON"}


def held_note_standing(codes):
    """-> the standing a mandate line prints for a group whose pair HOLDS and
    carries a NOTE (`Brief.noted_groups`).

    Since 2026-10-27 (the owner's end-of-day plan on #519, D6) a note never
    asks for a word to change: the pair holds and the word stays. Until then
    this said the loop "still asks to change" it. `Brief.__str__` and the
    `brief` verb's report print this; the writer prompt
    (`quality/propose.py`, which imports nothing from here) says the same in
    its own words.
    """
    return f" — HOLDS as written (NOTE {', '.join(tuple(codes))})"

#: What the letters in a rule row stand for. One sentence, printed in every
#: row, so a row reads on its own wherever a renderer puts it.
RULE_LEGEND = ("where N and M are any two lines of the group, N first, P is "
               "the part of line N the rule reads and Q the part of line M")


def declared_rule_rows(mandate, promote=True):
    """-> {group label: (row, ...)}: the rule each group with a declared
    relation is graded by, one printable row for each relation it requires.
    A group under the default obligation (at least one relation) is absent.

    THE REVISE QUESTION GAVE A WEAKER RULE THAN THE GRADER USES (bug hunt
    2026-11-20, finding 2). A group that declares a type is graded by that
    type's rule, and the question said only that the line "must stand in at
    least one relation with" its partners; the rule appeared nowhere in it. A
    writer told that sent an ordinary rhyme and was rejected again. It is
    the same shape as a return printed as "must rhyme" (`return_groups`).

    The clauses are `quality.plan.type_rule`'s, the ones the plan brief
    prints as "must satisfy rule R<n>", so the planner and the revise
    question state one rule in one wording. The row is built HERE, whole,
    and carried on the `Brief` (`group_rules`): `quality/propose.py` imports
    nothing from this module, and two renderers each wording the row would
    be two statements of it.

    THE ROW STATES THE RULE AS THE GRADER JUDGES IT (2026-11-22, from the
    planner owner's read of these rows). Two rows did not:

    - A type that reads a line's end is graded under the row
      `relations.declared_pair_schema` returns, which also takes a last
      syllable promoted to stress when `promote` (the reviser's
      `_promote()`) is true. The row was worded from the registry type
      itself, said "from its last stressed syllable", and so ruled out a
      pair the grader accepts.
    - A declared class (`class:RHYME`) got "P and Q stand in the declared
      relation class:RHYME": an internal id, and no rule. Its clauses are
      `quality.plan.class_rule`'s.

    A name in the `type:` namespace still gets the sentence the plan brief
    gives it. Its judge is not the registry type of the same name
    (`schemes._resolve_relation`), and nothing words a named type's cell
    yet, so no rule is printed that the grader does not use.
    """
    relations_of = getattr(mandate, "relations_of", None)
    if relations_of is None:
        return {}
    from quality.plan import class_rule, type_rule       # noqa: PLC0415
    from quality.relations import (REGISTRY,             # noqa: PLC0415
                                   declared_pair_schema)
    from quality.rhyme_types import CLASS_RELATIONS      # noqa: PLC0415
    out = {}
    for k, label in enumerate(mandate.labels):
        rows = []
        for name in relations_of(k):
            bare = (name.split(":", 1)[1] if name.startswith("schema:")
                    else name)
            sch = REGISTRY.get(bare)
            if sch is not None:
                shown, clauses = bare, type_rule(
                    declared_pair_schema(sch, promote=promote))
            elif (name.startswith("class:")
                  and name.split(":", 1)[1] in CLASS_RELATIONS):
                shown, clauses = class_rule(name)
            else:
                shown, clauses = name, [f"P and Q stand in the declared "
                                        f"relation {name}"]
            rows.append(f"RULE of group {label} ({shown}), {RULE_LEGEND}: "
                        + "; ".join(clauses) + ".")
        if rows:
            out[label] = tuple(rows)
    return out


#: Findings whose PRESENCE records that a requirement or a licence HOLDS.
#: Everything else in the finding set names something WRONG, so its
#: disappearance is a repair; these name something RIGHT, so their
#: disappearance is a REGRESSION and can never be one.
#:
#: `verify()` diffed every code alike until 2026-08-14, which paid a
#: revision for breaking a chorus. Measured, on a four-section blueprint
#: whose two chorus instances are verbatim, changing one interior word of a
#: chorus line the mandate leaves free:
#:
#:     accepted : True
#:     fixed    : [(0, 'RETURN_LOCKED')]
#:     new_flags: []          new_notes: []
#:     reasons  : ['fixed 1, introduced 0, changed only [7]']
#:
#: `RETURN_LOCKED` is `grid.py` saying "every chorus return is verbatim in
#: an identical slot". The revision destroyed that, and destroying it was
#: the entire evidence that the revision fixed anything.
#:
#: THE DECLARED HALF WAS NEVER EXPOSED, and saying so is the point of
#: naming the population: break a return the writer DECLARED with
#: `schemes.Return(verbatim=True)` and `returns_check` raises
#: `RETURN_NOT_VERBATIM`, a FLAG, which the net-new gate rejects on. Only
#: the CONVENTION-measured half is reachable, because `grid.py`'s only flag
#: is `HOOK_ABSENT` -- so this is the doctrine 96 region, where a writer may
#: depart and the harness may not fail them for it.
#:
#: WHICH IS WHY BREAKING ONE IS DISCLOSED AND NOT REJECTED. A revision that
#: repairs a real flag and incidentally ends a strophic return is accepted,
#: and says so. A revision whose ONLY accomplishment is ending one now
#: reports "nothing was fixed", because nothing was.
#:
#: `MANDATE_EXCUSED_BY_OVERLAP` is deliberately NOT here: it records a pair
#: that FAILED its group and was excused, so its disappearance means the
#: pair stopped failing, which is a real repair. The test is what the
#: finding's own message asserts about the draft, not whether it is a note.
SATISFACTION_FINDINGS = {"REFRAIN_REPEAT", "RETURN_LOCKED", "RADIF_LICENSED"}

#: What a band-passing pair that shares no mandated group can BE.
#: One code said all of it until 2026-08-11 and its message said "rhyme" for
#: every one of them; doctrine 3 says identity is not rhyme and a near-relation
#: is not rhyme, and doctrine 24 says a rule that would delete a category must
#: relabel instead. Measured on this repo's two songs: of 38 collisions, 15
#: (39.5%) are ASSONANCE — pairs THIS MODULE'S OWN `grade()` calls a violation
#: when they are mandated — and 8 are REPEAT. So the single code was making a
#: claim the same module contradicts three functions away.
#:
#: `COLLISION_UNDECLARED` IS THE FOURTH AND IT IS NOT A RELATION — it is the
#: MANDATE'S OWN ANSWER, added 2026-08-13. The first three all assert that the
#: mandate had something to say here and this pair is outside it ("share no
#: mandated group"); a mandate with a declared `Mandate.scope` says of some
#: lines that it does not speak about them AT ALL, and `Mandate.requirement`
#: answers `UNDECLARED` — "cannot tell" — rather than `FREE`. It is a member of
#: this set because it IS a collision report and a caller partitioning findings
#: into collisions and non-collisions must not lose it; it is a separate CODE
#: because the other three name a defect-or-not on a question that was asked.
COLLISION_FINDINGS = {"SCHEME_COLLISION", "NEAR_COLLISION",
                      "REPEAT_ACROSS_GROUPS", "COLLISION_UNDECLARED"}

#: What a timing-only flag (`fit.TIMING_ONLY`) tells the writer (bug hunt F8,
#: the owner's ruling 2026-11-21). It is filed on the whole song, so no line
#: is asked to change for it.
TIMING_ONLY_ADVICE = ("The timing declared for this must change: where the "
                      "line starts, or how long it runs. No change to the "
                      "words clears it.")

#: `quality/grid.py` function refusals whose question has NO SUBJECT in what
#: the writer declared: a function declared once cannot return, an undeclared
#: one has no instance, a bridge with no verse has nothing to contrast with,
#: and "is the title in the hook" asks nothing of a song that declared no
#: title. They are still disclosed as coverage rows (`not_requested`), but
#: they do not withhold certification -- every other function refusal (an
#: undeclared hook under a declared chorus, an unreadable end word, a missing
#: rhyme key) is a requested question left unjudged and does (report Q20).
NO_SUBJECT_REFUSALS = frozenset({"SINGLE_INSTANCE", "FUNCTION_UNDECLARED",
                                 "NO_COMPARATOR", "REPRISE_SIDE_UNDECLARED",
                                 "TITLE_UNDECLARED"})

#: What the `function:draft` coverage row says when NO section declares a
#: function, so the song-function questions were never put (issue #676,
#: owner's word 2026-11-15). The row used to carry a status and nothing
#: else, which a reader of a draft with section headings took for "checked".
#: A heading names a section. It declares nothing. One sentence for both
#: ways of getting here: no blueprint at all, or a blueprint none of whose
#: sections declares a function.
_SECTION_TYPES_NOT_CHECKED = (
    "section types were not checked: no section is declared as a verse, "
    "chorus or any other type, and a heading is only a label. A blueprint "
    "that gives each section a function asks these checks")

#: Score at or above which two lines that share NO group are reported as an
#: unintended rhyme. IMPORTED from `lyric_harness` since 2026-08-16 rather
#: than re-declared here: this comment already said "the two must not
#: drift" and a second `= 0.9` is not a mechanism, it is a promise. The SET
#: this module reports is still exactly `check_scheme`'s, and now it cannot
#: stop being. Re-exported below so every existing `from quality.revise
#: import THETA_COLLISION` keeps working (doctrine 58 — typing a finding is
#: not moving a threshold, and neither is moving where it is written).


def draft_fingerprint(lines):
    """-> 12 hex chars identifying WHAT was graded. md5 over the joined lines.

    A report that prints counts and verdicts but nothing identifying its
    input produces figures that cannot be tied back to their draft by anyone
    holding only the output. That is not hypothetical: on 2026-08-16 a
    41-line fixture was graded in place of the 41-line song a RESULTS
    document is about, the 41-character mandate bound cleanly to the wrong
    draft, and the run returned a complete, plausible report whose
    `collisions 69` was then recorded as a drift in a figure that had never
    moved (`BACKLOG.md` §4.7, `RESULTS_REVISION_LOOP.md`'s ledger). A length
    that matches is not an identity that matches, and nothing in the output
    could show it. Every report surface now prints this fingerprint beside
    its line count, so a pinned figure NAMES the text it came from and two
    same-length drafts are distinguishable on the page.

    THE HASH IS OVER THE LINES AS THE GRADER RECEIVED THEM — `"\\n".join`,
    UTF-8 — not over the file: a loader that strips markers or a caller that
    filters blanks has already changed the graded population, and the
    fingerprint must answer for what was GRADED, not what was on disk
    (doctrine 91: a count is a coordinate of the rendering; the input is a
    coordinate of the count). md5 because this is an IDENTITY CHECK against
    accident, not an integrity check against an adversary — the repo already
    speaks md5 for exactly this use (`c9b9e7bf4bd2` and kin) — and 12 hex
    chars because that is the citation width those records established.
    Doctrine 58 note: 12 is a written-down width; anyone re-deriving a
    fingerprint by hand must truncate to the same 12 or the comparison fails
    in the direction that LOOKS like a wrong draft.

    THE IDENTITY IS THE PAIR (line count, hash), NOT THE HASH ALONE, and
    every surface prints both — measured, not assumed: `"\\n".join` is not
    injective over line LISTS, so `["one line\\nsecond line"]` and
    `["one line", "second line"]` hash identically and differ only in the
    count printed beside it (probe: both give `83de3eefe6d4`; 1 line(s) vs
    2 line(s)). Unreachable from any CLI surface — every loader splits on
    newlines, so no element can carry one — but a direct library caller can
    construct it, and a rule with a known collision that relies on a second
    printed field must SAY so where the rule is stated. The alternative (a
    length-prefixed join making the hash injective) was considered and
    rejected: it would break the one property the incident showed matters,
    that a reader can re-derive the hash BY HAND from the stated rule.
    """
    return hashlib.md5(
        "\n".join(lines).encode("utf-8")).hexdigest()[:12]


@dataclass
class ReviseDeclaration:
    """Coordinates of the loop, declared so a disagreement lands in one."""
    #: ~~How many of the band-passing candidates, ranked by FREQUENCY, are
    #: forbidden as modal.~~ REWRITTEN 2026-09-24 (`MISSING.md` M-310): the
    #: CEILING on tier 2 of the two-tier ban — at most this many of the
    #: DIFFERENTLY-spelled band-passing candidates are forbidden as modal
    #: (tier 1, the same-spelled class, is unbounded and never read this).
    #: The struck sentence was wrong twice. "Ranked by FREQUENCY" had been
    #: false since 2026-08-11: the ranking is the song-corpus CONDITIONAL
    #: (how often the song table realised the word as the call's rhyme
    #: partner), with `lex.freq_rank` only as tie-break and backoff. And the
    #: head held this many whenever the field had that many members,
    #: because the backoff filled the slots the table could not — words it
    #: had never seen answer the call (`it`/`is`/`in`/`this` for `thing`).
    #: The head is now EVIDENCE-GATED (`Reviser._rank_field_compute`): only
    #: a partner with a realised count above zero can enter it, so a thin
    #: table gives a SHORTER head and a call the table has never seen an
    #: EMPTY one. This is doctrine 9 as a number. Raise it to push
    #: harder away from the obvious; set it to 0 to disable the rule and get a
    #: loop that optimises toward the phonetic maximum, which is the slop
    #: direction and is why 0 is not the default.
    #: REPINNED 2026-11-22 (owner's ruling): ~~6~~ 3. Tier 2 now bans at most
    #: the three most predictable differently-spelled partners. The ranking
    #: and the evidence gate are unchanged, so the new head is the first
    #: three words of the old one, in the same order; only where it stops
    #: moved. Tier 1 stays without limit.
    #: `test_writing_rhyme_bans.test_differently_spelled_head_is_the_top_three`
    #: holds that on call words drawn by seed from the song table.
    modal_exclusion: int = 3
    #: candidates offered per flagged rhyme, after the modal ones are removed
    offered: int = 24

    #: WHICH NOTE CODES THE LOOP KEEPS WORKING ON, beyond the flags it always
    #: pursues. ~~EMPTY IS THE DEFAULT and reproduces every run this loop has
    #: ever made.~~ STRUCK 2026-08-17: empty now ADDS nothing, and is no
    #: longer a way to run without pursuit — `quality/loop.py` unions this
    #: set with its own `MANDATORY_PURSUE` (owner's standing order; see the
    #: constant), so `MODAL_RHYME` is pursued on every run and no value of
    #: this field can switch that off. This field is the ADDITIVE half only.
    #: SINCE 2026-10-04 the mandatory set is EMPTY (owner's ruling), so this
    #: field is the whole of pursuit again: empty pursues nothing beyond flags.
    #:
    #: THE DEFECT THIS EXISTS FOR, found by writing a song through the loop.
    #: `MODAL_RHYME` and `PREDICTABLE_RHYME` are in `RHYME_FINDINGS`, so
    #: `brief()` hands a line carrying one a COMPLETE candidate field with the
    #: modal words marked FORBIDDEN — the machinery to fix them is built and
    #: reachable. And both are NOTES, while every stop condition in
    #: `quality/loop.py` reads `severity == "flag"`, so the loop declared
    #: SUCCESS and stopped before ever asking. MEASURED on a 33-line draft:
    #: `revise` converged after ONE answer and reported SUCCESS; `song` on the
    #: byte-identical draft reported four `MODAL_RHYME` and
    #: `PREDICTABLE_RHYME` at 3 of 3, 100% of pairs above 0.90. Doctrine 9 is
    #: this project's central claim and its own loop could not enforce it.
    #:
    #: A DECLARED COORDINATE AND NOT A PROMOTION. Re-typing `MODAL_RHYME` as a
    #: flag was the wrong fix twice over: doctrine 7 says a floor may not
    #: order the region it already passed, and a pair that rhymes IS inside
    #: that region; and `verify()`'s gate reads flags, so a promoted note
    #: would start REJECTING revisions for introducing one — the exact
    #: regression `new_flags` was split out to end.
    #:
    #: SO PURSUING CHANGES WHAT THE LOOP ASKS FOR AND NEVER WHAT IT REJECTS.
    #: `verify()` is untouched and still gates on `new_flags` alone. The pair
    #: composes into doctrine 9 end to end: the loop now ASKS for a non-modal
    #: word, and `verify()`'s pre-existing `modal_taken` rejection refuses an
    #: answer that takes one.
    pursue: frozenset = frozenset()

    #: HOW DEEP INTO THE SCORE-ORDERED POOL THE FIELD IS READ. `None` is the
    #: COMPLETE pool and is the default. This was a bare `n=200` inside
    #: `_field` — an undeclared literal that decided (a) which words the
    #: modal exclusion forbids, (b) which words are offered, and (c) whether
    #: a pivot reports its conjunction unsatisfiable. Measured on this repo's
    #: own song (`quality/RESULTS_REVISION_LOOP.md` §3): the modal-6 differs
    #: between depth 200 and the complete pool on 10 of 11 of the song's call
    #: words, and at depth 200 the pivot at L1/L14/L34 printed NO JOINT
    #: CANDIDATE — "the mandate, not the line, is what needs revising" —
    #: while six words answer all five of its calls. Doctrine 58/91: a count
    #: is a coordinate of a setting, and this one was never written down.
    field_depth: int = None

    #: WHICH PREDICATE DEFINES THE FIELD. "grader" is what `grade()` requires
    #: of a default mandated pair: the pair stands in an admitted coarse
    #: relation at its cut, or in any registry schema at the two line ends
    #: (`Reviser._field_one`). "scalar" is the
    #: scalar alone, which is what `_field` used to do, and it puts the brief
    #: in disagreement with the verdict that follows it: 17.3% of the words
    #: offered on this song's flagged lines were ones `grade()` rejects, so
    #: taking one MANUFACTURES the violation the brief was written to remove
    #: (doctrine 3/24 — a NEAR_RELATION is a named member of the taxonomy and
    #: it is not a rhyme). "scalar" stays reachable so the defect is
    #: demonstrable rather than a sentence nobody can check (doctrine 84,
    #: same argument as `modal_exclusion=0`); it is not the default.
    field_band: str = "grader"

    #: How many full write-check-fix ROUNDS `quality/loop.py` may run. None,
    #: the default, sets no round limit: the loop keeps going while rounds
    #: fix something and stops on SUCCESS or when a round fixes nothing
    #: (NO_PROGRESS). A number is the caller's own declared budget.
    max_rounds: int | None = None
    #: a revision is rejected if it introduces MORE new findings than it fixes
    allow_net_new: int = 0

    #: TIER 1's retry budget, per flagged line, per round. `quality/loop.py`
    #: proposes a replacement, and if `verify()` rejects it, tries again —
    #: up to this many times — before moving on to the next flagged line
    #: rather than exhausting the whole candidate field on one.
    attempts_per_line: int = 3
    #: TIER 2's search width. A joint-conflict pivot is backtracked by trying
    #: a NEW word for the anchor line and seeing whether the pivot's OTHER
    #: groups then have a non-empty field — this is the number of anchor
    #: candidates AND the number of pivot candidates per anchor tried before
    #: giving up on one 2-member group and moving to the next. Bounded
    #: because the search is O(width^2) `joint_field`/`modal_field` calls per
    #: group, not because a wider search is wrong.
    backtrack_width: int = 5

    #: WHAT A MANDATE MEANS WHERE THE GROUPS OVERLAP. "conjunctive" — a line
    #: in k groups must answer ALL k. "disjunctive" — answering one of them
    #: excuses the rest. The argument for the default is in schemes.py, and
    #: the short form is that the disjunctive reading gets WEAKER the more
    #: structure you declare, which is the vacuous pass this module exists to
    #: close. The alternative stays reachable so the choice is measurable
    #: rather than settled by fiat (the shape of doctrine 82/84).
    #:
    #: "disjunctive" is read PER LINE, which is how the sentence above is
    #: written: EVERY line of a failing pair must answer another of its OWN
    #: groups before the pair is excused, so a line in exactly one group is
    #: never excused from it. See `grade()` for the predicate and
    #: `test_revise.py` test 31 for what reading it per PAIR did instead.
    overlap_rule: str = "conjunctive"

    #: An identical end word inside a mandated pair. "allowed" (the default
    #: since 2026-11-20, the owner's ruling: a word may rhyme with itself, as
    #: identical rhyme) charges nothing for the identity: the pair is judged
    #: under its group's relation like any other pair, and a mandate that
    #: DECLARED the repeat a violation keeps that requirement. "refrain"
    #: licenses it with a note saying the licence was DECLARED and not earned
    #: by measurement. ~~"unlicensed"~~ (doctrine 3's old reading: an
    #: identical end word inside a mandated pair is a violation) was REMOVED
    #: 2026-11-20 by the owner's ruling, and is refused by name below so no
    #: caller gets it silently.
    repeat_licence: str = "allowed"

    #: Anchor promotion used by the grader. Defaults to the spine's
    #: `Declaration.final_promotion` so this module reproduces `check_scheme`
    #: pair for pair; naming it here means the derived-cover path can use the
    #: SAME setting, which is what makes a derived cover an exact fixed point
    #: of this grader rather than approximately one.
    promote: bool = None

    #: WHERE A WHOLESALE COLLISION BETWEEN TWO GROUPS IS REPORTED. "report" —
    #: when EVERY cross pair of two disjoint mandated groups is a collision
    #: AND the union would satisfy the mandate as one group, the loop says
    #: that once, about the MANDATE, instead of N times about N lines.
    #: "off" — every edge is reported on its own line, which is what this
    #: module did until 2026-08-11 and which is kept reachable so the defect
    #: is demonstrable rather than a sentence nobody can check (doctrine 84,
    #: the same argument as `modal_exclusion=0` and `field_band='scalar'`).
    #:
    #: It ABSORBS AND NEVER ADDS: a merge is only reported over edges the
    #: loop was already emitting, so no setting of this makes the loop say
    #: something about a pair it was previously silent on. That guard is not
    #: cosmetic — without it the rule fires on two DECLARED groups whose end
    #: words happen to satisfy the mandate jointly and are NOT collisions,
    #: and the loop would be volunteering an opinion about a rhyme the
    #: writer did not make on a draft that otherwise passes clean.
    group_merge: str = "report"          # "report" | "off"

    def __post_init__(self):
        # REFUSED BY NAME (owner's ruling, 2026-11-20): the strict
        # "unlicensed" reading is gone, and a caller still asking for it
        # must hear so rather than silently get "allowed".
        if self.repeat_licence not in ("allowed", "refrain"):
            raise ValueError(
                f"repeat_licence={self.repeat_licence!r} is not a setting: "
                f"use 'allowed' (the default; a word may rhyme with itself) "
                f"or 'refrain'. The strict 'unlicensed' reading was removed "
                f"by the owner's ruling of 2026-11-20.")


@dataclass
class SlotField:
    """The candidate field at ONE of a line's binding places (M-184)."""
    slot: object                 # None (the end) or the `Slot`
    labels: tuple                # the groups that bind this line here
    calls: tuple                 # the words this place must answer
    incumbent: str               # the word there now
    offered: list
    forbidden: list
    violated: bool               # a finding on this line names one of `labels`
    joint_conflict: bool         # 2+ calls here and NOTHING answers them all
    dropped: tuple = ()          # RHYME-typed words the symmetric screen refused
    #: THE PER-CALL FIELDS, computed ONLY when the joint above came back
    #: empty (`MISSING.md` M-202). `((call, (word, ...)), ...)` in `calls`
    #: order, one entry per call that anything answers.
    #:
    #: WHY IT EXISTS. The joint field is a CONJUNCTION over every call at
    #: this place, and `grade()` flags PAIRS. When a mandate binds a line
    #: against partners that do not rhyme with each other, the conjunction
    #: is empty BY CONSTRUCTION while the grader is still flagging one
    #: pair that one ordinary word closes -- so the brief offered nothing
    #: and told the writer the search was finished, on a line whose
    #: violated pair had 40 answers in the pool. Measured 2026-09-03 on
    #: seed 443 L5 (calls `Walk`, `gait`, `here`; only the `Walk` pair
    #: flagged): the joint was empty, and `Talk down at the stair` was
    #: ACCEPTED by `verify()` first try, fixing the SCHEME_VIOLATION and
    #: introducing no flag.
    #:
    #: IT IS A SEPARATE FIELD AND NOT A WIDER `offered` (doctrine 79): a
    #: word here answers ONE call and leaves the others unanswered, which
    #: is a different fact from the joint offer's "answers all of them".
    #: Folding the two into one list would tell the writer a partial
    #: answer is a whole one, and where the unanswered pair currently
    #: HOLDS, taking one is a new flag and a rejection.
    by_call: tuple = ()
    #: WORDS THE BAND ADMITTED AND THE DECLARED RELATION DID NOT
    #: (`MISSING.md` M-204). Its own count, never folded into `dropped`:
    #: that list means "the call word sits in their own modal head", and a
    #: schema refusal is a different fact about a different judge. Empty on
    #: every group that declares no `schema:` relation, which is every
    #: mandate written before relations existed.
    schema_refused: tuple = ()
    #: WORDS THE BAND ADMITTED THAT THE GRADER COULD NOT JUDGE AT THIS PLACE.
    #: Its own count beside `schema_refused` for that field's own reason
    #: (doctrine 79): a DECLARED relation declining to certify a word and the
    #: default judge losing the ABILITY TO COMPARE the pair are two facts
    #: about two judges, and `schema_refused`'s published sentence — "judged
    #: by its group's declared relation" — is false of a group that declares
    #: none. These are the words `declared_offer` drops where the schema route
    #: is OPEN: taking one leaves a satisfying schema undecided, so a pair the
    #: grader can judge today becomes a REFUSAL, and `verify()` rejects the
    #: revision for losing the measurement rather than for breaking a rhyme.
    grader_refused: tuple = ()
    #: Candidates obtained after the ordinary rhyme menu was empty. M-257
    #: introduced an exact-vowel pool; the declared-offer fallback also
    #: searches ranked words and comparator candidates. This count does
    #: not establish vowel identity or which of those pools supplied a word.
    widened: int = 0


@dataclass
class Brief:
    """What a caller is asked to do. Line-scoped, never whole-draft."""
    line_no: int
    text: str
    findings: list = field(default_factory=list)
    #: WHERE IN THIS LINE THE REQUIREMENT BINDS (`quality/slots.py`), and the
    #: field that keeps this brief from naming the wrong word. `None` means
    #: the default slot — the end of the line — which is what every brief
    #: meant before the coordinate existed.
    #:
    #: THE COST OF NOT HAVING IT, which is why it is a field and not a
    #: renderer's guess: `grade()` can flag a binding at a line's HEAD, and
    #: every word in this object — `must_rhyme_with`, the candidate `calls`,
    #: the incumbent — was read off `endwords[x - 1]`. A writer told to fix
    #: L3's opening would have been handed L3's ENDING, its rhyme partners
    #: and a field computed against the wrong call word: one question, two
    #: readings, with the loop acting on the wrong one (doctrine 1). The
    #: loop's own move follows it through `loop.swap_at_slot`.
    slot: object = None
    #: ~~True when this line binds at DIFFERENT places in different groups, so
    #: no single word swap can answer them all. Reported rather than resolved
    #: — the same shape `joint_conflict` has, one axis over: it is a fact
    #: about the MANDATE, and the loop has no move for it.~~ **STRUCK
    #: 2026-09-01 (`MISSING.md` M-184): that reading was inverted.** A line
    #: bound at its end in one group and at its T2 word in another is asked
    #: for TWO words, one per place, and each place is answered by its own
    #: swap — nothing about that is a fact about the mandate. What the old
    #: flag did was send every such line to the "the MANDATE is what needs
    #: revising" sentence while `brief()` intersected the two places' rhyme
    #: fields into one empty list (129 of 155 mandated lines on seed 88291
    #: bind at more than one place, so on a drawn plan this was the
    #: ordinary flagged line). True NOW when more than one of this line's
    #: binding places is VIOLATED, so a single swap at `slot` cannot close
    #: the line; `fields_by_slot` carries the other places' fields.
    slot_conflict: bool = False
    #: ONE FIELD PER BINDING PLACE (M-184): `{slot_key: SlotField}` where the
    #: key is `None` for the line's end and the slot's own spelling
    #: otherwise. `candidates`/`forbidden_modal`/`forbidden_incumbent`/
    #: `joint_conflict` below are the entry at `slot` — the place the
    #: findings on this line name — copied out so every existing reader
    #: keeps its meaning; the dict is for a renderer that has to say what
    #: the OTHER places want and whether they hold.
    fields_by_slot: dict = field(default_factory=dict)
    #: `{label: slot_key}` — where this line binds in each of its groups.
    group_slots: dict = field(default_factory=dict)
    #: Labels violated by this line's findings or an incident graded pair;
    #: empty when neither names a group (e.g. only PREDICTABLE_RHYME),
    #: in which case `slot` is the first group's.
    violated_groups: tuple = ()
    #: THE GROUPS WHOSE PAIR HOLDS AND CARRIES A NOTE: `{label: (note
    #: codes)}` for a group attributed only by NOTE findings and by no flag
    #: and no incident graded violation. Since 2026-10-27 (D6 on #519) such
    #: a group is NOT in `violated_groups`: a note never asks for a word to
    #: change. This is what lets a renderer report the note beside a pair
    #: that HOLDS.
    noted_groups: dict = field(default_factory=dict)
    #: The labels of the groups that bind at `slot` — the groups a tier-2
    #: backtrack may rewrite for this pivot. Tier 2 used to walk EVERY group
    #: of the line and intersect their calls across places.
    slot_groups: tuple = ()
    #: RHYME-typed words the offer PASSED OVER at `slot` because taking them
    #: files MODAL_RHYME from the word's own side — the call sits in the
    #: word's own modal head (`MISSING.md` M-185). Printed with the offer so
    #: a writer knows the menu is short because the ban is, not the lexicon:
    #: for a call in the top ranks of its own family that is EVERY rhyme.
    screened_out: tuple = ()
    #: THE ROUND THIS BRIEF WAS ISSUED IN, stamped by `quality/loop.py`
    #: (0 outside the loop). A recorded answer belongs to the QUESTION it
    #: answered, and the question is (line, attempt, round): `attempt`
    #: restarts at 0 every round, so without this coordinate a line's
    #: round-1 answers were replayed as its answers in every later round and
    #: a stuck line was never asked twice (`MISSING.md` M-183). It rides the
    #: brief rather than the `propose()` contract so no proposer's signature
    #: moves.
    round_no: int = 0
    must_rhyme_with: tuple = None       # (line_no, endword) — the FIRST group
    candidates: list = field(default_factory=list)
    #: THE MODAL HEAD, AND NOTHING ELSE — doctrine 9's own set: ~~the most
    #: frequent band-passing answers to this line's call words~~ the
    #: same-spelled class (tier 1) and at most `modal_exclusion` of the most
    #: predictable band-passing answers to this line's call words that the
    #: song table has seen realised as their rhyme partner (tier 2,
    #: EVIDENCE-GATED since 2026-09-24, `MISSING.md` M-310), which a
    #: revision may not LAND ON.
    #:
    #: IT CARRIED A SECOND RULE UNTIL 2026-08-16 and no consumer could tell
    #: the two apart. `brief()` appended the INCUMBENT — the word already at
    #: the end of the line — under a different argument entirely ("re-
    #: proposing what is there is not a revision"), so one list answered two
    #: questions and every renderer labelled the whole of it doctrine 9.
    #: MEASURED, on the pair that exposed it: `modal_field('four')` is
    #: `['door','more','before','shore','sore','or']` with and without the
    #: exclusion, so `stairs` was on the list under the second rule alone and
    #: `verify()` still rejected it as "the modal candidate".
    forbidden_modal: list = field(default_factory=list)
    #: THE WORD ALREADY AT THE END OF THIS LINE, carried separately since
    #: 2026-08-16. Empty when the line has no field.
    #:
    #: A STRING AND NOT A LIST, because there is exactly one of them and a
    #: one-element list invites the same summing the split exists to end.
    #:
    #: POPULATED FROM `self.floor.qf._endword(...)` AND FROM NOTHING ELSE,
    #: and that is load-bearing rather than incidental: `verify()`'s RULE 3
    #: compares against `_endword(before[ln - 1])`, so the two must be the
    #: same function or the corollary that makes "took the modal candidate"
    #: true by construction stops holding. `_endword` lowercases and strips
    #: boundary apostrophes and hyphens — it is not a raw byte compare, and
    #: anything populating this field by another route would silently
    #: reintroduce the defect.
    #:
    #: THIS IS THE THIRD SPELLING OF THE INCUMBENT RULE IN THIS REPO AND
    #: SAYING SO IS THE POINT (doctrine 1). The other two are `brief()`'s
    #: own `joint_field(calls, exclude=(cur,))` — which drops it from the
    #: OFFER — and `quality/loop.py`'s tier-2 `exclude=(pivot_current,)`/
    #: `exclude=(anchor_current,)`, which does the same for the backtrack
    #: search. All three say "do not re-propose the word that is there";
    #: none of them is derived from the others, and a change to the rule has
    #: to visit all three.
    #:
    #: AND THEY ARE BUILT FROM DIFFERENT FUNCTIONS THAT DISAGREE — MEASURED
    #: 2026-08-16, over 881 real lines of `corpus/song/eng_*`. This field
    #: and `verify()`'s RULE 3 use `QualityFeatures._endword`; `loop.py`'s
    #: tier-2 pivot uses `raw_final_token` and its anchor uses
    #: `line_anchors`'s last token. `raw_final_token` and `line_anchors`
    #: agree with each other on **0.00%** — they are one spelling in two
    #: places — but both differ from `_endword` on **7.83%** (69 of 881),
    #: and the axis is CASE: `_endword` lowercases and they do not
    #: (`'Lee'`/`'lee'`, `'Victory'`/`'victory'`).
    #:
    #: IT IS LATENT AND NOT LIVE, and saying which is the point of measuring
    #: rather than asserting: `joint_field` lowercases its own argument
    #: (`{w.lower() for w in exclude if w}`), so the case difference is
    #: absorbed at the one site that consumes tier 2's values. Nothing is
    #: broken today. What is true is that a change moving the incumbent rule
    #: off `_endword` — or a caller reading these values for anything but
    #: `exclude=` — meets a 7.83% disagreement with no test between it and
    #: the writer. `quality/test_revise.py` §42's precision check pins THIS
    #: field to `_endword`; nothing pins the other two.
    forbidden_incumbent: str = ""
    #: WHICH of `must_answer`'s groups are RETURNS rather than rhymes —
    #: the group LABELS whose `Mandate.requirement` is `REQUIRE_RETURN`.
    #: Added 2026-08-16 (defect E of the coverage experiment, rung 3).
    #:
    #: `must_answer` carries every group a line is in and NO requirement kind,
    #: so a declared RETURN — where the two lines must be THE SAME LINE —
    #: rendered identically to an ordinary rhyme group, and both renderers
    #: said *"this line must rhyme with"*. That is the WRONG requirement and
    #: a strictly WEAKER one: a writer who supplies a different line that
    #: rhymes has done exactly what they were told and broken the return.
    #:
    #: MEASURED on rung 3's draft, where L7 is a chorus line in three groups:
    #: `requirement(7, 8)` and `requirement(7, 3)` are `REQUIRE_RHYME` and
    #: `requirement(7, 19)` is `REQUIRE_RETURN`, and all three printed the
    #: same sentence. The mandate has always known; the brief never asked.
    #:
    #: A SET OF LABELS RATHER THAN A FOURTH TUPLE FIELD, deliberately:
    #: `must_answer`'s 3-tuple is read by `quality/loop.py`'s tier-2 search,
    #: by `propose.py` and by `__str__`, and widening it would make one
    #: rendering fix a four-site refactor. The label is the key those sites
    #: already carry.
    return_groups: tuple = ()
    #: THE RULE EACH OF `must_answer`'s GROUPS IS GRADED BY, where the group
    #: declares a relation: {label: (row, ...)}, the printable rows of
    #: `declared_rule_rows`. A group under the default obligation is absent,
    #: and for it "at least one relation" is the true statement. Added
    #: 2026-11-21 (bug hunt finding 2): `must_answer` carries the group and
    #: its words and no rule, so both renderers printed the default
    #: obligation for every group. Keyed by label for the reason
    #: `return_groups` is.
    group_rules: dict = field(default_factory=dict)
    # Exact verbatim equivalence class; never a rhyme-group label.
    return_members: tuple = ()
    #: Was the modal head COMPUTED at all for this line? Added 2026-08-16,
    #: because an EMPTY `forbidden_modal` means two different things and a
    #: renderer had no way to ask which.
    #:
    #: `quality/propose.py`'s empty-head branch printed *"(none — no modal
    #: head was computed for this line)"*, and that is FALSE wherever the
    #: head ran and came back empty. Two reachable populations, both
    #: measured: a JOINT-CONFLICT pivot, where `joint_field` searched over
    #: every call word and returned nothing — on `SILVER_MIND` L3 the same
    #: prompt says *"nothing in the lexicon answers all of those groups at
    #: once"* eleven lines above, so it contradicted itself — and
    #: `modal_exclusion=0`, where `ranked[:0]` is empty on EVERY line while
    #: the field itself is fully computed (2 of 2 briefed lines on `CLICHE`,
    #: each with 24 candidates offered).
    #:
    #: THE SPLIT CREATED THE SECOND HALF OF THIS AND IS WHY IT IS HERE.
    #: Before it, `forbidden_modal` also carried the incumbent, so on both
    #: populations the list was non-empty and the branch never fired — it
    #: printed the incumbent under "the most predictable answers in this
    #: field" instead, which was the OTHER false sentence. One false
    #: sentence was traded for another until this field existed to tell the
    #: two apart.
    field_computed: bool = False
    #: WHICH CAUSE EMPTIED A COMPUTED HEAD — one of `EMPTY_HEAD_CAUSES`,
    #: set beside `field_computed` and only when `forbidden_modal` came back
    #: empty; "" everywhere else. Added 2026-09-24 (`MISSING.md` M-310,
    #: doctrine 28): the renderer's sentence ~~listed every possible cause~~
    #: listed two causes (NO_ANSWER, DECLARED_ZERO) joined by "either ...
    #: or" and said none of them applied — it never listed
    #: DECLARED_RELATION, which predates the gate (corrected 2026-09-25 on
    #: the doctrine/accuracy review) — and the evidence-gated head added
    #: UNEVIDENCED. The brief KNOWS which one it is —
    #: `Reviser.empty_head_cause` reads it off the same ranking the head was
    #: cut from — so the writer is told that one, as DATA, because
    #: `propose.py` imports only `re`.
    empty_head_cause: str = ""
    keep: list = field(default_factory=list)

    #: Every group this line belongs to: [(label, [lines], [(line, endword)])].
    #: A letter string can carry at most one of these per line, which is why
    #: `must_rhyme_with` alone was never enough to brief a pivot.
    must_answer: list = field(default_factory=list)
    #: True when no single word in the lexicon answers every group this line
    #: is in. Not a defect in the draft — a report that the CONJUNCTION of the
    #: declared groups is unsatisfiable at this line, which is information no
    #: letter scheme could ever produce because it cannot state the conjunction.
    #: It is ALSO a coordinate of `field_depth` and `field_band`, which is why
    #: `field_declaration` is carried beside it and printed with it: at the
    #: old undeclared depth of 200 this flag was TRUE and WRONG on three of
    #: this repo's own song's lines (doctrine 58).
    joint_conflict: bool = False
    #: WHAT EACH CALL CAN BE ANSWERED BY WHEN THE CONJUNCTION ABOVE IS EMPTY
    #: (`MISSING.md` M-202) — `((call, (word, ...)), ...)`, the `by_call`
    #: field of the SlotField at `slot`, copied out the same way
    #: `candidates` is. Empty whenever `joint_conflict` is False.
    #:
    #: A PARTIAL ANSWER IS NOT A SECOND-CLASS OFFER, it is a DIFFERENT
    #: OFFER, and the two are never merged: `candidates` answers every call
    #: at this place, an entry here answers exactly one. The renderers say
    #: which call each list answers and which calls it leaves standing,
    #: because taking one where the unanswered pair currently HOLDS
    #: introduces a flag and is rejected — and where that pair is ALREADY
    #: violated or unreadable, nothing is traded and the grader accepts.
    partial_by_call: tuple = ()
    #: The `schema_refused` of the SlotField at `slot` (`MISSING.md` M-204),
    #: copied out the way `candidates` is: words the band admitted and the
    #: group's declared `schema:` relation refused. A SHORT offer with this
    #: non-empty is a NARROWED offer, not a thin lexicon, and the renderers
    #: say which.
    schema_refused: tuple = ()
    #: The `grader_refused` of the SlotField at `slot`, copied out the same
    #: way: words the band admitted that the default judge could not compare
    #: at this place, so offering one would cost the pair's measurement.
    grader_refused: tuple = ()
    #: The `widened` of the SlotField at `slot`: an expanded candidate
    #: search, not proof of an exact-vowel pool or identical nuclei.
    field_widened: int = 0
    #: THE POINTER AN EMPTY OFFER OWES (`MISSING.md` M-246, 2026-09-05): a
    #: printable sentence, non-empty exactly when `candidates` is empty and
    #: `forbidden_modal` is not — every word answering this place's calls
    #: is on the two-tier ban. That state has no single-word fix BY
    #: CONSTRUCTION: with the partners standing, the same ban answers any
    #: swap on this line, so the move is the loop's tier 2, the joint
    #: backtrack (M-105), which rewrites the whole group. Three renderers
    #: printed the FORBIDDEN list and then nothing (`Brief.__str__`,
    #: `lyric_harness._print_brief_report`) or "the mandate, not the
    #: lexicon, is the binding constraint" (`quality/propose.py`) — true,
    #: and naming no move; a connector user read it, hand-edited the line
    #: three times, and was banned three times. ONE definition
    #: (`ban_emptied_note`), carried as DATA because `propose.py` imports
    #: only `re`.
    offer_emptied_by_ban: str = ""
    #: The `(field_depth, field_band)` the candidate field was read at, as a
    #: printable string. A count with no setting beside it is the defect
    #: doctrine 58 is about, and this flag is a count of zero.
    field_declaration: str = "field_depth=?, field_band=?"
    offers_requested: bool = True

    @property
    def unjudged_groups(self):
        """Unknown rhyme obligations, distinct from both violations and passes."""
        return tuple(sorted({g for f in self.findings
                             if f.code == 'SCHEME_UNREADABLE'
                             for g in f.groups}))

    def __str__(self):
        out = [f"L{self.line_no}: {self.text}"]
        if not self.offers_requested:
            out.append("    repair candidate menus not requested in this assessment")
        for f in self.findings:
            # THE EVIDENCE IS THE PART A WRITER CAN ACT ON, and it was not
            # printed. A brief that says `SCHEME_VIOLATION: L15 and L19 do not
            # rhyme` withholds the score, the two words and the reason —
            # everything the finding actually measured — and a reader cannot
            # tell a 0.74 from a 0.20 or a refusal from a miss. Doctrine 6:
            # what comes back is a location and a measurement, never a mark.
            out.append(f"    - [{f.severity}] {f.code}: {f.message}")
            if f.evidence:
                out.append(f"        {f.evidence}")
        for lab, mem, calls in self.must_answer:
            shown = ", ".join(f"L{n} ({w!r})" for n, w in calls)
            # WHERE, AND WHETHER IT HOLDS (M-184): a group at a non-default
            # place names the place, and once any group on the line is
            # attributed a violation, every group says which side it is on.
            _sk = self.group_slots.get(lab, None) if self.group_slots else None
            place = f" at {_sk}" if _sk is not None else ""
            standing = ""
            _noted = (self.noted_groups or {}).get(lab)
            if lab in self.unjudged_groups:
                standing = (" — VIOLATED; also UNJUDGED" if lab in self.violated_groups
                            and not _noted else " — UNJUDGED")
            elif _noted:
                standing = held_note_standing(_noted)
            elif self.violated_groups:
                standing = (" — VIOLATED" if lab in self.violated_groups
                            else " — HOLDS")
            if lab in self.return_groups:
                out.append(f"    group {lab} {mem} is a RETURN: this line "
                           f"must BE {shown} — the same line, word for word, "
                           f"not merely a rhyme")
            else:
                out.append(f"    must answer group {lab} {mem}{place}: "
                           f"{shown}{standing}")
                out.extend(f"      {row}"
                           for row in (self.group_rules or {}).get(lab, ()))
        if self.must_answer and len(self.must_answer) > 1:
            _places = {self.group_slots.get(lab) for lab, _m, _c in
                       self.must_answer} if self.group_slots else {None}
            if len(_places) > 1:
                out.append(f"    L{self.line_no} binds at {len(_places)} "
                           f"PLACES — each place is its own word answering "
                           f"its own group(s) (M-184)")
            else:
                out.append(f"    L{self.line_no} is a PIVOT — it is in "
                           f"{len(self.must_answer)} groups and must answer "
                           f"every one of them (conjunctive; doctrine 2)")
        if self.must_rhyme_with and not self.must_answer:
            n, w = self.must_rhyme_with
            out.append(f"    must stand in at least one relation with "
                       f"L{n} ({w!r})")
        # `keep` is the lines the grader found NOTHING on, which is not the
        # set a question protects (every line outside it; `propose.py`
        # derives that). Labelled for what it holds (2026-10-18).
        if self.keep:
            out.append(f"    no findings on: {', '.join(map(str, self.keep))}")
        return "\n".join(out)



#: THE FOUR REACHABLE REASONS A COMPUTED MODAL HEAD IS EMPTY
#: (`Reviser.empty_head_cause`, `Brief.empty_head_cause`), in the order they
#: are tested. Each is read off the ranking and the brief's own lists, never
#: inferred (doctrine 28):
#:   DECLARED_RELATION the ranking's head was NOT empty, and every word in it
#:                     fails the relation this place declares, so
#:                     `declared_offer` removed them all from the brief;
#:   NO_ANSWER         the offer is empty too — this bounded search reached
#:                     no word that answers every call at this place and can
#:                     be offered (a joint conflict, or one call nothing
#:                     answers), so there is no field for a head to lead;
#:   DECLARED_ZERO     `modal_exclusion` is declared 0, so tier 2 forbids
#:                     nothing by design, and no member of the field shares
#:                     a call's spelled ending (tier 1);
#:   UNEVIDENCED       the offer holds words, none shares a call's spelled
#:                     ending, and NO MEMBER of the field has been seen
#:                     realised as these calls' rhyme partner in the song
#:                     corpus — the evidence-gated head (2026-09-24) has
#:                     nothing to hold. Exact, not a bound: the ranking sorts
#:                     on that count first, and the gate stops at the first
#:                     ~~member~~ ranked word, member or not, without one
#:                     (every word after it has none either; corrected
#:                     2026-09-25).
EMPTY_HEAD_CAUSES = ("DECLARED_RELATION", "NO_ANSWER", "DECLARED_ZERO",
                     "UNEVIDENCED")


def _relation_phonology():
    """-> the phonology the declared-relation judge reads.

    `Reviser` carries NO language coordinate — checked 2026-08-22, it has no
    `lang`/`language` attribute anywhere — so this resolves English, exactly
    as `structures.Structure.judge` already does with `phon or PH.get("eng")`.

    IT IS A NAMED FUNCTION RATHER THAN AN INLINE DEFAULT ON PURPOSE. Doctrine
    45 says language is a coordinate and a checker silently picking one is
    the bug; this path does pick one, and putting the pick behind a name
    makes it a single visible site to fix when `Reviser` learns a language,
    instead of a literal buried in a branch. `MISSING.md` M-4 owns the
    coordinate itself. Recorded rather than hidden: a mandate declaring
    `cynghanedd lusg` on a Welsh draft is being judged by the English
    phonology today, and that is wrong in a way this comment is the only
    warning of.

    A WORD WHOSE PRONUNCIATIONS DIFFER IN SYLLABLE COUNT IS READ, NOT SKIPPED
    (owner ruling 2026-12-07, "any pronunciation works", carrying the
    Library's ruling of 2026-10-23 to the graders). The registered reader
    refuses such a word (`fire`, `hour`, `every`), so it left the relation
    stream and the units either side of it read as neighbours. This reader
    declares `syllable_disputes="first"`: the word is read under its
    first-listed reading, and `resolve_line_pair`'s search (M-324) asks the
    pair again under each reading of another length, so a check holds when
    ANY reading holds it. The registered `PH.get("eng")` stays on
    `"refuse"`: meter (`fit.py`) and `structures` read through it and are
    not part of this ruling.
    """
    global _RELATION_READER
    if _RELATION_READER is None:
        from quality.phonology.eng import English
        _RELATION_READER = English(syllable_disputes="first")
    return _RELATION_READER


#: The one relation reader (`_relation_phonology`), built on first use.
_RELATION_READER = None


def relation_phonology_for(lex):
    """-> the phonology the declared-relation judge reads THROUGH `lex`.

    A supplemented lexicon (or one carrying declared pronunciations) is a
    reading coordinate too: the shared plain reader `_relation_phonology()`
    would drop it (quality/lexicon_supplement.py), and a supplement-only word
    would then stand in no schema at all. ONE helper for every judge handed a
    lexicon -- `Reviser` (grade, revise) and the `screen`/`types` verbs'
    schema column and declared-relation verdict (`MISSING.md` M-321) -- so the
    screen and the grade read a word through the same coordinate and cannot
    drift. A plain lexicon (or none) answers with the shared plain reader,
    unchanged.
    """
    import lyric_harness as _LH
    if lex is None or (not getattr(lex, "pronunciations", ())
                       and not getattr(lex, "supplement_path", None)):
        if lex is None:
            return _relation_phonology()
        scheme = _LH._scheme_of(lex)
        aside = getattr(lex, "strip_parens", True)
        # Under v1 the plain reader's stream read no aside rule (it fell back
        # to `relations.tokenise`), so only the scheme can differ there.
        if scheme == _LH.resolve_reader_scheme(None) and (
                scheme == "v1" or aside == _relation_phonology()._aside_rule()):
            return _relation_phonology()
        # A plain lexicon cut under another reader scheme than this
        # process's, or under the other aside rule (`--voices`): the plain
        # reader, cutting lines the lexicon's way -- so the relation stream
        # reads the end word `line_anchors` reads through `lex`.
        from quality.phonology.eng import English
        return English(fallback=_relation_phonology().fallback,
                       reader_scheme=scheme, strip_parens=aside,
                       syllable_disputes=_relation_phonology().syllable_disputes)
    from quality.phonology.eng import English
    # Preserve the relation reader's fallback policy on unselected words, and
    # its reading of a word whose pronunciations differ in length.
    return English(fallback=_relation_phonology().fallback, lexicon=lex,
                   syllable_disputes=_relation_phonology().syllable_disputes)


def _schema_name_of(_RT, want):
    """-> the canonical schema name `want` declares, or "" if it declares a
    class or a named type.

    ASKED THROUGH THE VOCABULARY RATHER THAN BY PREFIX-MATCHING `"schema:"`.
    A stored relation is namespaced (M-49) so the prefix IS reliable today,
    but the namespace spelling is `resolve_relation`'s to own and a second
    module deciding it by string surgery is how the two drift apart
    (doctrine 1). A name that refuses here returns "" and the per-pair judge
    raises the vocabulary's own refusal a moment later, in the one place
    that already turns it into a `refusals` row.
    """
    try:
        canon, kind = _RT.resolve_relation(want)
    except Exception:
        return ""
    return canon if kind == "schema" else ""


def _relations_of(m, k):
    """-> every relation name group `k` requires (a pair must stand in each),
    or () for the default obligation."""
    f = getattr(m, "relations_of", None)
    if f is not None:
        return tuple(f(k))
    w = m.relation_of(k) if hasattr(m, "relation_of") else ""
    return (w,) if w else ()


def _floor_pair_groups(m):
    """End-bound obligations, with their groups, for grading and guidance."""
    from quality import relations as RL, rhyme_types as RT, structures as ST
    ident = {(i, j) for i, j, *_ in m.return_pairs()}
    pairs = {}
    for i, j, k in m.pairs():
        if ((i, j) in ident or not _SL.is_default(m.slot_of(k, i)) or
                not _SL.is_default(m.slot_of(k, j)) or m.structure_of(k) != ST.DEFAULT):
            continue
        if any(_schema_name_of(RT, w) and
               RL.REGISTRY[_schema_name_of(RT, w)].spans
               != (RL.END_ANCHOR, RL.END_ANCHOR)
               for w in _relations_of(m, k)):
            continue
        pairs.setdefault((i, j), set()).add(k)
    return pairs


#: THE PROCESS-LEVEL FIELD MEMO (`MISSING.md` M-217). Keyed by
#: `Reviser._field_memo_key` — the instance key PLUS every declared field of
#: the `Declaration` PLUS the lexicon's identity — so a hit is only ever an
#: IDENTICAL question. Bounded LRU: ~~the cap is the number of distinct bound
#: places a long song can name (55 lines x 4 places, the planner's own
#: envelope) times the two field bands, rounded up — one song's worth of
#: pools~~, never a runaway store.
#: REPINNED 2026-09-05 (`MISSING.md` M-239): the derivation's input moved.
#: 512 was sized on 2026-09-02 to the envelope OF THAT DAY, 55 lines
#: (55 x 4 x 2 = 440, rounded up to 512); the envelope is 12..447 since
#: 2026-09-04, and 447 x 4 places x 2 bands is **3,576**, so the stated
#: derivation no longer produces this number. What 512 holds is
#: **64 lines'** worth of pools (64 x 4 x 2 = 512), not "one song's". Past
#: that it is a BOUND with LRU eviction, never a clamp — nothing is refused,
#: the oldest pool goes and the field is recomputed. The CAP IS NOT CHANGED
#: HERE (a cap change is a behaviour change with its own record); the
#: scaling of these memos to the widened envelope is filed under M-240
#: (OPEN). `LYRIC_FIELD_MEMO=0` bypasses it; the tally
#: is what a disclosure reads.
import collections as _collections_fm
_FIELD_MEMO = _collections_fm.OrderedDict()
FIELD_MEMO_CAP = 512
_FIELD_MEMO_TALLY = {"hit": 0, "miss": 0, "evicted": 0}


def _field_memo_enabled():
    return os.environ.get("LYRIC_FIELD_MEMO", "1") != "0"


#: LEVERS 2 AND 3 OF M-217's REMAINDER, beside the field memo and keyed the
#: same way (the instance's own key + `_decl_lex_key`). ~~Caps are derived
#: from the planner's envelope like `PAIR_MEMO_CAP` in quality/relations.py:
#: a 55-line draft is 1,485 pair scores and a one-line fold re-scores 54, so
#: 8,192 holds the draft and every fold of a long run~~; rankings are asked
#: per flagged line per round, hundreds not thousands; rimes are words.
#: REPINNED 2026-09-05 (`MISSING.md` M-239): sized 2026-09-02 to the 55-line
#: envelope of that day; the envelope is 12..447 since 2026-09-04 and a
#: 447-line draft is 447 x 446 / 2 = **99,681** pair scores, of which 8,192
#: is 8.2%. MEASURED, 8,192 holds a WHOLE draft up to **128 lines**
#: (128 x 127 / 2 = 8,128) and is exceeded at **129** (8,256). Past that it
#: is a BOUND with LRU eviction, never a clamp. The CAP IS NOT CHANGED HERE;
#: scaling these memos to the widened envelope is filed under M-240 (OPEN).
_SCORE_MEMO = _collections_fm.OrderedDict()
SCORE_MEMO_CAP = 8_192
_SCORE_MEMO_TALLY = {"hit": 0, "miss": 0, "evicted": 0}
_RANK_MEMO = _collections_fm.OrderedDict()
RANK_MEMO_CAP = 2_048
_RANK_MEMO_TALLY = {"hit": 0, "miss": 0, "evicted": 0}
_RIME_MEMO = _collections_fm.OrderedDict()
RIME_MEMO_CAP = 200_000
#: `Reviser._spelled_rime_readings` under the same key and cap (2026-11-23).
_RIME_READINGS_MEMO = _collections_fm.OrderedDict()
#: (call, candidate, lexicon) -> the schemas the two words stand in as two
#: line ends (`Reviser._end_pair_schemas`). Words, so bounded like the rimes.
_END_PAIR_MEMO = _collections_fm.OrderedDict()
END_PAIR_MEMO_CAP = 400_000


def _score_memo_enabled():
    return os.environ.get("LYRIC_SCORE_MEMO", "1") != "0"


def _rank_memo_enabled():
    return os.environ.get("LYRIC_RANK_MEMO", "1") != "0"


def score_memo_tally():
    return dict(_SCORE_MEMO_TALLY, held=len(_SCORE_MEMO))


def rank_memo_tally():
    return dict(_RANK_MEMO_TALLY, held=len(_RANK_MEMO), rimes=len(_RIME_MEMO))


def score_rank_memo_clear():
    for store, tally in ((_SCORE_MEMO, _SCORE_MEMO_TALLY),
                         (_RANK_MEMO, _RANK_MEMO_TALLY)):
        store.clear()
        for k in tally:
            tally[k] = 0
    _RIME_MEMO.clear()
    _RIME_READINGS_MEMO.clear()


def memo_disclosure():
    """-> the one line a verb prints about the grader's two process memos
    below the draft (M-217's remainder): served and judged, apart, and OFF
    spelled as off (doctrine 20)."""
    sc = ("off (LYRIC_SCORE_MEMO=0)" if not _score_memo_enabled() else
          f"{_SCORE_MEMO_TALLY['hit']} served / {_SCORE_MEMO_TALLY['miss']} scored")
    rk = ("off (LYRIC_RANK_MEMO=0)" if not _rank_memo_enabled() else
          f"{_RANK_MEMO_TALLY['hit']} served / {_RANK_MEMO_TALLY['miss']} ranked")
    return f"  SCORE MEMO: pair scores {sc}; RANK MEMO: field rankings {rk}"


def field_memo_tally():
    """-> a copy of the process memo's counts; three counts, never summed."""
    return dict(_FIELD_MEMO_TALLY, held=len(_FIELD_MEMO))


def field_memo_clear():
    """Empty the process memo and zero its tally (tests, and a declaration
    change a caller wants to be sure is not served from before it)."""
    _FIELD_MEMO.clear()
    _END_PAIR_MEMO.clear()
    for k in _FIELD_MEMO_TALLY:
        _FIELD_MEMO_TALLY[k] = 0


#: The open `_field_scope()` memos for `_engine_candidates`, innermost last.
_FIELD_SCOPE = []


@contextlib.contextmanager
def _field_scope():
    """One slot's field computation (`_place_field`): while open,
    `_engine_candidates` and `English.syllabify` (`_reading_scope`) remember
    what they compute. Both memos are dropped when the outermost scope
    closes, so nothing read inside one is served to a call after it.

    The stack is module-level: the guarantee assumes serialized, synchronous
    callers (the CLI's one command, `mcp/worker.py`'s one request at a time).
    Overlapping callers on two threads would share the outer memo."""
    from quality.phonology.eng import _reading_scope
    _FIELD_SCOPE.append(_FIELD_SCOPE[-1] if _FIELD_SCOPE else {})
    try:
        with _reading_scope():
            yield
    finally:
        _FIELD_SCOPE.pop()


def _engine_candidates(engine, word, n):
    """-> `engine.candidates(word, n=n)`; inside a `_field_scope()`, computed
    once per word per engine.

    The field (`_field_split`) and the declared-relation widening in
    `_place_field` each ask the same engine for the same call word's whole
    ranking, a full scan of the index; on a four-line draft with three
    violating members that was three repeated scans (2026-10-15). The ranking
    is sorted and then cut at `n`, and each row is built from its own score
    alone, so the first `n` rows of a deeper answer ARE the shallower answer:
    a request at or below the depth held is served by slicing, and a deeper
    one recomputes. Every call returns fresh dicts and lists."""
    memo = _FIELD_SCOPE[-1] if _FIELD_SCOPE else None
    if memo is None:
        return engine.candidates(word, n=n)
    key = (id(engine), word)
    hit = memo.get(key)
    if hit is None or hit[0] < n:
        hit = memo[key] = (n, engine.candidates(word, n=n), engine)
    res = dict(hit[1])
    if "candidates" in res:
        res["candidates"] = [
            dict(row, relations=list(row["relations"]),
                 flags=copy.copy(row["flags"]))
            for row in hit[1]["candidates"][:n]]
    if "oov" in res and isinstance(res["oov"], list):
        res["oov"] = list(res["oov"])
    return res


#: `Reviser._bound_token_schemas`' answers, keyed on the pair's own two lines
#: (M-317). Bounded like `relations._RESOLVE_MEMO`, oldest out first.
_BOUND_TOKEN_MEMO = {}
_BOUND_TOKEN_MEMO_CAP = 50_000


WRITING_BAN_CODES = frozenset({"HOMEOTELEUTON", "MODAL_RHYME"})
WRITING_POLICY = "rhyme-bans-v1"


def _ban_pairs(keys):
    """-> the banned pair(s) among `Reviser.verify`'s finding identities, as
    the writer reads them: ``L<line> '<word>' / L<line> '<word>' (<code>)``.

    A rejection that says only "a prohibited pair" leaves the writer guessing
    which two words (2026-11-14, live retest: seven answers in a row each
    made a new banned pair). This names the pair the answer itself made and
    nothing else: no menu, no list of other words. An identity is (line,
    code, severity, locations, groups, subject), and a writing ban's subject
    is (policy, word_i, word_j, slot_i, slot_j), set where the ban is raised.
    ONE ENTRY PER PAIR OF WORDS: a mirrored return or a second group repeats
    the same two words elsewhere, and both codes can hold of one pair, so a
    pair is named once, at its first lines, with every code that refused it."""
    rows = {}
    for _, code, _, locs, _, subject in sorted(keys):
        if code not in WRITING_BAN_CODES:
            continue
        if len(subject) >= 5:
            w_i, w_j, s_i, s_j = subject[1:5]
            key = tuple(sorted((w_i, w_j)))
            text = f"L{s_i} {w_i!r} / L{s_j} {w_j!r}"
        else:
            key = text = "/".join(f"L{i}" for i in locs)
        rows.setdefault(key, (text, set()))[1].add(code)
    return ", ".join(f"{text} ({', '.join(sorted(codes))})"
                     for text, codes in rows.values())


def _catalog_refusal(lex, lines, check):
    """Explain an unknown without changing its outcome or guessing from its id."""
    import lyric_harness as lh
    row = {k: check[k] for k in ("kind", "address", "addresses", "label", "lines", "section",
                                 "sections", "role", "expected", "reason", "basis") if k in check}
    if check.get("comparedLines"):
        row["lines"] = sorted(set(row.get("lines", ())) | set(check["comparedLines"]))
    kind = check["kind"]
    if row.get("reason"):
        return row
    if kind == "declared-textual-function":
        row["reason"] = "No valid attributed reading for this section and draft"
        if check.get("draft_sha256") and check.get("criterion"):
            row["declaration"] = "catalog_function_readings"
        return row
    row["reason"] = "The catalog check reported no specific cause"
    field = check.get("readingField")
    if not field:
        return row
    count = field == "syllables"
    stress = field in ("stress", "stresses")
    ending = field == "rhyme"
    issues = []
    for n in row.get("lines", ()):
        if not 1 <= n <= len(lines):
            continue
        text = lines[n - 1]
        tokens = lh.line_tokens(text, lex.strip_parens, "v2")
        end = lh.end_token_index(lh.reader_line(text, lex.strip_parens, "v2")) if ending and tokens else None
        for word in lh._meter_words(lex, text) or ():
            token, piece = word["token"], word["word"]
            if ending and token - 1 != end:
                continue
            issue = {"line": n, "token": token, "word": tokens[token - 1], "source": word["source"]}
            if piece != issue["word"]:
                issue["piece"] = piece
            source = word["source"]
            if source not in ("dictionary", "declared", "rule"):
                issue["reason"] = f"No verified reading (source: {source})"
            else:
                if not (count or stress):
                    continue
                reader = lex.for_line(text).for_token(token - 1)
                weak = lh.weak_token(reader, piece, phrase_final=token == len(tokens))
                masks = {"".join("." if weak or d == "0" else "/" for d in lh._stress_digits(v))
                         for v in reader.pronunciation_variants(piece)}
                values = sorted({len(m) if count else m.count("/") if field == "stresses" else m
                                 for m in masks})
                if len(values) < 2:
                    continue
                issue["counts" if count else "stress"] = values
                issue["reason"] = "Readings differ in syllable count" if count else "Unresolved word readings"
            issues.append(issue)
    if issues:
        row.update(reason="Unresolved word readings", reading_issues=issues)
    return row


class Reviser:
    """Grades a draft, briefs a revision, and verifies the result."""

    def _relation_phonology(self):
        return relation_phonology_for(self.lex)

    def __init__(self, lex=None, decl=None, rdecl=None, floor=None, writing=False):
        self.lex = lex or Lexicon()
        self.decl = decl or Declaration()
        self.rdecl = rdecl or ReviseDeclaration()
        self.floor = floor or SlopFloor()
        # Corpus readers keep their existing descriptive judgment. Authoring
        # entry points opt into mandatory pair bans, without candidate menus.
        self.writing = writing
        self.writing_policy = WRITING_POLICY if writing else None
        self._count_work = None
        self._engine = None
        self._matrix_cache = {}
        self._line_read_cache = collections.OrderedDict()
        #: per-PAIR scores for declared slots. Separate from
        #: `_matrix_cache` because the matrix is an n x n object
        #: over LINES and a slot pair is not a cell of it; only a
        #: mandate that declares a slot ever fills this.
        self._slot_cache = {}
        self._field_cache = {}
        self._coarse_sets = {}
        self._member_cache = {}
        self._anchor_cache = {}
        self._pronunciation_origin = None

    def _collides_however_sung(self, lines, i, j, s, profile):
        """A COLLISION IS A PROHIBITION (owner ruling 2026-10-01): it is
        charged only when every way of singing the two end words collides.
        The matrix score maximises over readings, which is right for a rhyme
        the song must have and wrong for one it must avoid, so a pair whose
        end words have several readings (or end on a small word that may be
        sung weak) is asked again with every combination required."""
        from lyric_harness import (end_word_readings, fold_apostrophes,
                                   line_tokens, weak_token, _scheme_of,
                                   sung_stressed_at_line_end, end_word_index)
        ambiguous = False
        for text in (lines[i], lines[j]):
            words = line_tokens(text, strip_parens=self.lex.strip_parens,
                                scheme=_scheme_of(self.lex))
            if not words:
                continue
            # The END word (`end_word_index`): a closing sung ad-lib is not it.
            words = words[:end_word_index(text, self.lex.strip_parens,
                                          _scheme_of(self.lex)) + 1]
            key = fold_apostrophes(words[-1]).lower().strip("'\".,;:!?()[]")
            # Counted as spelled (`end_word_readings`): an edge-marked word's
            # own entry is a reading too. A word with no stress in its entry
            # has two hearings at a line's end (owner ruling 2026-11-23).
            if (len(end_word_readings(self.lex, words[-1])) > 1
                    or weak_token(self.lex, key, phrase_final=True)
                    or sung_stressed_at_line_end(self.lex, words[-1])):
                ambiguous = True
        if not ambiguous:
            return True
        from quality.rhyme_types import coarse_relation_consensus
        return coarse_relation_consensus(
            self.lex, lines[i], lines[j], self.decl,
            relation=s["relations"], min_score=THETA_COLLISION,
            profile=profile, promote=self._promote(),
            quantifier="all") is not False

    #: Set by `quality.loop`'s deferred-path proxy for the length of one
    #: `brief(target_lines=...)` call, and None otherwise: a callable
    #: `(lines, line, place, build) -> SlotField` that returns `build()` or a
    #: saved copy of it. Nothing else reads it (LOOP_REDESIGN.md §2.3b).
    place_hook = None

    def for_revision(self, lines):
        """Scope retirement to this input without changing its readings or caller."""
        if not getattr(self.lex, 'pronunciations', ()):
            return self
        scoped = copy.copy(self)
        scoped._pronunciation_origin = tuple(lines)
        return scoped

    @property
    def engine(self):
        if self._engine is None:          # expensive; built on first need
            self._engine = CandidateEngine(self.lex, self.decl)
        return self._engine

    # -- the mandate ------------------------------------------------------

    def mandate(self, lines, spec):
        """-> `Mandate`, or RAISE. There is no third outcome, on purpose.

        `spec=None` used to fall through to "no scheme declared", which
        mandated nothing and reported nothing flagged. Doctrine 20: that is a
        refusal wearing a pass, and it is now a refusal that says so.

        A BLANK LINE IN THE DRAFT IS THE SECOND REFUSAL, and it is the same
        defect one coordinate over: the mandate and the draft disagree about
        WHICH LINES THEY ARE TALKING ABOUT rather than about how many there
        are. `n_lines=len(lines)` below commits this whole class to "the list
        handed in IS the line list" — `_matrix` builds an n x n matrix over
        it, `grade()` reads `matrix[i - 1][j - 1]`, `brief()` reads
        `lines[ln - 1]`, and `verify(targeted=...)` takes the CALLER's own
        1-based numbers into it. `Mandate.pairs0()` is 0-based against that
        same list. TWO LAYERS UNDERNEATH DISAGREE, correctly and on purpose:
        `SlopFloor.check` opens with `lines = [l for l in lines if l.strip()]`
        and `QualityFeatures.extract` does the same, because a stanza break
        must not become a datapoint (`quality/test_floor.py` test 2 pins that
        and is right). So the two halves of `inspect()` count lines
        differently and neither says so.

        MEASURED, on a 5-line draft with a blank at L2 and groups 1,3;4,5
        (reachable through a plain letter scheme, `inspect(RAW, 'AXABB')` —
        not only through a hand-built `Cover`):

          - `pairs0()` is [(0, 2), (3, 4)]. Against the floor's own 4-element
            list, (3, 4) is out of range and the guard in
            `SlopFloor._relation_findings` DROPS it, so the mandated pair
            L4/L5 is never graded. On the blank-free draft that pair carries
            a `REPEAT_IN_VERSE` FLAG — something `verify()` can reject on.
          - (0, 2) is graded, as stripped[0]/stripped[2] = RAW L1/L4, a pair
            the mandate never groups. An UNDECLARED pair, silently judged.
          - Every floor finding's `locations` is `enumerate()`d over the
            STRIPPED list and filed by `inspect()` as RAW line numbers. On a
            5-line draft with a LEADING blank, `ANAPHORA_OVERLOAD` (a check
            removed 2026-11-22, owner's ruling) came back
            at [1, 2, 3, 4] when the true raw lines are [2, 3, 4, 5], so
            `brief()` briefs the EMPTY LINE and never reaches the last real
            one. It is not only an off-by-one into another real line: on the
            same shape with a CLICHE_PAIR, a FLAG lands on the blank, and
            `revise_loop` then returns `stop_reason=no_progress` with its
            first attempt logged as `line 1 tier 1 accepted=False, "no
            candidates offered"` — the loop asking for a better end word
            for "".

        REFUSED RATHER THAN STRIPPED, and stripping was the obvious-looking
        fix. `SlopFloor._pairs` ALREADY carries the guard that would have
        caught this (`if scheme and len(scheme) == len(lines)`) and
        `_floor_for` goes around it with a lambda that ignores both
        arguments — but re-arming it would only turn a wrong answer into a
        silent fallback to adjacent couplets, which is a different wrong
        answer. Stripping here would silently RENUMBER THE WRITER'S
        DECLARATION: `[[4, 5]]` means raw L4/L5, and after a strip it would
        mean two different lines. It would also break two coordinates that
        are not ours to move — `verify()`'s `targeted={4}` is the caller's
        line numbering, and a pre-built `Mandate` carries `n_lines` from the
        raw draft, so a strip would make this method refuse it for a length
        mismatch it did not have. An index map in both directions was the
        third option and it repairs only the floor's half: the blank line is
        still a real line to `_matrix`, to `readability.report`, to
        `fit.py`'s bar placement and to `grid.py`'s rebuilt `Song`, and it is
        still a briefable line with no text in it.

        `NoMandate` is the same instrument `SC.mandate` already uses for the
        sibling defect one line apart, for the reason written there: silently
        ignoring a length mismatch is how the old loop dropped a declared
        scheme on the floor and passed vacuously.

        NOT REACHABLE FROM THE CLI, which is why it survived:
        `load_lyric_lines` and `parse_lyric_sections` both drop blanks and all
        four verbs route through one of them. Fully reachable from the Python
        API, on every entry — `grade`, `group_merges`, `inspect`, `brief`
        (via `inspect`) and `verify` (via `inspect` on BOTH drafts, so a blank
        at the same index in before and after — which passes verify's own
        length gate — is caught here rather than nowhere).
        """
        self._refuse_blank(lines)
        return SC.mandate(spec, n_lines=len(lines))

    @staticmethod
    def blank_lines(lines):
        """-> the 1-based numbers of the lines this class cannot grade.

        ONE SPELLING OF "BLANK", and it is deliberately the same predicate
        the two layers that disagree with this one use: `SlopFloor.check`'s
        `[l for l in lines if l.strip()]`, `QualityFeatures.extract`'s copy of
        it, and `lyric_harness.load_lyric_lines`'s `if l.strip()`. A refusal
        keyed on a NARROWER test than the strip it is protecting against
        would let exactly the drafts that skew the indices through.
        """
        return [i + 1 for i, l in enumerate(lines) if not str(l).strip()]

    @classmethod
    def _refuse_blank(cls, lines):
        """RAISE `NoMandate` if the draft carries a line the floor will drop.

        Called from BOTH mandate constructors. `mandate()` is the choke point
        every grading path routes through (`grade`, `group_merges`,
        `inspect`, and so `brief`/`verify`); `mandate_from_graph` is the one
        builder that does not go through it, and it reaches `_matrix` — so
        without this it would spend a full n x n pass over a line list it
        cannot number before the refusal arrived from somewhere else.
        """
        blank = cls.blank_lines(lines)
        if blank:
            raise NoMandate(
                f"line{'s' if len(blank) > 1 else ''} "
                f"{', '.join('L%d' % b for b in blank)} of this "
                f"{len(lines)}-line draft "
                f"{'are' if len(blank) > 1 else 'is'} blank, and a blank line "
                f"is not a line this loop can grade.\n"
                f"This is a REFUSAL, not a pass, and not a defect in the "
                f"writing: it is the mandate and the draft disagreeing about "
                f"WHICH LINES they name.\n"
                f"A Reviser takes the list it is handed AS the line list — "
                f"`mandate()` is `n_lines=len(lines)`, `Mandate.pairs0()` is "
                f"0-based into it, `verify(targeted=...)` and `Brief.line_no` "
                f"are the caller's own 1-based numbers into it. "
                f"`SlopFloor.check` and `QualityFeatures.extract` are not: "
                f"both open by dropping blank lines, because a stanza break "
                f"must not become a datapoint. Handed a draft with a blank, "
                f"those two halves of `inspect()` number lines differently — "
                f"a mandated pair falls off the end and is dropped in "
                f"silence, an undeclared pair is graded in its place, and "
                f"every floor finding's `locations` is filed one or more "
                f"lines short of where it was measured.\n"
                f"Stripping the blanks here would silently RENUMBER the "
                f"declaration you just made, so the draft is handed back "
                f"instead. Drop the blank lines yourself before you call — "
                f"`lyric_harness.load_lyric_lines` is what every CLI verb "
                f"uses and is why none of them can reach this — and renumber "
                f"the mandate to match.")

    def mandate_from_graph(self, lines, theta=None, profile=None,
                           origin=None):
        """The song's OWN structure as a mandate: maximal cliques of the rhyme
        graph, overlaps and all. -> a DERIVED `Mandate`.

        This is the object doctrine 2 calls primary and nothing had ever been
        able to grade, because the only thing the loop accepted was the
        projection that here does not exist.

        It is built from THIS module's matrix rather than by calling
        `rhyme_graph`, for one reason: `rhyme_graph` reads anchors with
        `promote=False` and `check_scheme` reads them with
        `promote=decl.final_promotion`, which is True. Deriving a cover under
        one setting and grading it under the other would make the cover an
        approximate fixed point of the grader and the tautology below
        approximately true, which is the least useful state for it to be in.

        AND IT IS NOT INDEPENDENT OF THE GRADER. Every maximal clique is a set
        of mutually band-passing lines BY CONSTRUCTION, so grading it against
        the same band at the same theta cannot produce a rhyme violation. That
        is doctrine 14 — a control may not be defined in terms of the quantity
        it controls — and the returned mandate carries `source="derived"` so
        the brief and the verdict say it out loud instead of reporting a pass.
        What such a mandate CAN say non-trivially is everything the band did
        not decide: unreadable lines, REPEAT edges the graph admits and a
        mandate rejects, the slop floor, and the joint candidate field at a
        pivot. And a cover derived at one theta is a perfectly ordinary
        independent mandate when graded at another.

        A BLANK LINE IS REFUSED HERE TOO, by the same `_refuse_blank` the
        declared path uses — the cover this returns is 1-based against the
        list it was handed, so it carries the same numbering the floor will
        not agree with. See `mandate()`.
        """
        self._refuse_blank(lines)
        theta = self.decl.theta_rhyme if theta is None else theta
        _, _, records, matrix = self._matrix(lines, profile=profile)
        n = len(lines)
        adj = {i: set() for i in range(n)}
        for i in range(n):
            for j in range(i + 1, n):
                if records[i]["final_unreadable"] or \
                        records[j]["final_unreadable"]:
                    continue
                s = matrix[i][j]
                if admits(s, theta, relations=frozenset(self.decl.admit),
                          cuts=self.decl.theta_by_relation) \
                        or "REPEAT" in s["relations"]:
                    adj[i].add(j)
                    adj[j].add(i)
        cliques = []
        bron_kerbosch(set(), set(range(n)), set(), adj, cliques)
        cov = SC.Cover(n_lines=n,
                       groups=[sorted(x + 1 for x in c) for c in cliques])
        return SC.mandate(
            cov, n_lines=n, source="derived",
            origin=origin or (f"maximal cliques of the rhyme graph at "
                              f"theta={theta}, promote={self._promote()}"))

    @staticmethod
    def _repeat_declared_violation(m, i, j):
        """-> True only when the mandate's own `Return` declarations say an
        identical word on lines (i, j) is a violation."""
        if not m.returns:
            return False
        declared, is_violation = m.requirement(i, j).decided(
            "repeat_is_violation")
        return bool(declared and is_violation)

    def _promote(self):
        p = self.rdecl.promote
        return self.decl.final_promotion if p is None else p

    # -- the graph, once --------------------------------------------------

    @staticmethod
    def _attribution(s, word_a, word_b):
        """-> the provenance note, but ONLY when the two words a finding is
        about are not what produced the number. "" otherwise.

        BACKLOG 1.2, the half `check_scheme` closed and the WRITER-FACING
        half that did not. `best_score` takes a max over k span pairs and has
        carried an `Attribution` naming the winner since adversary 7;
        `check_scheme` prints it through `spans_note`, and `inspect()`'s
        findings — the ones that reach a writer through `brief()` and
        `quality/propose.py` — printed `'break' ~ 'ear'` and the number and
        nothing else. Two words and a number on one line is an ASSERTION
        (doctrine 45), and `Attribution.claims` is that assertion evaluated.

        GATED ON `claims`, NOT PRINTED ALWAYS, and the gate is the whole
        design. MEASURED on rung 3's own 26-line draft: 325 of 325 pairs have
        a provenance note, 208 of them name something other than the two end
        words, and 4 of the 13 MANDATED pairs do. Appending the note to every
        finding would bury the four cases that matter under 200 that say
        `scored on: humming ~ coming`. A report says the extra sentence
        exactly when the ordinary one would be false.
        """
        sp = getattr(s, "spans", None)
        if sp is None or sp.claims(word_a, word_b):
            return ""
        return " — NAMED PAIR IS NOT THE EVIDENCE: " + spans_note(s)

    def _matrix(self, lines, profile=None):
        """-> (anchors, endwords, readability records, full pair matrix).

        The full pairwise score matrix IS the primary object (doctrine 2), so
        it is computed once and every view — mandated pairs, collisions,
        cliques — is read off it rather than recomputed with its own
        conventions. Cached because `verify` needs three passes over two
        drafts.
        """
        key = (tuple(lines), self._promote(), profile)
        hit = self._matrix_cache.get(key)
        if hit is not None:
            return hit
        anchors, endwords, records = [], [], []
        # A candidate changes a few lines, but the matrix still includes every
        # pair. Reuse only context-free line reads within this Reviser (whose
        # lexicon is constant, as for its existing matrix/field caches). Custom
        # readers and fallback readers may carry state, so they never enter it.
        cacheable = type(self.lex) is Lexicon and self.lex.g2p_fallback is None
        work = self._count_work
        if work is not None:
            import json
            pins = collections.defaultdict(list)
            for row in self.lex.pronunciations:
                pins[row["line"]].append(json.dumps(row, sort_keys=True))
            keys = []
        for i, line in enumerate(lines):
            read_key = (line, id(self.lex), id(self.lex.entries),
                        self.lex.strip_parens, self._promote())
            if work is not None:
                read_key = (line, tuple(pins[line]), self.lex.strip_parens, self._promote())
                keys.append(read_key)
                hit = work.get(read_key)
            else:
                hit = self._line_read_cache.get(read_key) if cacheable else None
            if hit is None:
                ancs, last, _ = line_anchors(self.lex, line, promote=self._promote())
                rec = line_readability(self.lex, line, ancs)
                hit = (ancs, last, rec)
                if work is not None:
                    work[read_key] = hit
                elif cacheable:
                    self._line_read_cache[read_key] = hit
                    while len(self._line_read_cache) > 256:
                        self._line_read_cache.popitem(last=False)
            elif cacheable and work is None:
                self._line_read_cache.move_to_end(read_key)
            ancs, last, rec = hit
            # Position belongs to this draft, never to the cached line. Copy
            # mutable record lists so a caller cannot corrupt the next read.
            records.append({**rec, "line": i + 1,
                **{k: list(v) for k, v in rec.items() if isinstance(v, list)}})
            anchors.append([[{k: list(v) if isinstance(v, list) else v
                              for k, v in syl.items()} for syl in anchor]
                            for anchor in ancs])
            endwords.append(last)
        n = len(lines)
        matrix = [[None] * n for _ in range(n)]
        # THE PAIR-SCORE MEMO (M-217's remainder, lever 2). A pair's score is
        # a pure function of the two LINES (their anchors and end words are
        # derived from the text by this lexicon under this promotion), the
        # declaration and the profile — never of the rest of the draft. The
        # per-instance cache above keys on the WHOLE draft, so every
        # candidate draft of a revision loop missed it and re-scored all
        # n(n-1)/2 pairs; the profile put a third of a warm fold here
        # (`group_merges` -> `_matrix`). Keyed one level below the draft.
        mk = self._score_memo_key(profile) if _score_memo_enabled() else None
        for i in range(n):
            for j in range(i + 1, n):
                if work is not None:
                    # Keep the last score per position. Declaration and
                    # lexicon settings are fixed throughout this inspection.
                    inputs = (keys[i], keys[j], profile)
                    previous = work.get((i, j))
                    if previous is not None and previous[0] == inputs:
                        matrix[i][j] = matrix[j][i] = previous[1]
                        continue
                s = None
                if mk is not None:
                    pk = (lines[i], lines[j]) + mk
                    s = _SCORE_MEMO.get(pk)
                    if s is not None:
                        _SCORE_MEMO.move_to_end(pk)
                        _SCORE_MEMO_TALLY["hit"] += 1
                if s is None:
                    s = best_score(anchors[i], anchors[j], self.decl,
                                   endwords[i], endwords[j], profile=profile)
                    if mk is not None:
                        _SCORE_MEMO_TALLY["miss"] += 1
                        _SCORE_MEMO[pk] = s
                        while len(_SCORE_MEMO) > SCORE_MEMO_CAP:
                            _SCORE_MEMO.popitem(last=False)
                            _SCORE_MEMO_TALLY["evicted"] += 1
                if work is not None:
                    work[i, j] = inputs, s
                matrix[i][j] = matrix[j][i] = s
        out = (anchors, endwords, records, matrix)
        if len(self._matrix_cache) > 8:
            self._matrix_cache.clear()
        self._matrix_cache[key] = out
        return out

    def _incumbent(self, lines, line_no, slot):
        """-> the word `line_no` carries NOW at `slot` (M-184).

        THE ONE DEFINITION `brief()` and `verify()`'s RULE 3 share: the end
        word through `qf._endword` at the default slot — byte-identical to
        what both read before — and the resolved span's label otherwise.
        RULE 3 used to read `_endword` whatever the brief's slot was, so a
        line briefed at its T2 word was checked for "took the modal
        candidate" at its END, where nothing had moved.
        """
        if slot is None or _SL.is_default(slot):
            return self.floor.qf._endword(lines[line_no - 1])
        return _SL.resolve(self.lex, lines[line_no - 1], slot)[1]

    @staticmethod
    def _violated_groups(m, ln, groups, findings):
        """-> the group indexes a finding on `ln` NAMES as violated (M-184).

        Read off the finding's own `locations` — a pair finding names its
        two lines, and the group is the one that holds both — with the
        finding's message consulted only to break a tie between two groups
        holding the same pair at different places. A finding that names no
        pair (PREDICTABLE_RHYME lists every obvious line) attributes to no
        group, and a line whose findings attribute to none falls back to
        the first group's place, which is what every brief did before.
        """
        out = set()
        for f in findings:
            if f.code not in RHYME_FINDINGS:
                continue
            # THE FINDING'S OWN GROUP FIRST (`MISSING.md` M-207). The pair
            # check is driven by `grade()`'s VERDICTS and a verdict names
            # its group, so the two-tier ban knows exactly which group it
            # judged. Reading it here is the difference between attributing
            # a fact and inferring one: TWO groups can hold the same line
            # PAIR at different WORDS — seed 4010 binds L5/L6 both at
            # `5.T3,6.T2` and at their line ends — and the inference below
            # cannot tell them apart, so a ban computed on the END WORDS
            # marked the WORD-2 place violated and the brief told the writer
            # to change a word `pair_satisfies` had already passed.
            _own = [k for k, _m in groups
                    if m.labels[k] in (getattr(f, "groups", ()) or ())]
            if _own:
                out.update(_own)
                continue
            if f.obligations:
                # Aggregate floor findings retain their measured pairs.
                # Their end-word guidance must not fall back to the first
                # internal group on a line. Keep this projection out of the
                # finding identity: dropping one pair must not relabel all
                # remaining pairs as newly fixed/newly introduced.
                end_groups = _floor_pair_groups(m)
                for pair in f.obligations:
                    if ln in pair:
                        out.update(end_groups.get(tuple(pair), ()))
                continue
            locs = list(getattr(f, "locations", ()) or ())
            if len(locs) != 2 or ln not in locs:
                continue
            other = locs[0] if locs[1] == ln else locs[1]
            holding = [k for k, mates in groups if other in mates]
            if len(holding) > 1:
                named = [k for k in holding
                         if f"group {m.labels[k]} " in (f.message or "")
                         or (f.message or "").endswith(f"group {m.labels[k]}")]
                if named:
                    holding = named
            out.update(holding)
        return out

    def _slot_word(self, lines, m, k, line, endwords):
        """-> the word one LINE carries at its binding site in one GROUP.

        The end word when the group binds at the default slot — read off the
        `endwords` array the caller already holds, so the ordinary path costs
        nothing and is byte-identical — and the resolved span's own label
        otherwise. One definition, so `must_answer`, `must_rhyme_with` and the
        candidate field's call words cannot disagree about which word this
        line is being asked about (doctrine 1).
        """
        if not m.slots_declared():
            return endwords[line - 1]
        slot = m.slot_of(k, line)
        if _SL.is_default(slot):
            return endwords[line - 1]
        return _SL.resolve(self.lex, lines[line - 1], slot)[1]

    def _slot_score(self, lines, slot_a, slot_b, profile=None):
        """-> (score, label_a, label_b) for one DECLARED-SLOT pair.

        THE SAME COMPARATOR, A DIFFERENT SPAN. `best_score` is what the band
        and every threshold in this repository were calibrated on, so a
        binding that is not at a line's end is scored by it too — the
        placement moves, the judge does not. Anything else would put a
        second comparator behind one verdict (doctrine 1), and the whole
        point of the slot coordinate is that WHERE is declared while WHAT
        COUNTS stays one answer.

        NOT FOLDED INTO `_matrix`, which is a per-LINE object: the matrix is
        n x n over lines and a slot pair is not a cell of it. It is computed
        per pair and cached on the pair, because only a mandate that declares
        a slot pays for one — an ordinary end-rhyme mandate never reaches
        this method.

        The two labels are what a finding NAMES. For a default slot that is
        the line's end word, byte-identically; for any other it is the words
        the resolved span actually covers, so a report about a mid-line
        binding quotes text a reader can find in the line rather than a
        syllable index.
        """
        key = (tuple(lines), slot_a, slot_b, self._promote(), profile)
        hit = self._slot_cache.get(key)
        if hit is not None:
            return hit
        anc_a, lab_a, _ = _SL.resolve(self.lex, lines[slot_a.line - 1],
                                      slot_a, promote=self._promote())
        anc_b, lab_b, _ = _SL.resolve(self.lex, lines[slot_b.line - 1],
                                      slot_b, promote=self._promote())
        s = best_score(anc_a, anc_b, self.decl, lab_a, lab_b, profile=profile)
        out = (s, lab_a, lab_b)
        if len(self._slot_cache) > 512:
            self._slot_cache.clear()
        self._slot_cache[key] = out
        return out

    # -- grading the mandate ----------------------------------------------

    def grade(self, lines, mandate=None, profile=None, sections=None, *,
              _only_groups=None, _verdicts_only=False, _moot=None,
              _schema_report=True):
        """The mandate, diffed against the graph. -> dict, group-scoped.

        `sections` IS THE STANZA GROUND AND IT IS PASSED, NEVER INVENTED
        (2026-08-22). Five registry schemas declare `frame="stanza"` —
        `analysed rhyme`, `blues AAB stanza`, `dvitiyakshara-prasa`, `monai`,
        `monorhyme / leash` — and every one refuses without it. `grade()` is
        handed lines with the blank lines already stripped, so it has NO
        ground of its own, and handing `build_stream` an all-zero stanza
        vector to make `supply('stanza')` say `present` is precisely the
        defect `MISSING.md` M-39(b) closed: a frame asserted where there is
        none, letting five schemas quantify over one stanza and report the
        result as measurement. So the ground comes from the CALLER — a
        per-line section list, which `inspect()` derives from the blueprint
        the writer declared. No blueprint, no sections, and the five schemas
        go on refusing, which is the honest answer and not a gap.

        This is `check_scheme` generalised off letters. Same primitives, same
        order of tests, same constants — deliberately, because the two must
        agree pair for pair wherever a letter scheme exists, and
        `test_revise.py` asserts that on the sonnet scheme and on the song's
        own 41-character mandate. What is new is that every verdict carries
        the GROUP it is about, so a pivot in two groups produces two verdicts
        rather than one, and `pairs_mandated / pairs_judged / pairs_refused`
        stay three separate counts (doctrine 79).
        """
        m = self.mandate(lines, mandate)
        _, endwords, records, matrix = self._matrix(lines, profile=profile)
        pairs = m.pairs()
        # Internal candidate projection: keep the full draft, mandate and
        # schema frames, but judge only requested group obligations. The
        # disjunctive reading needs every group's collateral verdicts.
        if _only_groups is not None and self.rdecl.overlap_rule == "disjunctive":
            _only_groups = None
        if _only_groups is not None:
            _only_groups = frozenset(_only_groups)
            pairs = [p for p in pairs if p[2] in _only_groups]
        refusals = refusals_for_pairs(records, sorted({(i - 1, j - 1)
                                                       for i, j, _ in pairs}))

        def _unread_on(i, j):
            # The words the reader could not read on either line of a pair
            # (`line_readability`'s `unreadable`, every token, not only the
            # end word). Only a refusal whose own cause is an unread member
            # carries them (Jony, #687: a placement or declaration refusal
            # does not blame a word, so `Refusal` / `RelationRefused` keep
            # []), so the row names the word it blames
            # instead of `unreadable: []` (#656 item 4). An empty list still
            # means no unread word on either line; it never moves a verdict.
            return list(dict.fromkeys(
                w for ln in (i, j) for w in records[ln - 1]["unreadable"]))
        # M-149(b): THE SKIP SET IS KEYED PER (PAIR, GROUP), NEVER PER PAIR.
        # It held bare `(i, j)` keys, so a refusal minted while judging ONE
        # group's reading of a pair silenced every sibling group's DIFFERENT
        # reading of the same two lines — measured on the first full plan the
        # repaired schema judge graded: groups H (`schema:perfect rhyme`) and
        # I (`schema:anaphora`) on lines (6, 7) were never judged at all,
        # because group J's slot refusal on the same pair landed first. That
        # sharing predates slots and was harmless while every group read the
        # same two end words; a slot web puts several groups on one pair
        # reading different words, and a refusal about one reading is not an
        # answer about another (doctrine 79, at the key's own granularity).
        #
        # A SCALAR end-word refusal poisons exactly the groups that READ the
        # end word: the member's slot is DEFAULT on a line whose end word is
        # unreadable. A group binding the same pair at readable declared
        # tokens keeps its question. The record keeps one entry per pair for
        # rendering and its `groups` names ONLY the poisoned groups — naming
        # a group whose question survived would claim a refusal nobody made.
        # A pair whose unreadable end word no group reads mints NO record.
        refused = set()                     # (i, j, k) triples
        _slotted_scalar = m.slots_declared()
        _kept_refusals = []
        for r in refusals:
            i, j = r["lines"]
            ks = sorted(set(m.groups_of(i)) & set(m.groups_of(j)))
            if _only_groups is not None:
                ks = [k for k in ks if k in _only_groups]
            hit = []
            for k in ks:
                if _slotted_scalar:
                    reads_bad = (
                        (records[i - 1]["final_unreadable"]
                         and _SL.is_default(m.slot_of(k, i)))
                        or (records[j - 1]["final_unreadable"]
                            and _SL.is_default(m.slot_of(k, j))))
                    if not reads_bad:
                        continue
                refused.add((i, j, k))
                hit.append(k)
            if hit:
                r["groups"] = [m.labels[k] for k in hit]
                r["repair_lines"] = [ln for ln in (i, j)
                                     if records[ln - 1]["final_unreadable"]]
                _kept_refusals.append(r)
        refusals = _kept_refusals

        # AND A DECLARED SLOT THAT RESOLVES TO NO ANCHOR IS ALSO A REFUSAL,
        # and it was counted as JUDGED until 2026-08-26 (`MISSING.md` M-144).
        # `refusals_for_pairs` asks the readability record of the END WORD,
        # which is the right question for a group binding at the default slot
        # and THE WRONG WORD for one binding at `1.T5` — `slots.resolve`'s own
        # comment says "the honest answer is NO ANCHOR, the same answer an
        # unreadable end word already gets, and the readability layer already
        # reports", and the readability layer does not report it here because
        # it is looking somewhere else.
        #
        # MEASURED on `songs/crooked_waltz.txt` before the repair: 12 of its
        # 45 binding sites resolve to NO ANCHOR (L1 `T5` is `by`, a function
        # word the phonology cannot anchor), **22 of 47 mandated pairs touch
        # one**, and the triple read `mandated 47, judged 47, refused 0`.
        # `songs/README.md` records that line. A refusal in the JUDGED column
        # is doctrine 79's own error, in a shipped headline count.
        #
        # KEYED PER (PAIR, GROUP), because a slot is a coordinate OF THE GROUP:
        # the same two lines can bind at their ends in one group and at an
        # unanchorable token in another, and those are different questions.
        # Resolution is memoised per (group, line) so a group of nine costs
        # nine resolves and not thirty-six.
        # A WORD PLACE PAST THE END OF ITS LINE IS A FAILED PAIR, NOT A
        # REFUSAL (2026-11-23, the owner's ruling "mark the line"). A group
        # that ties word 8 of a 7-word line asks for a word the line does not
        # have, so the tie is not met: the pair is judged, and fails, and the
        # short line gets one flag saying how long it must be
        # (`pronunciation.short_line_sentence`). It was refused whole before
        # anything was graded (`pronunciation.numbered_groups`), and where a
        # caller's place reached this block it read as NO ANCHOR below, with
        # advice to choose a reading for a word that is not there. Counted
        # under the numbering in force, as the place itself is.
        _short_pairs = {}
        if m.slots_declared():
            from quality import pronunciation as _PRs
            _short_seen, _in_force = {}, _PRs.numbering_of(self.lex)

            def _short(k, line):
                key = (k, line)
                if key not in _short_seen:
                    slot = m.slot_of(k, line)
                    n0 = (None if _SL.is_default(slot)
                          or _SL.as_slot(slot).rule.locus != "any_token"
                          else _SL.token_of(slot))
                    _short_seen[key] = (None if n0 is None else
                                        _PRs.short_place(lines[line - 1],
                                                         n0 + 1, self.lex,
                                                         _in_force))
                    if _short_seen[key] is not None:
                        _short_seen[key] = (n0 + 1, *_short_seen[key])
                return _short_seen[key]

            for i, j, k in pairs:
                short = [(ln, sh) for ln, sh in ((i, _short(k, i)),
                                                 (j, _short(k, j))) if sh]
                if short:
                    _short_pairs[(i, j, k)] = short
            # Failed wins over refused: an end word the scalar block above
            # could not read on the OTHER line does not make a missing word
            # a question nobody can answer.
            _short_labels = collections.defaultdict(set)
            for i, j, k in _short_pairs:
                refused.discard((i, j, k))
                _short_labels[(i, j)].add(m.labels[k])
            _kept_refusals = []
            for r in refusals:
                r["groups"] = [g for g in r["groups"]
                               if g not in _short_labels.get(tuple(r["lines"]), ())]
                if r["groups"]:
                    _kept_refusals.append(r)
            refusals = _kept_refusals

        if m.slots_declared():
            _seen, _slot_ref = {}, []

            def _anchorless(k, line):
                key = (k, line)
                if key not in _seen:
                    slot = m.slot_of(k, line)
                    if _SL.is_default(slot):
                        _seen[key] = None
                    else:
                        anc, label, _ = _SL.resolve(self.lex,
                                                    lines[line - 1], slot)
                        _seen[key] = None if (anc and label) else slot
                return _seen[key]

            for i, j, k in pairs:
                if (i, j, k) in _short_pairs:
                    continue          # failed, not refused: above
                bad = [(ln, sl) for ln, sl in
                       ((i, _anchorless(k, i)), (j, _anchorless(k, j))) if sl]
                if not bad:
                    continue
                refused.add((i, j, k))     # this GROUP's reading, M-149(b)
                _slot_ref.append({
                    "lines": (i, j),
                    "endwords": (endwords[i - 1], endwords[j - 1]),
                    "unreadable": [str(sl) for _, sl in bad],
                    "slot_refusal": True,
                    "repair_lines": [ln for ln, _ in bad],
                    "groups": [m.labels[k]],
                    "reason": (
                        f"the declared slot resolves to NO ANCHOR on "
                        f"{', '.join('L%d' % ln for ln, _ in bad)} — the "
                        f"token that slot names is a word this phonology "
                        f"cannot anchor, so the pair was never compared. "
                        f"NOT a violation and NOT a pass (doctrine 20/79); "
                        f"the end words are shown for orientation and are "
                        f"NOT what this group asked about"),
                })
            refusals.extend(_slot_ref)

        # WHICH (LINE, GROUP) PAIRS WERE NEVER JUDGED. A refusal is not a
        # failure (doctrine 79) and it is not a pass either (doctrine 20), so
        # it is kept apart from `unanswered` below rather than folded into it:
        # the disjunctive excusal may buy nothing with an UNKNOWN, and the
        # reason it may not is different from the reason it may buy nothing
        # with a failure.
        unknown = set()
        verdicts = []
        # THE DECLARED-STRUCTURE ROUTE (phases A/B wired 2026-08-18). A
        # group may declare a catalog row (quality/structures.py) and its
        # pairs are then judged by THAT row's judge — a skothending by its
        # coda demand at its own anchors, alliteration at the head — never
        # by the scalar comparator, whose thresholds and admit set are
        # END-RHYME instruments. The import is paid only when a mandate
        # actually declares one: every mandate that never learned the
        # coordinate takes the byte-identical old path.
        _ST = None
        if getattr(m, "structures", ()) and any(m.structures):
            from quality import structures as _ST_mod
            _ST = _ST_mod
        # THE DECLARED RELATION, same lazy discipline: a mandate that never
        # learned the coordinate pays nothing and takes the byte-identical
        # old path. A NAMED relation costs one `classify_pair` per pair
        # (~1.3 ms, measured 2026-08-22); a coarse CLASS is answered from the
        # score that was computed anyway.
        #
        # THE GATE ASKS BOTH COORDINATES (2026-08-22, owner's instruction
        # "wire Mandate.relations as the default route"). It read
        # `m.relations` alone, and `Mandate.default_relation` — the SAME
        # declaration made once for the whole song instead of once per group
        # — left this None, so `want` was "" on every pair and a mandate
        # that declared its relation at the mandate level was graded by the
        # coarse `admit` set in silence. A declared coordinate read by
        # nothing is the defect this whole route exists to end, and shipping
        # the field without this line would have re-created it in the act of
        # closing it.
        _RT = None
        if ((getattr(m, "relations", ()) and any(m.relations))
                or getattr(m, "default_relation", "")):
            from quality import rhyme_types as _RT_mod
            _RT = _RT_mod

        # THE SCHEMA ROUTE (2026-08-22, owner ruling "everything in the
        # default"). A `schema:` relation is evaluated by
        # `relations.realise()` over the WHOLE DRAFT, so it is realised ONCE
        # here — where the lines are — and handed to the per-pair judge as a
        # set of line pairs. The alternative, calling `realise()` inside the
        # pair loop, would re-enumerate every span in the song for every
        # mandated pair.
        #
        # THE COST IS PAID ONLY BY A MANDATE THAT DECLARES ONE. `_schema_of`
        # returns "" for every class and named relation, so a mandate that
        # never says `schema:` does not import `relations`, does not build a
        # stream, and takes the byte-identical old path — the same lazy
        # discipline the structure and named-relation routes above take.
        _sch_pairs, _stream, _R_ref = {}, None, None
        _stream_marks, _pinned_build = [], {}

        def _reading_build(_RRm):
            # THE ANY-READING RULE's rebuild (owner, 2026-10-01): the same
            # stream as `_grade_stream`, refrain-tail mark and all, under a
            # phonology that pins one whole reading per cause token.
            if "b" not in _pinned_build:
                def _b(ph):
                    st = _RRm.build_stream(
                        lines, ph, sections=sections,
                        stanzas=_RRm.stanzas_from_sections(sections),
                        stanza_source="declared_sections" if sections else "",
                        declaration={"language": "eng"})
                    for _bl in _stream_marks:
                        _RRm.mark_refrain_tail(st, lines=_bl)
                    return st
                _pinned_build["b"] = _RRm.cached_builder(_b)
            return _pinned_build["b"]

        def _grade_stream(_RRm):
            # ONE stream builder for BOTH schema routes — the declared route
            # below and the whole-vocabulary default fan after the pair loop
            # (owner ruling 2026-08-25, M-116). Two spellings of the stanza
            # derivation is how the two routes would drift (doctrine 1).
            return _RRm.build_stream(
                lines, self._relation_phonology(),
                sections=sections,
                stanzas=_RRm.stanzas_from_sections(sections),
                stanza_source="declared_sections" if sections else "",
                declaration={"language": "eng"})
        if _RT is not None:
            _wants = {w for _, _, k in pairs for w in _relations_of(m, k)}
            _schemas = [w for w in _wants if _schema_name_of(_RT, w)]
            if _schemas:
                from quality import relations as _R_mod
                # SECTIONS -> STANZAS, and the derivation is named rather
                # than implied. `build_stream` reads its stanza frame from
                # `stanzas=` (a per-line index), NOT from `sections=`, which
                # only labels units — measured: passing sections alone leaves
                # `supply('stanza')` at `absent`, source `none`. A contiguous
                # run of one declared section IS a stanza boundary, so the
                # index is derived from the runs and `stanza_source` says
                # `declared_sections` so the provenance survives into every
                # report (M-39: a declared list gets a source name, and the
                # name is what tells a reader this was not blank lines).
                _stream = _grade_stream(_R_mod)
                _R_ref = _R_mod
                # THE REFRAIN-TAIL FRAME, DERIVED FROM THE DECLARATION AND
                # NOT FROM A DEFAULT. `epistrophe / radif` and
                # `qafiya (before the radif)` refuse without
                # `frames.refrain_tail`, and `mark_refrain_tail` computes it
                # from the song — but its own docstring records that running
                # it with `lines=None` over a ghazal answers ZERO on 495 of
                # 495, because the fraction is taken over lines that never
                # carried the rhyme. `lines` is documented as "the declared
                # rhyme-bearing subset AS LINE INDICES", and a mandate is
                # exactly that subset, spelled by the writer. So it is passed
                # rather than defaulted: the union of the mandated groups,
                # 0-based. A mandate that declares no schema needing the
                # frame never calls this (doctrine 45 — the coordinate comes
                # from the declaration, not from the checker's guess).
                if any(c == "refrain_tail"
                       for w in _schemas
                       for c in _R_mod.REGISTRY[
                           _schema_name_of(_RT, w)].capabilities()):
                    _bearing = sorted({ln - 1 for g in m.groups for ln in g
                                       if 1 <= ln <= len(lines)})
                    if _bearing:
                        _R_mod.mark_refrain_tail(_stream, lines=_bearing)
                        _stream_marks.append(_bearing)
                for w in _schemas:
                    # Slotted pairs call pair_satisfies below. Enumerating a
                    # whole-song figure for those pairs was unused work (and
                    # multiplied every candidate verification by every named
                    # figure). Default-slot consumers retain the full graph.
                    needs_instances = any(
                        w in _relations_of(m, k) and
                        (not m.slots_declared() or
                         (_SL.is_default(m.slot_of(k, i)) and
                          _SL.is_default(m.slot_of(k, j))))
                        for i, j, k in pairs)
                    if not needs_instances:
                        continue
                    _canon = _schema_name_of(_RT, w)
                    _requested = {(i, j) for i, j, k in pairs
                                  if w in _relations_of(m, k) and
                                  (not m.slots_declared() or
                                   (_SL.is_default(m.slot_of(k, i)) and
                                    _SL.is_default(m.slot_of(k, j))))}
                    # A DECLARED pair is judged at the pair
                    # (`relations.declared_pair_schema`, M-316): the REGISTRY
                    # row for every schema but those whose figure cannot
                    # answer a two-line question (`chain rhyme (rap)`). The
                    # whole-vocabulary default below reads REGISTRY unchanged.
                    _sch_pairs[w] = _R_mod.line_pairs_for(
                        _R_mod.declared_pair_schema(_R_mod.REGISTRY[_canon],
                                                    promote=self._promote()),
                        _stream, requested_pairs=_requested)
        # THE SLOT PATH, and it is entered only by a mandate that declares
        # one. `slots_declared()` is False for every mandate written before
        # the coordinate existed and for every ordinary end-rhyme mandate, so
        # those runs take the cached `matrix` exactly as they always have —
        # byte-identical, and cheaply, since the matrix is computed once per
        # draft while a slot pair is scored per pair.
        _slotted = m.slots_declared()
        for (i, j, k) in pairs:
            if (i, j, k) in _short_pairs:
                # A FAILED PAIR WITH NOTHING TO SCORE (above): a verdict whose
                # `why` is the short line's sentence, and whose `short` names
                # each short side, so `inspect` files the flag on that line.
                _ew = (endwords[i - 1], endwords[j - 1])
                verdicts.append({
                    "lines": (i, j), "group": k, "label": m.labels[k],
                    "members": list(m.groups[k]), "endwords": _ew,
                    "score": 0.0, "relations": [], "admitted": [],
                    "satisfied_by": [], "spans": None, "attribution": "",
                    "structure": None, "flags": [],
                    "short": [{"line": ln, "token": n, "words": w,
                               "left_out": lo}
                              for ln, (n, w, lo) in _short_pairs[(i, j, k)]],
                    "why": " ".join(_PRs.short_line_sentence(
                        ln, w, n, f"Group {m.labels[k]}", lo)
                        for ln, (n, w, lo) in _short_pairs[(i, j, k)])})
                continue
            if (i, j, k) in refused:
                unknown.add((i, k))
                unknown.add((j, k))
                continue
            # WHERE THIS PAIR BINDS. Default slots read the precomputed
            # matrix; a declared slot is resolved and scored on its own span,
            # through the SAME comparator — `best_score` — so a mid-line or
            # line-initial binding is judged by the instrument the band was
            # calibrated on rather than by a second reading invented for it.
            slot_i = slot_j = None
            if _slotted:
                slot_i, slot_j = m.slot_of(k, i), m.slot_of(k, j)
            if slot_i is not None and not (_SL.is_default(slot_i)
                                           and _SL.is_default(slot_j)):
                s, ew_i, ew_j = self._slot_score(
                    lines, slot_i, slot_j, profile=profile)
            else:
                s = matrix[i - 1][j - 1]
                ew_i, ew_j = endwords[i - 1], endwords[j - 1]
            member_lexicons = None
            member_phons = None
            if getattr(self.lex, "pronunciations", ()):
                from quality.pronunciation import for_member
                from quality.phonology.eng import English
                try:
                    member_lexicons = tuple(for_member(self.lex, lines[n-1], word,
                        _SL.token_of(slot or n)) for n, word, slot in
                        ((i, ew_i, slot_i), (j, ew_j, slot_j)))
                    member_phons = tuple(English(fallback=self._relation_phonology().fallback,
                        lexicon=reader) for reader in member_lexicons)
                except ValueError as e:
                    refusals.append({"lines": (i, j), "endwords": (ew_i, ew_j),
                        "unreadable": [], "groups": [m.labels[k]], "reason": str(e)})
                    refused.add((i, j, k))
                    unknown.update(((i, k), (j, k)))
                    continue
            rels = frozenset(s["relations"])
            admitted = admitted_relations(
                s, self.decl.theta_rhyme, frozenset(self.decl.admit),
                self.decl.theta_by_relation)
            why = None
            struct = m.structure_of(k) if _ST is not None else None
            wants = _relations_of(m, k) if _RT is not None else ()
            _nondefault_struct = _ST is not None and struct != _ST.DEFAULT
            _coarse = ((not wants and not _nondefault_struct)
                       or (bool(wants) and all(str(w).startswith("class:")
                                               for w in wants)))
            # KEYED AS `coarse_relation_consensus` KEYED ITS OWN LOOKUP
            # until 2026-11-23 (fold, lower, strip boundary punctuation).
            # Since then the consensus counts an edge-marked word's readings
            # as spelled (`end_word_readings`) and this gate keeps the bare
            # key: it only decides whether a refusal is possible, and with
            # quantifier "any" the consensus refuses only an end word it
            # cannot read at all, which a word with readings never is.
            # Earlier still it read `str(w).lower()` (until 2026-09-24), so a QUOTED end word --
            # the sonnets' `'Will'` -- missed `entries` and was never asked
            # for consensus, while `check_scheme` (which asks every mandated
            # pair) refused it: under #375's `nucleus_agreement="licensed"`
            # will's reduced reading W AH0 L no longer agrees with still/
            # kill/fulfil, and the two graders split 936/128 vs 942/122 on
            # exactly those six pairs (sonnets 133, 134, 141).
            from lyric_harness import fold_apostrophes as _fold
            _ambiguous = any(
                len(self.lex.entries.get(
                    _fold(str(w)).lower().strip("'\".,;:!?()[]"), ())) > 1
                for w in (ew_i, ew_j))
            if _coarse and _ambiguous:
                _default_slots = slot_i is None or (_SL.is_default(slot_i) and _SL.is_default(slot_j))
                from quality.rhyme_types import coarse_relation_consensus
                # One consensus per required class (each must hold under
                # every reading); the default asks the admit predicate.
                _consensus = True
                for _cw in (wants or (None,)):
                    if coarse_relation_consensus(
                            self.lex, lines[i - 1] if _default_slots else ew_i,
                            lines[j - 1] if _default_slots else ew_j,
                            self.decl,
                            relation=str(_cw).split(":", 1)[1] if _cw else None,
                            profile=profile, promote=self._promote(),
                            member_lexicons=member_lexicons if not _default_slots else None) is None:
                        _consensus = None
                        break
                if _consensus is None:
                    refusals.append({"lines": (i, j), "endwords": (ew_i, ew_j),
                                     "unreadable": [], "groups": [m.labels[k]],
                                     "reason": "the declared relation differs across unresolved pronunciation readings"})
                    refused.add((i, j, k))
                    unknown.update(((i, k), (j, k)))
                    continue
            # The readings each declared relation was satisfied under, when
            # it held only under one (CLAUDE.md standing rule 5).
            _pair_readings = {}
            # ~~if "REPEAT" in rels and not any(<a schema want>): why =
            # "REPEAT not rhyme (identical word)"~~ -- REMOVED 2026-11-20 with
            # the strict repeat licence (owner's rulings: a word may rhyme
            # with itself, and the old-rule setting is gone). An identical
            # word is judged under its group's relation like any other pair:
            # it passes where that relation holds and fails where it does
            # not (a named type with its own onset rule keeps that rule).
            # The comment the branch carried, kept for its history:
                # Identity is its own question under EVERY structure — the
                # returns/licence machinery owns it, and an identical word
                # trivially "satisfying" an alliteration demand is exactly
                # the laziness that machinery exists to adjudicate.
                # EXCEPT WHERE THE GROUP DECLARED A SCHEMA (M-124,
                # 2026-08-25): a `RelationSchema` carries its own
                # `IdentityRule`, which IS the declared identity ruling for
                # that group — anaphora's is token-AGREE, so identical bound
                # words are the requirement, not the laziness, and charging
                # REPEAT here made the grader refuse exactly what the
                # mandate asked for (one repository, two answers about one
                # pair — the M-59 shape at the identity coordinate). And a
                # Differ-identity schema judged on SEARCHED spans (internal
                # rhyme) reads nothing off the bound words at all, so the
                # pre-emption was answering a question the schema does not
                # ask there. The schema route below adjudicates identity on
                # the schema's own spans through `realise()`'s IdentityRule;
                # a BARE group and a class/type relation keep this branch
                # byte-identically (doctrine 3 stands: REPEAT is still not
                # rhyme where nothing declared otherwise).
            if wants or _nondefault_struct:
                # EVERY DECLARED REQUIREMENT IS ASKED: each relation the group
                # names (the pair must stand in all of them), then the
                # declared structure, if any. A refusal on any one refuses.
                _refused_here = False
                for want in wants:
                    _rwit = None
                    # THE GROUP DECLARED WHAT RELATION IT WANTS. This is the
                    # coordinate `admits()` could never carry: `admits()` is ONE
                    # global set answering "what satisfies ANY mandate", so
                    # widening it makes every requirement looser. Asked per
                    # group, the same question is STRICTER — a group declaring
                    # ASSONANCE is not satisfied by a perfect rhyme.
                    #
                    # POSITION IS DECLARED, NOT ASSUMED. 31 of the 49 named types
                    # require one and `classify_pair` cannot know it (M-34).
                    # ~~A mandate's groups are end-rhyme groups by construction,
                    # so 'end' is the honest value here and is passed explicitly
                    # — a checker picking it silently would be the bug (doctrine
                    # 45), and it is exactly the wrong value for the internal,
                    # head, leonine, cross and holorhyme relations, which this
                    # path therefore cannot yet mandate.~~
                    # SUPERSEDED 2026-08-23 (doctrine 17, the strike stays
                    # visible): the first clause stopped being true when
                    # `Mandate.loci` shipped, and the sentence's own second half
                    # is the specification it was superseded by. A group's
                    # members now DECLARE where they bind, so the position comes
                    # from the declaration — `slots.position_of` — and 'end' is
                    # what a default slot resolves to rather than what every
                    # group is assumed to be. The head, internal and cross
                    # relations this comment named as unreachable are reachable
                    # by declaring the placement their own definitions require.
                    # M-148 (P2): A SCHEMA RELATION AT A DECLARED SLOT IS JUDGED
                    # AT THE DECLARED TOKENS. The instances route below hands the
                    # judge `line_pairs_for`'s answer, and `realise()` enumerates
                    # spans at the schema's OWN loci — measured (M-148 E2), the
                    # CLASS route reads a `1.T2`-to-`2.end` binding correctly
                    # while the schema route judged placements the writer never
                    # declared. `relations.pair_satisfies` keeps the schema's own
                    # anchors, channels and identity rules and takes only WHICH
                    # word from the slot; a default-slot mandate keeps the
                    # instances route, whose loci for an end-anchored schema ARE
                    # the declared placement.
                    _sch_name = _schema_name_of(_RT, want)
                    _via_pair = bool(
                        _sch_name and _stream is not None and slot_i is not None
                        and not (_SL.is_default(slot_i)
                                 and _SL.is_default(slot_j)))
                    if _via_pair:
                        _ti = _SL.token_of(slot_i)
                        _tj = _SL.token_of(slot_j)
                        if _ti is None or _tj is None:
                            refusals.append({
                                "lines": (i, j),
                                "endwords": (ew_i, ew_j),
                                "unreadable": [],
                                "groups": [m.labels[k]],
                                "reason": (f"the declared relation {want!r} is a "
                                           f"schema and a member's slot binds no "
                                           f"single token (a whole-line slot), "
                                           f"so the declared-token route cannot "
                                           f"bind it — REFUSED, not failed "
                                           f"(doctrine 79)")})
                            refused.add((i, j, k))
                            unknown.add((i, k))
                            unknown.add((j, k))
                            _refused_here = True
                            break
                        # The declared row at the declared tokens: the
                        # promoted final where the declaration promotes it
                        # (`relations.declared_token_schema`, M-319).
                        _out, _rwit = _R_ref.pair_satisfies_any(
                            _R_ref.declared_token_schema(
                                _R_ref.REGISTRY[_sch_name],
                                promote=self._promote()), _stream,
                            (i - 1, _ti), (j - 1, _tj),
                            _reading_build(_R_ref))
                        if isinstance(_out, _R_ref.Refusal):
                            refusals.append({
                                "lines": (i, j),
                                "endwords": (ew_i, ew_j),
                                "unreadable": [],
                                "groups": [m.labels[k]],
                                "reason": (f"the declared relation {want!r} "
                                           f"cannot be judged at the declared "
                                           f"tokens: {_out.detail} — REFUSED, "
                                           f"not failed (doctrine 79)")})
                            refused.add((i, j, k))
                            unknown.add((i, k))
                            unknown.add((j, k))
                            _refused_here = True
                            break
                        ok = _out
                    else:
                        try:
                            instances = _sch_pairs.get(want)
                            if (_sch_name and _stream is not None
                                    and isinstance(instances, _R_ref.Refusal)
                                    and _R_ref._recoverable_span_tokens(
                                        _R_ref.declared_pair_schema(
                                            _R_ref.REGISTRY[_sch_name],
                                            promote=self._promote()),
                                        _stream, (i, j), instances)):
                                instances = _R_ref.LinePairResults((), {(i, j)})
                            ok = _RT.satisfies_relation(
                                want, rels, ew_i, ew_j,
                                self._relation_phonology(),
                                position=_SL.position_of(slot_i or i),
                                lines=(i, j), instances=instances,
                                member_phons=member_phons)
                            if (ok is None and _sch_name and _stream is not None
                                    and hasattr(instances, "verdict")):
                                ok, _rwit = _R_ref.resolve_line_pair(
                                    _R_ref.declared_pair_schema(
                                        _R_ref.REGISTRY[_sch_name],
                                        promote=self._promote()),
                                    _stream, (i, j), _reading_build(_R_ref))
                        except _RT.RelationRefused as e:
                            refusals.append({
                                "lines": (i, j),
                                "endwords": (ew_i, ew_j),
                                "unreadable": [],
                                "groups": [m.labels[k]],
                                "reason": (f"the declared relation {want!r} "
                                           f"cannot be judged here: {e} — "
                                           f"REFUSED, not failed "
                                           f"(doctrine 79)")})
                            refused.add((i, j, k))
                            unknown.add((i, k))
                            unknown.add((j, k))
                            _refused_here = True
                            break
                    if ok is None:
                        # The phonology could not read a member, or the
                        # classification is indeterminate. A refusal, never a no
                        # — reading it as a failure charges the writer for a word
                        # the engine cannot pronounce (doctrine 79).
                        #
                        # WHICH MEMBER, WHEN IT IS KNOWN (2026-11-15). A type
                        # read at a place the bound word does not have (a final
                        # unstressed syllable, in a word that ends stressed)
                        # was reported as this same sentence, and the lines'
                        # words with two readings were listed beside it: a
                        # writer was sent to choose among dictionary readings,
                        # none of which has the place. The member, its word and
                        # the place the type reads are named, and only that
                        # line is offered for repair. What is checked is every
                        # whole DICTIONARY reading: a declared reading can
                        # supply the place (--pronunciations, basis declared),
                        # and the sentence says so.
                        _un = ()
                        if _via_pair:
                            _un = _R_ref.pair_unanchored_any(
                                _R_ref.declared_token_schema(
                                    _R_ref.REGISTRY[_sch_name],
                                    promote=self._promote()), _stream,
                                (i - 1, _ti), (j - 1, _tj),
                                _reading_build(_R_ref))
                        if _un:
                            from quality.plan import span_read_words as _read
                            _named = [((i, ew_i), (j, ew_j))[n] + (_read(rule),)
                                      for n, rule in _un]
                            refusals.append({
                                "lines": (i, j),
                                "endwords": (ew_i, ew_j),
                                "unreadable": [],
                                "groups": [m.labels[k]],
                                "cause": "anchor",
                                "repair_lines": [ln for ln, _, _ in _named],
                                "unanchored": _named,
                                "reason": (
                                    f"the declared relation {want!r} reads "
                                    + " and ".join(
                                        f"L{ln} {w!r} {how}"
                                        for ln, w, how in _named)
                                    + ", and no dictionary reading of the word "
                                      "has such a place, so the pair was never "
                                      "compared — REFUSED, not failed "
                                      "(doctrine 79). To clear it, change the "
                                      "word, or declare a reading that has "
                                      "that place (`pronunciations`)")})
                            refused.add((i, j, k))
                            unknown.add((i, k))
                            unknown.add((j, k))
                            _refused_here = True
                            break
                        refusals.append({
                            "lines": (i, j),
                            "endwords": (ew_i, ew_j),
                            "unreadable": _unread_on(i, j),
                            "groups": [m.labels[k]],
                            "reason": (f"the declared relation {want!r} has no "
                                       f"coordinates in this pair (a member the "
                                       f"phonology refuses, or an indeterminate "
                                       f"classification) — REFUSED, not failed "
                                       f"(doctrine 79)")})
                        refused.add((i, j, k))
                        unknown.add((i, k))
                        unknown.add((j, k))
                        _refused_here = True
                        break
                    if ok and _rwit:
                        _pair_readings[want] = _rwit
                    if not ok:
                        why = (f"does not satisfy the declared relation {want!r} "
                               + (f"— judged by the schema's own channels at the "
                                  f"DECLARED tokens "
                                  f"(relations.pair_satisfies), not at the "
                                  f"schema's own loci"
                                  if _via_pair else
                                  f"— judged by the named-type engine at that "
                                  f"relation's own coordinate, not by the scalar "
                                  f"comparator's admit set"))
                        if _via_pair:
                            # WHICH CLAUSE (2026-11-15). The rule is several
                            # clauses and the writer was told only that the
                            # pair fails it. Each part that says no on its
                            # own is named in the brief's own words.
                            _dsch = _R_ref.declared_token_schema(
                                _R_ref.REGISTRY[_sch_name],
                                promote=self._promote())
                            _parts = _R_ref.pair_failed_parts_any(
                                _dsch, _stream, (i - 1, _ti), (j - 1, _tj),
                                _reading_build(_R_ref))
                            if _parts:
                                from quality.plan import failed_clauses as _fc
                                why += ("; where P is on L%d and Q on L%d, it "
                                        "fails: %s" % (i, j, "; ".join(
                                            _fc(_dsch, _parts))))
                        elif _sch_name and _stream is not None:
                            # THE WHOLE-LINE ROUTE NAMES ITS CLAUSE TOO
                            # (stage 4, 2026-11-16): the identity rule that
                            # says no, in the brief's own words, and its
                            # count ("2 words differ").
                            _wl = _R_ref.whole_line_identity_failures(
                                _R_ref.REGISTRY[_sch_name], _stream,
                                i - 1, j - 1)
                            if _wl:
                                from quality.plan import failed_clauses as _fc
                                _wsch = _R_ref.REGISTRY[_sch_name]
                                why += ("; where N is L%d and M is L%d, it "
                                        "fails: %s" % (i, j, "; ".join(
                                            f"{c} ({r.note})" for c, (_, r)
                                            in zip(_fc(_wsch, [
                                                ("identity", n)
                                                for n, _ in _wl]), _wl))))
                    if why is not None:
                        break
                if _refused_here:
                    continue
                if why is None and _nondefault_struct:
                    # A GROUP BOUND AT THE ROW'S OWN PLACEMENT supplies it
                    # (Boris's review of #911): an initial-alliteration group
                    # at two head slots (N.head, or N.T1, which binds the
                    # line's first word) chose its words by that placement,
                    # so the judge is told; any other binding still refuses.
                    _row = _ST.get(struct)
                    _supplies = ()

                    def _places(slot, pos):
                        if slot is None:
                            return False
                        if _SL.position_of(slot) == pos:
                            return True
                        return pos == "head" and _SL.token_of(slot) == 0
                    if (_row.kind == "cell"
                            and _places(slot_i, _row.cell[3])
                            and _places(slot_j, _row.cell[3])):
                        _supplies = ("position",)
                    sv = _ST.judge(struct, ew_i, ew_j, member_phons=member_phons,
                                   supplies=_supplies)
                    if sv is None:
                        # Readings that disagree are settled by declaring the
                        # intended one; an unreadable member or a refused
                        # anchor is not. Say which, so the instruction fits.
                        _by_readings = _ST.undecided_by_readings(
                            struct, ew_i, ew_j, member_phons=member_phons)
                        # A ROW WHOSE COORDINATE TWO WORDS DO NOT CARRY
                        # (bug-hunt finding 19): a line placement, a member
                        # boundary, a historical sound. Named as such, so the
                        # writer is not sent looking for an unreadable word.
                        _unjudged = _row.unjudged_axes(_supplies)
                        refusals.append({
                            "lines": (i, j),
                            "endwords": (ew_i, ew_j),
                            "unreadable": ([] if _by_readings
                                           else _unread_on(i, j)),
                            # The scalar refusals get their "groups" annotated
                            # in one pass above, BEFORE this loop runs — a
                            # record minted here must carry its own or the
                            # SCHEME_UNREADABLE renderer KeyErrors. This one
                            # names group k alone, deliberately: the refusal
                            # is about THIS group's declared structure, not
                            # about every group the pair happens to share.
                            "groups": [m.labels[k]],
                            "cause": ("structure" if _unjudged else
                                      "readings" if _by_readings else
                                      "unreadable"),
                            "reason": (f"the declared structure {struct!r} "
                                       f"names "
                                       + ", ".join(f"{ax} {val!r}" for ax, val
                                                   in _unjudged)
                                       + ", which two end words do not "
                                       f"carry, so the catalog cannot judge "
                                       f"it here — REFUSED, not failed "
                                       f"(doctrine 79). Declare a structure "
                                       f"whose coordinates are in the words, "
                                       f"or declare none"
                                       if _unjudged else
                                       f"the declared structure {struct!r} "
                                       f"cannot be judged on this pair: a word "
                                       f"here has more than one reading and "
                                       f"they disagree on what the structure "
                                       f"compares — UNDECIDED, not failed "
                                       f"(doctrine 79). Choose the intended "
                                       f"reading from pronunciation_options, "
                                       f"declare it in `pronunciations`, and "
                                       f"regrade"
                                       if _by_readings else
                                       f"the declared structure {struct!r} has "
                                       f"no coordinates in this pair (a "
                                       f"refused anchor or an unreadable "
                                       f"member) — REFUSED, not failed "
                                       f"(doctrine 79)")})
                        refused.add((i, j, k))
                        unknown.add((i, k))
                        unknown.add((j, k))
                        continue
                    if not sv:
                        why = (f"does not satisfy the declared structure "
                               f"{struct!r} — judged by the catalog's own "
                               f"{_ST.get(struct).kind} judge at that "
                               f"structure's anchors, not by the scalar "
                               f"comparator")
            elif NO_ANCHOR in rels:
                why = "NO_ANCHOR: nothing to compare (not a rhyme verdict)"
            elif not admitted:
                # A pair satisfies a bare group when it stands in ANY
                # admitted relation at that relation's own cut; the schema
                # pass below then judges it against the whole vocabulary.
                # One sentence with `check_scheme` (lyric_harness).
                from lyric_harness import unadmitted_reason as _UR
                why = _UR(s, self.decl)
            verdicts.append({"lines": (i, j), "group": k,
                             "label": m.labels[k],
                             "members": list(m.groups[k]),
                             "endwords": (ew_i, ew_j),
                             "score": s["total"],
                             "relations": sorted(rels),
                             "admitted": sorted(admitted),
                             # What satisfied the group: the declared
                             # relations (and structure) when it declared
                             # any, else every admitted relation (the
                             # schema pass below adds the schemas).
                             "satisfied_by": ([] if why is not None else
                                              (list(wants) + ([struct] if
                                               _nondefault_struct else []))
                                              if (wants or _nondefault_struct)
                                              else sorted(admitted)),
                             # THE NUMBER'S OWN PROVENANCE, CARRIED (M-253,
                             # 2026-09-06). This is the `Scored` that JUDGED
                             # the pair — the matrix cell for a default slot,
                             # `_slot_score`'s object for a declared one —
                             # so a renderer that wants to print the spans
                             # beside the words reads THIS and never
                             # re-derives them from the end-word matrix,
                             # which is the wrong object for a slotted pair.
                             "spans": s.get("spans"),
                             # BACKLOG 1.2 — "" unless the two end words this
                             # verdict names are NOT what produced the score.
                             "attribution": self._attribution(
                                 s, ew_i, ew_j),
                             # WHICH JUDGE ANSWERED. A catalog row name when
                             # the mandate declared the coordinate (the
                             # DEFAULT name for its undeclared groups), and
                             # None when the mandate never learned it at all
                             # — in which case the catalog default applies BY
                             # DEFINITION, and the default's spelling is not
                             # repeated here because `structures.DEFAULT` is
                             # its one statement (doctrine 1) and paying the
                             # catalog import on every structureless grade()
                             # is what the lazy gate above exists to avoid.
                             "structure": struct,
                             # THE COMPARATOR'S OWN DISCLOSURES, CARRIED
                             # (2026-09-02, E-5 / M-136): `score()` says
                             # on its flags what it never asked or could
                             # not hear (`identity: not asked`,
                             # `conjunctive band: off`, `coda: no
                             # evidence`), and a verdict that dropped them
                             # read exactly like one with nothing to say.
                             # A copy of the record, gating nothing.
                             "flags": list(s.get("flags") or []),
                             **({"readings": _pair_readings}
                                if _pair_readings and why is None else {}),
                             "why": why})

        # Doctrine 3, resolved PER PAIR by the mandate's own declaration
        # first, and by the song-wide `repeat_licence` switch only where the
        # mandate does not decide. A `Return` object says, per pair, whether
        # an identical word there is REQUIRED (a verbatim return), LICENSED
        # (a declared-but-not-verbatim return), or neither -- and a pair the
        # mandate never put in a `Return` at all (a plain letter scheme, or
        # a `Cover` with no returns) is UNDECLARED for this question on every
        # pair, which is exactly the switch's old blanket behaviour and
        # keeps every caller that never declared a return unaffected.
        # BEFORE THIS FIX: the switch applied to every REPEAT in the song at
        # once, so a declared VERBATIM return -- required to repeat by the
        # mandate itself -- was flagged as a violation under the default
        # "unlicensed" setting, and `revise_loop` would then try to "fix" a
        # refrain that was already correct.
        # ALL SCHEMAS (~~77~~ ~~78~~ ~~80~~ 79) ARE IN THE DEFAULT — ruling 2026-08-25, OWNER RULING, the
        # second half of the instruction whose first half widened the admit
        # set to all four classes on 2026-08-22 (`MISSING.md` M-116, task
        # #86). A mandated pair that declared NO relation and NO structure is
        # satisfied when ~~its two lines~~ THE TWO WORDS ITS GROUP BINDS
        # stand in ANY schema the vocabulary names (AMENDED 2026-10-02 by
        # owner ruling, `MISSING.md` M-317: two lines relating at words the
        # group does not bind no longer satisfy it), judged by the SAME
        # instrument the declared route uses —
        # `relations.line_pairs_for` over one shared stream — so there is no
        # second judge to drift from (doctrine 1). Declaring a relation
        # remains the NARROWING move and is untouched: a group that says
        # `class:ASSONANCE` or `schema:pararhyme` is satisfied by exactly
        # that. An identical word stays in its relation set but its
        # verdict is the returns/licence machinery's (doctrine 3). A pair's
        # schemas are recorded on every verdict (`schemas`, `satisfied_by`).
        # A caller who NARROWED `Declaration.admit` has declared what
        # satisfies them; `lyric_harness.admit_is_default` is that gate,
        # shared with `check_scheme`.
        # THE GROUP-LEVEL GATE IS `self.schema_route_open` AND NOTHING ELSE
        # (`MISSING.md` M-139): one definition of which groups accept any
        # relation, read here and by `brief()`.
        # EVERY GRADED PAIR IS JUDGED AGAINST THE WHOLE VOCABULARY — not
        # only the pairs the coarse relations failed. Each verdict's relation
        # set gains every schema its BOUND WORDS stand in; in a group whose
        # route is open (nothing narrowed or declared), a pair is satisfied
        # when ANY relation in that set holds.
        # A short pair (`_short_pairs`) binds a word its line does not have:
        # no schema can hold there, and none is asked.
        _open = [v for v in verdicts if not v.get("short")
                 and self.schema_route_open(m, v["group"])]
        # `_verdicts_only` (a TRIAL grade, `declared_offer`): the caller reads
        # only violations and refusals, and a pair's schemas can change
        # those only where the group's route is open and the coarse
        # relations failed it. The same judge answers those pairs; the
        # reporting-only schema sets of every other pair are not computed.
        # REPEAT pairs are asked too (2026-10-27, end-of-day plan, #519):
        # identical bound words that satisfy a type are not charged.
        _asked = ([v for v in _open if v["why"]]
                  if _verdicts_only else
                  [v for v in verdicts if not v.get("short")])
        # `_moot` (a trial grade only): obligations (i, j, group) whose
        # answer the caller reads the same satisfied or undecided -- it left
        # them undecided on the draft before the change, and the change was
        # not asked to answer them. One that cannot end FAILED is left
        # undecided without the search (`can_stay_open`). Conjunctive only:
        # the disjunctive rule reads per-line answers across obligations.
        if not (_verdicts_only and self.rdecl.overlap_rule == "conjunctive"):
            _moot = None
        if _asked:
            from quality import relations as _RF
            # THE BOUND WORDS (owner ruling 2026-10-02): a group binds a
            # word on each line (its slot; the last word by default), and a
            # pair stands in a schema only through an instance covering both
            # bound words. Two groups can bind one line pair at different
            # words, so each distinct binding of a pair is asked on its own.
            _rounds = []
            for v in _asked:
                i, j = sorted(v["lines"])
                b = (_SL.token_of(m.slot_of(v["group"], i)),
                     _SL.token_of(m.slot_of(v["group"], j)))
                for rnd in _rounds:
                    if rnd.get((i, j), b) == b:
                        rnd[(i, j)] = b
                        v["_round"] = rnd
                        break
                else:
                    _rounds.append({(i, j): b})
                    v["_round"] = _rounds[-1]
            _wvps = {}
            for rnd in _rounds:
                _wvps[id(rnd)] = _RF.whole_vocabulary_pairs(
                    lines, self._relation_phonology(), sections=sections,
                    bearing={ln - 1 for g in m.groups for ln in g
                             if 1 <= ln <= len(lines)},
                    requested_pairs=set(rnd),
                    # A trial grade reads pass/fail only: stop asking a pair
                    # once one satisfier holds it (the answer cannot move).
                    settle=_verdicts_only, bound=rnd)
                if not _verdicts_only and hasattr(_wvps[id(rnd)], "listed"):
                    # THE RULE-5 LISTING (M-322, 2026-10-30): `schemas`
                    # names every schema some whole reading holds, not only
                    # the definite ones.
                    # `_schema_report=False` (a caller that reads verdicts,
                    # bans and refusals but no pair's schema list --
                    # `capacity._group_measurement`) resolves only the pairs
                    # whose verdict the listing can move: an open route the
                    # coarse relations failed. Every other pair's listing
                    # only adds names to `schemas`/`relations`. On the
                    # capacity witness EA-R (39 words, 741 pairs) the full
                    # listing was 334.5 of the grade's 357.2 s (7,387
                    # resolutions), with every verdict, ban and count the
                    # same without it (2026-10-31).
                    _wvps[id(rnd)] = _wvps[id(rnd)].listed(
                        None if _schema_report else
                        {tuple(sorted(v["lines"])) for v in _asked
                         if v.get("_round") is rnd and v["why"]
                         and self.schema_route_open(m, v["group"])})
            _open_ids = {id(v) for v in _open}
            _fan_unknown = set()
            for v in _asked:
                _wvp = _wvps[id(v.pop("_round"))]
                _hit = sorted(_wvp.get(tuple(sorted(v["lines"]))) or ())
                v["schemas"] = _hit
                v["relations"] = sorted(set(v["relations"]) | set(_hit))
                if id(v) not in _open_ids:
                    continue
                # A schema the registry disowns (forbidden / deprecated —
                # homoioteleuton is the ban itself) is recorded as a relation
                # the pair stands in but never satisfies a group.
                _sat = [n for n in _hit if _RF.REGISTRY[n].normative
                        not in ("forbidden", "deprecated")]
                if _sat:
                    v["satisfied_by"] = sorted(set(v["satisfied_by"])
                                               | set(v["admitted"])
                                               | set(_sat))
                    _rd = (getattr(_wvp, "readings", {})
                           .get(tuple(sorted(v["lines"]))) or {})
                    if _rd and all(n in _rd for n in _sat):
                        # Held only under a whole reading: the readings are
                        # named, as on the any-reading route below.
                        v["readings"] = {n: _rd[n] for n in _sat}
                    # IDENTICAL WORDS THAT SATISFY A TYPE ARE NOT CHARGED AS
                    # REPEAT (2026-10-27, end-of-day plan, #519 6448819660):
                    # a pair the whole vocabulary satisfies passes whatever
                    # else it stands in. A mandate that DECLARED the repeat a
                    # violation (`Return`) keeps that requirement.
                    # SINCE 2026-11-20 (owner's ruling: a word may rhyme
                    # with itself) no mandate charges the identity, so an
                    # identical pair is rescued like any other.
                    if v["why"]:
                        v["why"] = None
                # A REPEAT pair goes on to the bound-word and any-reading
                # routes below like any other failed pair (#519 finding b,
                # 2026-10-27): `sea`~`sea` bound at `1.T4`/`2.T4` satisfies
                # `repetition` there, and the instance route above reads only
                # line ends. A mandate that DECLARED the repeat a violation
                # keeps it.
                elif v["why"]:
                    if _moot and (*v["lines"], v["group"]) in _moot:
                        _open_n = [n for n in (getattr(_wvp, "undecided", {})
                                               .get(tuple(sorted(v["lines"])))
                                               or ())
                                   if _RF.REGISTRY[n].normative
                                   not in ("forbidden", "deprecated")]
                        if (_open_n and hasattr(_wvp, "can_stay_open")
                                and _wvp.can_stay_open(v["lines"], _open_n)):
                            i, j = v["lines"]
                            k = v["group"]
                            refusals.append({"lines": (i, j), "endwords": v["endwords"],
                                             "unreadable": [], "groups": [m.labels[k]],
                                             "reason": "the default relation remains unresolved in schema(s): "
                                             + ", ".join(sorted(_open_n))})
                            refused.add((i, j, k))
                            unknown.update(((i, k), (j, k)))
                            _fan_unknown.add(id(v))
                            continue
                    # A GROUP BOUND AWAY FROM THE LINE END (owner ruling
                    # 2026-10-02, the bound words): most schemas stand only
                    # at the line's last word, so the instance route above
                    # cannot reach a head or `T<n>` word with them. Each
                    # schema one token can bind is also asked AT the two
                    # bound words (`pair_satisfies_any`, the declared-token
                    # route's judge, any-reading rule and all).
                    _tsat, _tund = self._bound_token_schemas(
                        _RF, m, v, lines, sections, first=_verdicts_only)
                    if _tsat:
                        v["schemas"] = sorted(set(v["schemas"]) | set(_tsat))
                        v["relations"] = sorted(set(v["relations"])
                                                | set(_tsat))
                        v["satisfied_by"] = sorted(set(v["satisfied_by"])
                                                   | set(v["admitted"])
                                                   | set(_tsat))
                        if any(_tsat.values()):
                            v["readings"] = {n: w for n, w in _tsat.items()
                                             if w}
                        v["why"] = None
                        continue
                    # Refuse only on an undecided schema that COULD satisfy
                    # the group: a disowned one (forbidden / deprecated)
                    # never satisfies, so its indecision cannot move the
                    # verdict, and with every satisfier decided False the
                    # pair stays FAILED.
                    _undecided = [n for n in (getattr(_wvp, "undecided", {})
                                              .get(tuple(sorted(v["lines"])))
                                              or ())
                                  if _RF.REGISTRY[n].normative
                                  not in ("forbidden", "deprecated")]
                    if _undecided and hasattr(_wvp, "resolve_readings"):
                        # THE ANY-READING RULE (owner, 2026-10-01): an
                        # undecided satisfier holds if some whole reading of
                        # the words involved holds it; the readings are
                        # recorded. What stays open is open for a reason
                        # that is not a reading.
                        _rsat, _undecided = _wvp.resolve_readings(
                            v["lines"], _undecided,
                            first_only=_verdicts_only)
                        if _rsat:
                            v["schemas"] = sorted(set(v["schemas"]) | set(_rsat))
                            v["relations"] = sorted(set(v["relations"])
                                                    | set(_rsat))
                            v["satisfied_by"] = sorted(set(v["satisfied_by"])
                                                       | set(v["admitted"])
                                                       | set(_rsat))
                            v["readings"] = _rsat
                            v["why"] = None
                            continue
                    _undecided = sorted(set(_undecided) | set(_tund))
                    if _undecided:
                        i, j = v["lines"]
                        k = v["group"]
                        refusals.append({"lines": (i, j), "endwords": v["endwords"],
                                         "unreadable": [], "groups": [m.labels[k]],
                                         "reason": "the default relation remains unresolved in schema(s): "
                                         + ", ".join(sorted(_undecided))})
                        refused.add((i, j, k))
                        unknown.update(((i, k), (j, k)))
                        _fan_unknown.add(id(v))
            verdicts = [v for v in verdicts if id(v) not in _fan_unknown]

        violations = []
        for v in verdicts:
            if not v["why"]:
                continue
            if "REPEAT" in v["relations"]:
                i, j = v["lines"]
                # 2026-11-20 (owner's ruling: a word may rhyme with itself):
                # the identity itself is never charged. The MANDATE answers
                # first, PER PAIR: a pair its `Return` declarations require or
                # license to repeat is what the writer was asked for, whatever
                # relation it failed (fixed 2026-08-11 -- a per-song switch
                # cannot express a per-pair inversion). A letter scheme is
                # REQUIRE_RHYME everywhere, and its False is the default
                # allowance, not a licence, so it is not asked. Otherwise a
                # REPEAT pair whose relation FAILED is a violation, except
                # under "refrain", which licenses every one.
                req = m.requirement(i, j) if m.returns else None
                if (req is not None and req is not SC.REQUIRE_RHYME
                        and req.decided("repeat_is_violation") == (True, False)):
                    continue
                if self.rdecl.repeat_licence == "refrain":
                    continue
                violations.append(v)
                continue
            violations.append(v)
        repeats = [v for v in verdicts if "REPEAT" in v["relations"]]

        # The DISJUNCTIVE reading, kept reachable so the default is a measured
        # choice. THE CONDITION IS PER LINE, and it is stated per line in
        # every place this repo writes it down: `ReviseDeclaration.
        # overlap_rule` ("a line in k groups must answer ALL k" /
        # "answering one of them excuses the rest") and `quality/schemes.py`'s
        # own argument for the default ("adding a group to a cover can only
        # ever give an OVERLAPPING LINE another way to be excused"). So a line
        # is excused from group k exactly when it belongs to another group it
        # ANSWERS -- every one of its own pairs there judged and passing.
        #
        # A PAIR IS THE REPORTING SHAPE, NOT THE OBLIGATION, and reading it as
        # the obligation was the defect here until 2026-08-13: the excusal
        # fired when EITHER endpoint had another satisfied group, so a line in
        # exactly ONE group -- with no other group to answer and no "rest" to
        # be excused from -- had its ONLY mandated obligation dropped because
        # its PARTNER happened to be a pivot. That line then answered nothing
        # at all and the loop said so nowhere: doctrine 20's vacuous pass, one
        # level down, inside the module written to close it. Both endpoints
        # must be excused, because a violation on (i, j) in group k is the only
        # evidence either line failed k.
        excused = []
        if self.rdecl.overlap_rule == "disjunctive":
            # WHETHER A **LINE** ANSWERS A **GROUP**, per (line, group). The
            # old rule read `satisfied[k]` -- one boolean per GROUP -- and a
            # group-wide flag cannot state a per-line fact: a pivot that
            # rhymes with every other member of group k has ANSWERED k even
            # when two OTHER members of k fail each other, and the flag said
            # it had not. Read off `violations` rather than off the raw `why`
            # for the same reason `violations` exists: a REPEAT the MANDATE
            # requires is the form and not a failure, so it must not count
            # against the line that carries it (doctrine 3, per pair).
            unanswered = set()
            for v in violations:
                unanswered.add((v["lines"][0], v["group"]))
                unanswered.add((v["lines"][1], v["group"]))

            def answers_another(ln, k):
                """-> the OTHER groups of `ln` that `ln` answers in full."""
                return [k2 for k2 in m.groups_of(ln)
                        if k2 != k and (ln, k2) not in unanswered
                        and (ln, k2) not in unknown]

            keep = []
            for v in violations:
                i, j = v["lines"]
                by_i = answers_another(i, v["group"])
                by_j = answers_another(j, v["group"])
                if by_i and by_j:
                    v = dict(v)
                    # WHICH line was excused BY WHICH group. The finding used
                    # to say only that the pair "was excused", which names
                    # neither -- and on an overlapping cover the whole point
                    # is that a line has more than one group to be talked
                    # about (doctrine 2).
                    v["excused_by"] = {ln: [m.labels[k2] for k2 in got]
                                       for ln, got in ((i, by_i), (j, by_j))}
                    excused.append(v)
                else:
                    keep.append(v)
            violations = keep

        # A pair that band-passes while sharing NO group. Under a letter
        # scheme this was "unintended rhyme across scheme letters"; under a
        # cover it is the same statement without the letters.
        #
        # AND SINCE 2026-08-13 IT ASKS WHETHER THE MANDATE SPEAKS ABOUT THE
        # PAIR AT ALL. "Shares no mandated group" is a statement the mandate
        # can only make about lines it REACHES: `Mandate.scope` declares which
        # those are, and `Mandate.requirement` answers `UNDECLARED` — 'cannot
        # tell' — for a pair touching a line outside it, which is a DIFFERENT
        # answer from `FREE`'s 'nothing required here' (doctrine 28). This loop
        # never asked, so on this repo's own 41-line fixture scoped to its
        # chorus, 49 of 73 collisions were reported against a mandate that says
        # it does not speak about them, and the rendered finding called those
        # lines `free` — the one word doctrine 28 exists to keep separate.
        # MEASURED: `inspect()` on that fixture was BYTE-IDENTICAL scope-on and
        # scope-off, same 73 collisions, same 97 per-line findings.
        #
        # THE SET DOES NOT CHANGE, the LABEL does (doctrine 24: relabel, never
        # delete). Suppressing the 49 would make a scoped run indistinguishable
        # from one where those pairs were checked and came back clean, which is
        # doctrine 20's collapse pointed the other way — and an unmandated
        # rhyme is quite often the best thing in a song, so deleting the report
        # costs the writer a real sonic event to spare them a mislabel. See
        # `inspect()` for what the fourth code says.
        #
        # GATED ON `scope` BEING DECLARED AT ALL, the same shape the repeat
        # licence above is gated on `m.returns`, and for two reasons that are
        # both load-bearing: `UNDECLARED` is reachable through scope and
        # nothing else (`quality/test_mandate_language.py` §11 pins that), so
        # the gate cannot change an answer; and every production mandate has an
        # empty scope, so the default path runs the identical code it ran
        # before rather than a new branch measured to agree with it.
        # ============================================================
        # THE COLLISION CUT IS THE SCALAR ALONE, AND IT MUST STAY THAT
        # WAY. VERDICT RECORDED 2026-08-16, MEASURED, NOT ARGUED.
        # ============================================================
        # `COLLISION_CUT_IS_SCALAR_ONLY` (below, in `inspect()`) says this
        # cut and `grade()`'s ask "different questions about the same
        # pair" and calls that "the defect ... surviving here". Read
        # quickly, that is an invitation to unify them — to make this line
        # `s["total"] >= THETA_COLLISION and admits(s, THETA_COLLISION)`,
        # matching what `grade()` accepts. DO NOT. The disclosure is
        # naming a difference that is CORRECT and deliberate; it is not a
        # TODO. The unification was built on a symlinked copy of the tree
        # and measured, and it costs two things, neither recoverable:
        #
        # (1) `NEAR_COLLISION` BECOMES UNREACHABLE. `admits()` requires a
        #     relation in `RHYME_RELATIONS`, so a pair that is not a rhyme
        #     could never enter this set, and `_collision_code` would only
        #     ever return `SCHEME_COLLISION`. MEASURED on a four-line
        #     fixture whose cross pairs are `wall`~`floor` at 0.996
        #     ASSONANCE: per-line findings went from
        #     `{2:[MODAL_RHYME], 3:[NEAR_COLLISION x2], 4:[MODAL_RHYME,
        #     NEAR_COLLISION x2]}` to `{2:[MODAL_RHYME],
        #     4:[MODAL_RHYME]}` — four findings deleted and the 0.996
        #     pair reported NOWHERE. Doctrine 24: a rule that would delete
        #     a category must relabel instead. An assonance running across
        #     a song is a real sonic event.
        #
        # (2) THE REFRAIN MERGE SILENTLY STOPS FIRING, on exactly the case
        #     it exists for. `group_merges` condition (a) requires every
        #     cross edge to be IN this set and then separately allows
        #     `admits(...) or relation == "REPEAT"` — so it is BUILT to
        #     accept REPEAT edges, and REPEAT is precisely what `admits()`
        #     rejects. MEASURED on a 4-line refrain (two lines returning
        #     verbatim, mandate `[[1,2],[3,4]]`): HEAD reports 4
        #     collisions — `(1,3) REPEAT`, `(1,4) RHYME`, `(2,3) RHYME`,
        #     `(2,4) REPEAT` — and fires `MANDATE_GROUPS_INDISTINGUISHABLE`;
        #     the patched tree reports 2 and the finding is GONE. A
        #     refrain-detection feature disabled by a change to a
        #     threshold two functions away, with no error anywhere.
        #
        # THE TEST CHURN IS NOT THE COST AND WAS THE ONLY THING THAT LOOKED
        # LIKE ONE. `quality/test_revise.py` goes 280 PASS / 0 FAIL ->
        # 265 / 15, all in one file, and `test_loop.py`, `test_coda.py` and
        # `test_mandate_language.py` do not move. 15 cheap checks is what a
        # deliberate change should cost; the two deletions above are what it
        # actually costs. The failing checks say so in their own names --
        # "some of them are outright REPEAT, the refrain itself" and "a
        # near-relation is no longer reported as an unintended RHYME".
        #
        # WHAT THE TWO CUTS SHARE IS THE CONSTANT, NOT THE PREDICATE:
        # `THETA_COLLISION` is imported from `lyric_harness` rather than
        # re-declared (that is the 2026-08-16 fix), so the two cannot drift
        # on the NUMBER while staying free to differ on the QUESTION.
        collisions = []
        # A PAIR THE MANDATE REQUIRES IS NOT A COLLISION, AND IT IS NOT
        # DELETED EITHER (2026-10-18, song "Last Run"). The group test below
        # reads the RAW groups, and a line declared as a return is in none of
        # them, so a verbatim chorus came back as 8 REPEAT_ACROSS_GROUPS and 6
        # SCHEME_COLLISION against itself -- on a mandate whose own
        # `requirement()` answered REQUIRE_RETURN or REQUIRE_RHYME for every
        # one. Those pairs are asked of `requirement()`, the answer the repeat
        # licence above already reads, and filed here instead of in
        # `collisions`. KEPT, because `group_merges` condition (a) needs every
        # cross edge: dropping them would silently end the DECLARED merge on
        # a return given letters of its own (the 2026-08-16 lesson above).
        #
        # A pair that must RHYME through a return stays a collision in ONE
        # case: it ends on the SAME WORD and a copy no longer carries its
        # original's end word. Identity is not rhyme (doctrine 3), and no
        # judged pair speaks for it, so it carries `carried` and the finding
        # says why. When both ends still carry their originals' words it IS
        # the originals' mandated pair, judged above; any other relation it
        # stands in is a sound the mandate asked for. No rhyme-family test is
        # made here: a pair stands in every relation its sound supports (the
        # N-relation default), and whether a COPY satisfies the declared
        # relation is a question `grade()` asks of raw pairs only.
        required_echoes = []
        n = len(lines)
        scoped = bool(getattr(m, "scope", ()))
        for i in range(n):
            for j in range(i + 1, n):
                if set(m.groups_of(i + 1)) & set(m.groups_of(j + 1)):
                    continue
                s = matrix[i][j]
                if s["total"] >= THETA_COLLISION and self._collides_however_sung(
                        lines, i, j, s, profile):
                    req = m.requirement(i + 1, j + 1) if m.returns else None
                    carried = None
                    if req is SC.REQUIRE_RHYME:
                        carried = (m._rep(i + 1), m._rep(j + 1))
                    if (req is SC.REQUIRE_RETURN or req is SC.LICENSE_REPEAT
                            or (carried is not None
                                and ("REPEAT" not in s["relations"]
                                     or (endwords[carried[0] - 1] == endwords[i]
                                         and endwords[carried[1] - 1]
                                         == endwords[j])))):
                        required_echoes.append({
                            "lines": (i + 1, j + 1),
                            "endwords": (endwords[i], endwords[j]),
                            "score": s["total"],
                            "relations": sorted(s["relations"]),
                            "requirement": req.name})
                        continue
                    # The CLASSIFICATION comes from `requirement()` — the
                    # mandate's own five-value answer, so this loop and the
                    # grader cannot drift about what UNDECLARED means. The
                    # DETAIL (which endpoint is outside) comes from
                    # `in_scope()`, because a writer told "the mandate does not
                    # speak about this pair" is owed which half of it.
                    und = scoped and m.requirement(i + 1,
                                                   j + 1) is SC.UNDECLARED
                    collisions.append({
                        "lines": (i + 1, j + 1),
                        "endwords": (endwords[i], endwords[j]),
                        "score": s["total"],
                        "relations": sorted(s["relations"]),
                        "spans": s.get("spans"),           # M-253, as above
                        # BACKLOG 1.2, the same gate as `verdicts` above: a
                        # collision is reported as two end words and a
                        # number, and a near-relation collision is exactly
                        # where an interior reach is likeliest to be what
                        # scored.
                        "attribution": self._attribution(
                            s, endwords[i], endwords[j]),
                        "undeclared": bool(und),
                        "carried": carried,
                        "undeclared_lines": (
                            [ln for ln in (i + 1, j + 1)
                             if not m.in_scope(ln)] if und else [])})
        return {"mandate": m, "endwords": endwords, "readability": records,
                "verdicts": verdicts, "violations": violations,
                "repeats": repeats, "excused": excused,
                "refusals": refusals, "collisions": collisions,
                "required_echoes": required_echoes,
                # M-149(b): THE COUNTS READ THE TRIPLE SET, NOT THE RECORD
                # LIST. A record exists for rendering and can cover several
                # groups (the scalar end-word case) or share a triple with a
                # sibling cause; the (pair, group) triples are what the loop
                # actually skipped, so they are the only honest denominator
                # complement — `mandated = judged + refused` holds by
                # construction instead of by coincidence.
                "pairs_mandated": len(pairs),
                "pairs_refused": len(refused),
                "refused_obligations": sorted(refused),
                "pairs_judged": len(pairs) - len(refused),
                # THE WHOLE-VOCABULARY DEFAULT'S OWN COUNT (M-116): pairs the
                # scalar door failed and a schema satisfied, with the names.
                # Not summed into any other count (doctrine 79) — a schema
                # pass is a pass, and this key is what makes it TELLABLE.
                "pairs_schema_satisfied": [
                    {"lines": v["lines"], "label": v["label"],
                     "satisfied_by": v["satisfied_by"]}
                    for v in verdicts if v.get("satisfied_by")]}

    # -- the collision set, partitioned -----------------------------------

    def _declared_return(self, m, a, b):
        """Does the MANDATE ITSELF say groups `a` and `b` are one section
        coming back? -> (bool, how it was learnt).

        IT READS `Mandate.returns`, WHICH IS THE SIBLING CONTRACT AND NOT ONE
        THIS MODULE INVENTED. A return class is a set of line numbers that are
        THE SAME LINE — `quality/schemes.py`'s generalisation of
        `RefrainScheme.refrains` off a single line class. Two groups are one
        section coming back exactly when return classes LINK them: some member
        of `a` is the same line as some member of `b`. On this song's chorus
        that is L13=L33 and L17=L37, and it is the fact no letter scheme can
        hold.

        WHY IT ASKS AT ALL, rather than deciding. Whether a wholesale
        collision between two groups is a REFRAIN is a fact about the song's
        FORM, and the graph cannot know it: a section returning and a rhyme
        sound reused by accident are the same picture in a score. So when the
        mandate states it the finding says DECLARED and stops being an
        accusation; when it does not, the merge is DERIVED from the graph and
        the finding NAMES BOTH READINGS and asks. A harness that guessed
        "refrain" because two groups rhyme would be reading intent out of a
        number, which is the one thing this project refuses to do.

        A `Mandate` with no `returns` — every mandate written before the
        coordinate existed — is read exactly as it was, and the older
        duck-typed shapes are still accepted so this does not become a second
        place where the two modules can disagree about a name.
        """
        ga, gb = set(m.groups[a]), set(m.groups[b])
        classes = getattr(m, "returns", None)
        if classes and not callable(classes):
            linked = []
            for cls in classes:
                if getattr(cls, "placed", False):
                    continue  # One repeated word does not make the section a refrain.
                s = set(cls)
                if s & ga and s & gb:
                    linked.append(sorted(s))
            if linked:
                return True, (f"the mandate's own return class(es) "
                              f"{linked} — lines the mandate says are THE "
                              f"SAME LINE, linking the two groups")
        elif callable(classes):                  # older shape: returns(a, b)
            try:
                if classes(a, b) or classes(b, a):
                    return True, "the mandate's own `returns(a, b)`"
            except Exception:                    # a mandate that cannot say
                pass                             # is a mandate that does not
        pairs = getattr(m, "group_returns", None)
        if pairs:
            try:
                want = {(a, b), (b, a)}
                if any(tuple(p) in want for p in pairs):
                    return True, "the mandate's own `group_returns`"
            except TypeError:
                pass
        return False, ""

    def group_merges(self, lines, mandate=None, profile=None, sections=None):
        """-> [merge], the group pairs the MANDATE splits and the GRAPH does
        not. A statement about the mandate, never about a line.

        A merge is reported for two DISJOINT mandated groups X and Y when

          (a) every cross pair (x, y) is already a COLLISION — it clears
              `THETA_COLLISION` and shares no group — and
          (b) every cross pair would SATISFY the mandate: `admits()` or
              REPEAT, which is exactly what `grade()` requires of a mandated
              pair.

        Together those say something a reader can check in one step: *merge
        these two groups into one and the mandate still holds.* (a) is what
        keeps the rule honest — the merge only ever re-describes findings the
        loop was already emitting, so turning it on cannot make the loop
        speak about a pair it was silent on.

        WHY THIS IS THE SHAPE. Doctrine 2: the graph is the object and a
        letter scheme is a lossy projection. A letter is a property of a
        LINE, so a scheme cannot say "these two groups are the same words
        coming back" — it is FORCED to spend two letters on one returning
        section, and the collision detector then reports, as unintended rhyme
        across groups, the identity the projection was forced to hide: one
        true sentence about the mandate, rendered as an accusation against
        an innocent line.

        AND IT DOES NOT DECIDE WHETHER THE RETURN WAS INTENDED. Two groups
        being indistinguishable in the graph is compatible with a refrain and
        with an accidentally reused rhyme sound, and nothing in a score
        separates them. So the finding names the alternative and stops. When
        the mandate can state the return itself (`_declared_return`), the
        finding says the licence was DECLARED — the shape `REFRAIN_REPEAT`
        already uses, and doctrine 18's requirement that a licence granted by
        pattern be earned rather than assumed.
        """
        m = self.mandate(lines, mandate)
        return self._group_merges(lines, m, profile, sections)

    def _group_merges(self, lines, m, profile, sections, *, rep=None):
        if self.rdecl.group_merge == "off":
            return []
        if self.rdecl.group_merge != "report":
            raise ValueError(
                f"ReviseDeclaration.group_merge must be 'report' or 'off', "
                f"got {self.rdecl.group_merge!r}")
        if rep is None:
            rep = self.grade(lines, m, profile=profile, sections=sections)
        _, endwords, _, matrix = self._matrix(lines, profile=profile)
        # A required echo is still an edge: a declared return's cross pairs
        # are what make its merge DECLARED (see `grade()`'s collision loop).
        edges = {tuple(c["lines"])
                 for c in rep["collisions"] + rep.get("required_echoes", [])}
        th = self.decl.theta_rhyme
        # TWO PASSES (2026-09-30). The first finds every group pair that
        # clears (a) and the cross pairs (b) leaves unresolved; the second
        # asks the schema judge ONCE, for exactly those pairs. Asked per
        # candidate with no pair list, the judge measured every line pair of
        # the draft -- 5,356 of them on a 104-line song, the largest cost
        # left in a grade once the pair ban stopped building fields.
        candidates = []
        for a in range(len(m.groups)):
            for b in range(a + 1, len(m.groups)):
                ga, gb = m.groups[a], m.groups[b]
                if set(ga) & set(gb):
                    continue
                cross = sorted({(min(i, j), max(i, j))
                                for i in ga for j in gb})
                if not cross:
                    continue
                # CONDITION (a) AND CONDITION (b), SEPARATED — 2026-08-26
                # (`MISSING.md` M-139). They used to be one `or` and one
                # `break`, which made the SCHEMA half of the default
                # unaskable here: (b) asked `decl.admit` alone, four
                # relations, while `grade()` accepts on those OR on any of
                # the ~~77~~ ~~78~~ ~~80~~ 79 schemas since M-116.
                #
                # (a) IS THE CHEAP ONE AND IT IS CHECKED FIRST. A pair that
                # is not a collision fails outright and no rescue applies --
                # the merge only ever re-describes findings the loop was
                # already emitting, which is the honesty argument this
                # method's docstring makes.
                #
                # THE ~~77~~ ~~78~~ ~~80~~ 79 ARE ASKED ONLY FOR (b)'s SURVIVORS, and MEASURED
                # that is almost never: over 400,000 random CMUdict pairs
                # (seed 20260810) 2,576 clear `THETA_COLLISION`, and of
                # those exactly **2 (0.08%)** type NO_RELATION -- which is
                # the ONLY way (b) can fail once (a) holds, since all four
                # named relations are in `decl.admit` and REPEAT is allowed
                # explicitly. So the stream is built for a branch that fires
                # on roughly one collision pair in twelve hundred, and
                # `inspect()` -- which calls this every round of the loop --
                # pays nothing on a draft that never reaches it.
                ok, unresolved = True, []
                for i, j in cross:
                    s = matrix[i - 1][j - 1]
                    if (i, j) not in edges:
                        ok = False          # (a) fails: not a collision
                        break
                    if not (admits(s, th,
                                   relations=frozenset(self.decl.admit),
                                   cuts=self.decl.theta_by_relation)
                            or "REPEAT" in s["relations"]):
                        unresolved.append((i, j))
                if not ok:
                    continue
                candidates.append((a, b, ga, gb, cross, unresolved))
        among = {p for *_x, unresolved in candidates for p in unresolved}
        out = []
        for a, b, ga, gb, cross, unresolved in candidates:
            if unresolved and not self._schema_satisfies(
                    lines, m, unresolved, sections=sections, among=among):
                continue
            declared, how = self._declared_return(m, a, b)
            out.append({
                "groups": (a, b),
                "labels": (m.labels[a], m.labels[b]),
                "members": (list(ga), list(gb)),
                "lines": sorted(set(ga) | set(gb)),
                "edges": [(i, j, matrix[i - 1][j - 1]["total"],
                           tuple(sorted(matrix[i - 1][j - 1]["relations"])),
                           endwords[i - 1], endwords[j - 1])
                          for i, j in cross],
                "declared": declared,
                "how": how or ("derived from the rhyme graph; the mandate "
                               "cannot state a return")})
        return out

    def _bound_token_schemas(self, R, m, v, lines, sections, first=False):
        """-> ({schema: witness}, [undecided schemas]) for a verdict whose
        group binds a word away from either line's end, asked AT the two
        bound words; ({}, []) for an end-to-end pair, which the instance
        route already answers at the words it binds.

        Every schema one token can bind (`relations.pair_bindable`) that the
        registry does not disown is judged by `relations.pair_satisfies_any`
        at the bound tokens -- the judge the declared-token route uses, so
        the default and a declared `schema:` relation read a slot alike. A
        witness is the readings that satisfied it ([] when the dictionary's
        first reading did). `first` stops at the first schema that holds.
        A schema the judge leaves at None (an anchor with no referent in the
        bound word, which the any-reading search could not supply) does not
        apply to these words: it does not hold, and it holds nothing open,
        as the instance route forms no instance there.
        """
        k = v["group"]
        i, j = v["lines"]
        si, sj = m.slot_of(k, i), m.slot_of(k, j)
        if _SL.is_default(si) and _SL.is_default(sj):
            return {}, []
        ti, tj = _SL.token_of(si), _SL.token_of(sj)
        if ti is None or tj is None:
            return {}, []
        box = getattr(self, "_bound_tok_box", None)
        key = (tuple(lines), tuple(sections) if sections else None,
               tuple(sorted({ln - 1 for g in m.groups for ln in g
                             if 1 <= ln <= len(lines)})))
        if box is None or box[0] != key:
            def _b(ph):
                st = R.build_stream(
                    lines, ph, sections=sections,
                    stanzas=R.stanzas_from_sections(sections),
                    stanza_source="declared_sections" if sections else "",
                    declaration={"language": "eng"})
                if key[2]:
                    R.mark_refrain_tail(st, lines=list(key[2]))
                return st
            build = R.cached_builder(_b)
            box = self._bound_tok_box = (key, build(self._relation_phonology()),
                                         build)
        _, st, build = box
        sat, und = {}, []
        # An answer at two bound tokens reads only their two lines, so it is
        # remembered under the pair's own lines (`relations.
        # _local_stream_digest`): a trial draft that moved another line asks
        # nothing again (M-317).
        ld = R._local_stream_digest(st, (i, j))
        for name in sorted(R.REGISTRY):
            sch = R.REGISTRY[name]
            if (sch.normative in ("forbidden", "deprecated")
                    or not R.pair_bindable(sch)):
                continue
            mk = ("bound-token", ld, name, i, j, ti, tj) if ld else None
            got = _BOUND_TOKEN_MEMO.get(mk) if mk else None
            if got is None:
                got = R.pair_satisfies_any(sch, st, (i - 1, ti), (j - 1, tj),
                                           build)
                if mk:
                    if len(_BOUND_TOKEN_MEMO) >= _BOUND_TOKEN_MEMO_CAP:
                        _BOUND_TOKEN_MEMO.pop(next(iter(_BOUND_TOKEN_MEMO)))
                    _BOUND_TOKEN_MEMO[mk] = got
            ans, wit = got
            if isinstance(ans, R.Refusal):
                continue
            if ans is True:
                sat[name] = list(wit or ())
                if first:
                    break
        return sat, und

    def _schema_satisfies(self, lines, m, pairs, sections=None, among=None):
        """Do ALL these mandated line pairs stand in some registered schema?

        THE 77-SCHEMA HALF OF THE DEFAULT (owner ruling 2026-08-25, M-116),
        reached from `group_merges` since 2026-08-26 (`MISSING.md` M-139).
        `relations.whole_vocabulary_pairs` is the ONE judge both graders
        already consult, so this cannot become a third opinion about which
        pair the default satisfies (doctrine 1) -- it is the same call
        `grade()` and `lyric_harness.check_scheme` make, with the same
        `bearing` derived from the mandate's own groups.

        MEMOISED PER (draft, mandate). The stream costs 2.94s over 14 lines
        and 14.73s over 56, and a draft can offer several candidate merges;
        building one stream per candidate would multiply a rare cost by the
        square of the group count. Keyed on the draft's content and the
        mandate's groups because those are what the answer depends on.

        AND ONLY UNDER THE DEFAULT DOOR, the same gate `grade()` uses: a
        caller who NARROWED `Declaration.admit` has declared what satisfies
        them, and the rescue does not override a declaration.
        `lyric_harness.admit_is_default` is the one definition.

        ONLY THE PAIRS ASKED ABOUT ARE MEASURED (2026-09-30). `among` is
        every pair the caller will ask about in this pass (`group_merges`
        collects them first), so one call answers them all; without it the
        judge is asked for `pairs` alone. An unrequested pair is absent from
        the answer, never measured false, and a requested pair's answer is
        the one the full registry gives in full context
        (`test_production_relations.py`
        `test_requested_pairs_match_full_registry_in_full_context`).
        """
        from lyric_harness import admit_is_default as _AID
        if not _AID(self.decl):
            return False
        asked = frozenset(tuple(sorted(p)) for p in (among or pairs))
        asked |= frozenset(tuple(sorted(p)) for p in pairs)
        key = (tuple(lines),
               tuple(tuple(g) for g in getattr(m, "groups", ())),
               tuple(sections) if sections else None,
               asked)
        hit = getattr(self, "_wvp_cache", None)
        if hit is None:
            hit = self._wvp_cache = {}
        if key not in hit:
            from quality import relations as _RF
            if len(hit) > 8:
                hit.clear()
            # Cross pairs of two end-rhyme groups: their bound words are the
            # line ends, as `grade()` binds a default group's.
            hit[key] = _RF.whole_vocabulary_pairs(
                lines, self._relation_phonology(), sections=sections,
                bearing={ln - 1 for g in getattr(m, "groups", ())
                         for ln in g if 1 <= ln <= len(lines)},
                requested_pairs=asked, bound={p: (-1, -1) for p in asked})
        wvp = hit[key]
        return all(tuple(sorted(p)) in wvp for p in pairs)

    @staticmethod
    def _collision_code(relation, undeclared=False):
        """One code per RELATION, because they are three different reports.

        `SCHEME_COLLISION`      the pair is a rhyme the mandate did not ask
                                for. The only one of the three the old single
                                code was ever right about.
        `NEAR_COLLISION`        the scalar clears `THETA_COLLISION` and the
                                relation is NOT a rhyme, so this module's own
                                `grade()` would call it a VIOLATION if the
                                pair were mandated. Calling it an unintended
                                RHYME is the brief and the verdict asking
                                different questions
                                (`RESULTS_REVISION_LOOP.md` §1) surviving in
                                a second place.

                                STATED AS THE FALL-THROUGH IT IS, REPINNED
                                2026-08-16 from ~~"the relation is ASSONANCE
                                or CONSONANCE"~~. This is the `return` under
                                every other branch, so it takes the COMPLEMENT
                                of `RHYME_RELATIONS | {REPEAT}` -- today
                                ASSONANCE, CONSONANCE **and `NO_RELATION`**,
                                plus any relation a later lot adds. Naming two
                                members of an open set is the exact shape that
                                cost this file `grade()`'s NO_RELATION bug
                                (fixed 2026-08-15, see the comment there): an
                                ENUMERATION written where a RULE was meant,
                                and the band's strongest rejection falling
                                through every name in it. The enumeration in
                                the gloss outlived the enumeration in the
                                code by a day.

                                `NO_ANCHOR` routes here too and is
                                UNREACHABLE IN PRACTICE, by measurement and
                                not by construction: an unanchored pair scores
                                `total` **0.0**, so it cannot clear a cut of
                                0.9. That is a fact about the SCORER, not
                                about this function -- if a later lot ever
                                gives an unreadable pair a non-zero scalar,
                                "nothing to compare" starts being reported as
                                a near-collision with no branch changed here.
        `REPEAT_ACROSS_GROUPS`  the same word twice. Doctrine 3's first
                                sentence: identity is not rhyme.

        AND ONE THAT IS NOT A RELATION AT ALL, which is why it is a parameter
        and not a fourth branch of the same `if`:

        `COLLISION_UNDECLARED`  `Mandate.requirement` answers `UNDECLARED` for
                                this pair — the mandate's `scope` does not
                                reach one of its lines. It OUTRANKS the
                                relation, because the other three each say
                                what an ANSWERED question answered, and this
                                one says the question was never asked
                                (doctrine 20). The relation is not lost: the
                                finding names the code this pair WOULD have
                                carried, which is this same function called
                                without the flag.

        `undeclared` defaults False, so every existing caller — including
        `quality/test_revise.py` test 23, which calls this with one positional
        argument — reads exactly as it did.
        """
        if undeclared:
            return "COLLISION_UNDECLARED"
        # `relation` is the SET of relations the colliding pair stands in
        # (a bare name is read as a one-member set). The finding code names
        # the strongest echo among them; the finding itself lists them all.
        rels = ({relation} if isinstance(relation, str)
                else set(relation or ()))
        if "REPEAT" in rels:
            return "REPEAT_ACROSS_GROUPS"
        if rels & RHYME_RELATIONS:
            return "SCHEME_COLLISION"
        return "NEAR_COLLISION"

    # -- meter --------------------------------------------------------------

    def _meter_findings(self, lines, blueprint, subdivision, assume=None):
        """-> ({line_no: [Finding]}, [Finding]). The syllable-fits-the-bar
        layer (`quality/fit.py`), folded into the SAME shape `inspect()`
        already uses for rhyme, so `verify()`'s existing "did not break
        something else" diff (doctrine 47) covers meter for free — this
        method adds no new veto rule of its own.

        `blueprint` is REQUIRED to opt in at all: with none, this method is
        simply not called and the loop behaves exactly as it always has.
        `subdivision` is a `quality.fit.Subdivision` — a real declared
        choice, not a default — and it MAY be `None`: `fit.py` itself then
        refuses the subdivision-dependent findings per line, and this method
        folds that refusal into one whole-draft note rather than one per
        line (the same move `COLLISION_CUT_IS_SCALAR_ONLY` makes for a fact
        that is a property of the CUT, not of any one line).

        SEVERITY IS NOT RE-DECIDED HERE. `FitFinding.satisfiable` already
        distinguishes "the declaration cannot be met" from "a count worth
        knowing" (fit.py's own doctrine 96 argument), so a finding is a hard
        `flag` exactly when fit.py itself marked it unsatisfiable, and a soft
        `note` otherwise. This method does not maintain a second opinion.

        Correlates blueprint lines to `lines` BY POSITION, and REFUSES
        (raises) on a length mismatch rather than silently misaligning — the
        same shape `verify()` already enforces on `before`/`after`. The
        blueprint's OWN stored text is NOT required to match: `Placement`
        carries WHERE a line sits (bar, beat, duration, section), which does
        not move when a revision changes the WORDS, so a revised draft is
        graded against the same placements with its own current text —
        exactly the object `verify()` needs to check `after` against.
        """
        secs, places = FT.from_blueprint(blueprint)
        if len(places) != len(lines):
            raise ValueError(
                f"blueprint declares {len(places)} line(s), {len(lines)} "
                f"were handed to the loop -- meter checking correlates by "
                f"POSITION and a mismatched count would silently misalign "
                f"every line after the first difference. They must be the "
                f"same draft.")
        per, refusals, timing = {}, {}, {}
        from quality.phonology.eng import English
        fallback = getattr(self.lex.g2p_fallback, "min_confidence", None)
        phon = English(fallback=fallback, lexicon=self.lex)
        fits = [FT.fit_line(text, p, phon=phon, subdivision=subdivision, assume=assume,
                            line_index=i, strip_parens=self.lex.strip_parens)
                for i, (p, text) in enumerate(zip(places, lines))]
        # OVERLAPPING_SPANS IS A RELATION BETWEEN LINES, so `fit_line` cannot
        # see it from inside one line, and this loop reported nothing about it
        # for as long as it has existed -- while the `fit` verb, which calls
        # `fit_song`, has always printed it on the same blueprint. Measured
        # 2026-08-13 on one file: `fit` prints `over 1` and two findings;
        # `song` printed five meter findings and never mentioned the overlap.
        # `fit.overlap_findings` takes exactly this flat list, which is the
        # object BOTH callers already hold, so the two surfaces now share ONE
        # check rather than one surface having a check and the other not.
        # NO SEVERITY DECISION IS MADE HERE, per this method's own docstring:
        # fit.py marks an overlap satisfiable (two vocal parts is legal), so
        # the rule below files it as a `note`, which is correct.
        for i, fs in FT.overlap_findings(fits).items():
            fits[i].findings.extend(fs)
        for i, lf in enumerate(fits):
            ln = i + 1
            for f in lf.findings:
                ev = f.evidence
                if f.conditional_on:
                    ev += f" CONDITIONAL ON: {f.conditional_on}"
                if lf.units.reading:
                    # THE ANY-READING RULE: which whole reading this line
                    # was judged on (`fit.fit_line`).
                    ev += f" READ AS: {lf.units.describe_reading()}"
                if f.code in FT.TIMING_ONLY:
                    # ~~filed on the line~~ (bug hunt F8): no wording of the
                    # line clears it, so it is the song's, below.
                    timing.setdefault(f.code, []).append((ln, f, ev))
                    continue
                per.setdefault(ln, []).append(Finding(
                    f.code, f.severity,
                    f.message, ev, [ln]))
            for r in lf.refusals:
                refusals.setdefault(r.code, []).append((ln, r))
        whole = []
        for code, hits in refusals.items():
            lns = [ln for ln, _ in hits]
            _, sample = hits[0]
            whole.append(Finding(
                code, "note",
                f"meter: {sample.question} — not answered on "
                f"{len(hits)} of {len(lines)} line(s)",
                f"{sample.missing}. {sample.detail} Said once, about the "
                f"SETTING, not once per line it happens to fall on "
                f"(the same move COLLISION_CUT_IS_SCALAR_ONLY makes).",
                sorted(lns)))
        # A BAR NO LINE COVERS IS THE SAME SHAPE OF GAP `overlap_findings`
        # WAS, ONE RELATION FURTHER OUT, AND IT SURVIVED THE SAME WAY.
        # Coverage is a relation between a SECTION and the lines declared in
        # it, so `fit_line` cannot see it from inside one line — and
        # `SectionFit.uncovered_bars` was left as a method on the object this
        # method never builds, so the `fit` verb printed an `empty bars`
        # column while `inspect`/`brief`/`verify`/`revise`/`song` said nothing
        # about it at all. MEASURED on one blueprint before the wiring: `fit`
        # printed `4 3..6` and `2 11..12` on two sections and `inspect()`
        # returned eleven distinct codes, none of them about a bar nobody
        # sings. `fit.uncovered_bar_findings` takes the SAME flat list
        # `overlap_findings` does, plus the declared section list, which is
        # the only way a section with NO LINES — the archetypal empty
        # instrumental — can be seen at all.
        #
        # WHOLE-DRAFT, WITH NO LOCATIONS, AND THAT IS THE CHARGE DECISION.
        # A per-line finding here would name lines that are individually
        # correct: their bar/beat/duration are exactly what the writer
        # declared, and no rewrite of their WORDS moves the answer — the loop
        # is a word swap on a named line and has no move for this. That is
        # the shape whose price this method's sibling block already measured
        # (see `inspect`: a flag with no move "returns NO_PROGRESS after 1
        # round with L4 permanently unresolved ... the cost is a destroyed
        # SUCCESS"), and it is why the finding names a SECTION and no line.
        #
        # SEVERITY IS STILL NOT RE-DECIDED HERE — the same `satisfiable`
        # rule the per-line loop above uses. `fit.py` marks UNCOVERED_BARS
        # satisfiable (an empty bar is a rest, a break, or a melisma this
        # layer cannot see), so it lands as a `note`, and the argument for
        # that lives in `fit.py` beside `crowded` and `fighting`, which are
        # counts and not verdicts for the same reason.
        for f in FT.uncovered_bar_findings(fits, secs):
            whole.append(Finding(
                f.code, f.severity,
                f.message, f.evidence, []))
        # THE TIMING-ONLY FLAGS ARE THE SONG'S (bug hunt F8; the owner's
        # ruling 2026-11-21: not meter, still blocking). One per code, naming
        # its lines and saying what must change, so no question asks a
        # writer to reword a line for them.
        for code, hits in sorted(timing.items()):
            lns = sorted(ln for ln, _f, _ev in hits)
            _, first, _ = hits[0]
            whole.append(Finding(
                code, first.severity,
                f"meter: {first.message}, on line"
                f"{'s' if len(lns) > 1 else ''} {', '.join(map(str, lns))}. "
                f"{TIMING_ONLY_ADVICE}",
                " ".join(f"L{ln}: {ev}" for ln, _f, ev in hits),
                lns))
        return per, whole

    # -- the calibrated bands ----------------------------------------------

    def _band_findings(self, lines, runs_out=None, coverage_out=None):
        """-> {} — NO BAND IS ENFORCED, and this method only discloses.

        BOTH CALIBRATED BANDS ARE GONE. The owner deleted the syllable band
        (DENSITY [5, 12]) on 2026-09-28 and the prominence band
        (PROMINENCE [2, 7], `PROMINENCE_OUT_OF_BAND` and its `BAND_UNJUDGED`
        note) on 2026-10-01, outright and with no replacement: each was the
        5th-95th percentile of 139,694 lines of mostly 17th-19th-century
        hymns, ballads and verse, enforced as pass/fail on every song
        whatever its tune, tempo or style. Whether a line's stresses fit the
        MUSIC is still judged where the music is declared -- the meter checks
        against a blueprint's bars (`fit.py`: `PROMINENCE_EXCEEDS_HEADS`,
        `SLOTS_EXCEEDED`). `meter_bands.ADOPTED` keeps the measured figures
        as a measurement; nothing grades against them.

        `runs_out` (M-115) is still filled with {line_no: (longest prominent
        run, longest weak run)} for every line -- a disclosure the CLI
        prints beside the song, never a Finding and never charged.
        `coverage_out` is accepted and left untouched: there is no band
        obligation left to answer or refuse.
        """
        if runs_out is None:
            return {}
        from quality import meter_bands as MB
        import lyric_harness as _LH
        # The meter reader cuts lines the way the grading lexicon does.
        _scheme = _LH._scheme_of(self.lex)
        phon = MB.reader(MB.ADOPTED_READER)
        supplement = getattr(self.lex, "supplement_path", None)
        if getattr(self.lex, "pronunciations", ()) or supplement:
            from quality.phonology.eng import English
            import copy
            if supplement:
                from quality.lexicon_supplement import supplemented_lexicon
                base = supplemented_lexicon(strip_parens=self.lex.strip_parens,
                                            fallback=phon.fallback,
                                            supplement_path=supplement,
                                            reader_scheme=_scheme)
            else:
                base = FT._english_lexicon(strip_parens=self.lex.strip_parens,
                                           fallback=phon.fallback,
                                           reader_scheme=_scheme)
            reader_lex = copy.copy(base)
            reader_lex.pronunciations = self.lex.pronunciations
            phon = English(fallback=phon.fallback, lexicon=reader_lex)
        for i, text in enumerate(lines):
            lu = FT.read_line(text, phon=phon,
                              strip_parens=self.lex.strip_parens,
                              reader_scheme=_scheme)
            runs_out[i + 1] = lu.prominence_runs
        return {}

    # -- section function ---------------------------------------------------

    @staticmethod
    def _blueprint_hook_slot(blueprint):
        """-> the blueprint's declared `hook_slot` as an int, else None.
        `blueprint` is a dict or a path (the two shapes
        `grid.song_from_blueprint` takes); anything unreadable is None —
        the slot is an OPT-IN coordinate and its absence changes nothing
        (M-212)."""
        import json
        bp = blueprint
        if not isinstance(bp, dict):
            try:
                with open(bp, encoding="utf-8") as fh:
                    bp = json.load(fh)
            except (OSError, ValueError, TypeError):
                return None
        hs = bp.get("hook_slot") if isinstance(bp, dict) else None
        return hs if isinstance(hs, int) and not isinstance(hs, bool) else None

    @staticmethod
    def _blueprint_title_draw(blueprint):
        """-> the blueprint's `title_draw` (a title `plan.fill_plan` drew
        because none was given), else None. `blueprint` is a dict or a path,
        as for `_blueprint_hook_slot`."""
        import json
        bp = blueprint
        if not isinstance(bp, dict):
            try:
                with open(bp, encoding="utf-8") as fh:
                    bp = json.load(fh)
            except (OSError, ValueError, TypeError):
                return None
        td = bp.get("title_draw") if isinstance(bp, dict) else None
        if (isinstance(td, dict) and td.get("drawn") and
                isinstance(td.get("stream"), str) and
                isinstance(td.get("line"), int) and
                not isinstance(td.get("line"), bool)):
            return td
        return None

    @staticmethod
    def _blueprint_hook_declined(blueprint):
        """-> the PLAN'S OWN REASON for declaring no hook, else "".

        `plan.make_plan` writes `hook_slot_refused` whenever it declines to
        name a hook slot (the form asks for no return, or nothing in the
        drawn pattern comes back) and `plan.fill_plan` carries that sentence
        into the blueprint (issue #676, 2026-11-12). A hand-written
        blueprint has no such field and answers "", so nothing about it
        changes. `blueprint` is a dict or a path, as for
        `_blueprint_hook_slot`."""
        import json
        bp = blueprint
        if not isinstance(bp, dict):
            try:
                with open(bp, encoding="utf-8") as fh:
                    bp = json.load(fh)
            except (OSError, ValueError, TypeError):
                return ""
        why = bp.get("hook_slot_refused") if isinstance(bp, dict) else ""
        return why.strip() if isinstance(why, str) else ""

    @staticmethod
    def _blueprint_planned(blueprint):
        """-> True when the blueprint was written by `plan.fill_plan`.

        `fill_plan` always writes `hook_slot_refused` (as "" when the plan
        names a hook slot) and is its only writer; `recover` never writes it.
        So the key's presence, even as "", says the song follows a plan.
        `blueprint` is a dict or a path, as for `_blueprint_hook_slot`."""
        import json
        bp = blueprint
        if not isinstance(bp, dict):
            try:
                with open(bp, encoding="utf-8") as fh:
                    bp = json.load(fh)
            except (OSError, ValueError, TypeError):
                return False
        return isinstance(bp, dict) and "hook_slot_refused" in bp

    @staticmethod
    def _whole_line_classes(m, n):
        """-> [[line]]: each whole-line verbatim return class, as its sorted
        members inside a draft of `n` lines, where two or more are.

        ~~A class naming any line past the draft was skipped whole~~
        (2026-11-18, review N1): that dropped the flag on its lines inside
        the draft too. A member past the draft is RETURN_OUT_OF_RANGE's (a
        note); the members inside it are still read. Only a hand-built
        mandate carries such a class."""
        out = []
        for r in m.returns:
            if (not hasattr(r, "pairs") or getattr(r, "placed", False)
                    or r.verbatim is not True):
                continue
            members = sorted(x for x in r if x <= n)
            if len(members) >= 2:
                out.append(members)
        return out

    @staticmethod
    def _off_reference(m, lines):
        """-> [(reference line, member line, members on the reference
        reading, class size)] for each member of a whole-line verbatim
        return class whose reading differs from the class's reference.

        The reference is the reading most members hold; a tie goes to the
        first line. Read under the declared normalisation, the same one
        `Mandate.returns_check` compares."""
        out = []
        for members in Reviser._whole_line_classes(m, len(lines)):
            read = {x: GR.normalise_line(lines[x - 1]) for x in members}
            count = collections.Counter(read.values())
            ref_text = max(count, key=lambda t: (
                count[t], -min(x for x in members if read[x] == t)))
            ref = min(x for x in members if read[x] == ref_text)
            for x in members:
                if read[x] != ref_text:
                    out.append((ref, x, count[ref_text], len(members)))
        return out

    @staticmethod
    def _held_rhyme_lines(m, lines):
        """-> [(class members, held lines, group labels)]: one row for each
        whole-line verbatim return class whose members end on different
        words and sit in a mandate group. The held lines are every line of
        every group that holds a line of the class. Empty when every class
        agrees.

        ~~-> (lines, group labels), one union over every such class~~
        (2026-11-18, review S3): the union could not say which class held a
        pair, so every RETURN_NOT_VERBATIM carried the whole draft's count."""
        out = []
        for members in Reviser._whole_line_classes(m, len(lines)):
            ends = {tuple(GR.normalise_line(lines[x - 1]).split()[-1:])
                    for x in members}
            if len(ends) < 2:
                continue
            held, labels = set(), []
            for k, g in enumerate(m.groups):
                if set(g) & set(members):
                    held |= set(g)
                    labels.append(m.labels[k] if k < len(m.labels) else str(k))
            if held:
                out.append((frozenset(members), held, labels))
        return out

    @staticmethod
    def _undealt_copies(m, lines, blueprint):
        """-> ({copy line: source line}, {reprising copy lines}) for the
        copies a plan did not deal: no return class joins them.

        Two shapes, read off the section table and the convention's reprise
        pairs. A later instance that repeats the first instance's every
        line, line for line, of a returning function whose `returns_as` gets
        the same-words note ("new words" or "varied",
        `grid.RETURNS_AS_READERS`); and a line of
        a reprising function's section (the later side of a
        `POPULAR_SONG.reprises` pair) that reads as a line of the section it
        reprises: the first instance of that section, placed before it. Read
        under the declared normalisation.

        A REPRISING COPY IS ONE THE FUNCTION LAYER COUNTS UNDER A PLAN
        (2026-11-18, review S4, then the owner's call B of 16 Nov): the pairs
        `grid._came_back(anywhere=True)` reads, the same lines a planned
        CROSS_FUNCTION_REPRISE counts and names. A line is undealt when no
        class joins it to any line of that section it reads as; its source
        is the line `compare_returns` pairs it with, else the first it reads
        as. ~~Only the pairs that note counted in place~~: a copy out of its
        place between two sections of one length then kept its rhyme notes
        and had no note of its own. It now has the one note, or its rhyme
        flag, and the rhyme notes that only restate it are held."""
        song, _ = GR.song_from_blueprint(blueprint)
        n = len(lines)
        for l, text in zip(song.lines, lines):
            l.text = text
        joined = [frozenset(r) for r in m.returns
                  if not getattr(r, "placed", False)]

        def numbers(sec):
            return [k + 1 for k, l in enumerate(song.lines)
                    if sec.start_bar <= l.bar <= sec.end_bar and k < n]

        def read(x):
            return GR.normalise_line(lines[x - 1])

        def free(a, b):
            return not any(a in c and b in c for c in joined)
        copy_of, reprising = {}, set()
        for fn, spec in GR.SECTION_FUNCTIONS.items():
            inst = song.instances_of(fn)
            # READ FROM `grid.RETURNS_AS_READERS` (merged with the stage 4
            # fix round, 2026-11-18): ~~`spec.returns_as != "new words"`~~.
            # A row whose value gets RETURNS_WITH_SAME_WORDS ("new words" and
            # "varied") is the row `return_findings` gives one note per
            # copied instance under a plan, so its copy is held here too.
            if ("RETURNS_WITH_SAME_WORDS"
                    not in GR.RETURNS_AS_READERS[spec.returns_as]
                    or len(inst) < 2):
                continue
            first = numbers(inst[0])
            for sec in inst[1:]:
                again = numbers(sec)
                if (len(again) == len(first) and first
                        and all(read(a) and read(a) == read(b) and free(a, b)
                                for a, b in zip(first, again))):
                    copy_of.update(zip(again, first))
        for later, earlier in GR.POPULAR_SONG.reprises:
            e_inst = song.instances_of(earlier)
            if not e_inst:
                continue
            for sec in song.instances_of(later):
                if sec.start_bar <= e_inst[0].start_bar:
                    continue
                back = GR._came_back(song, e_inst[0], sec, anywhere=True)
                dealt = {b for a, b in back if not free(a, b)}
                for a, b in back:
                    if b <= n and b not in dealt and b not in copy_of:
                        copy_of[b] = a
                        reprising.add(b)
        return copy_of, reprising

    def _function_findings(self, lines, blueprint, coverage_out=None,
                           mandate=None, flagged_copies=()):
        """-> [Finding], all whole-draft. `quality/grid.py`'s FUNCTION layer
        (verse/chorus/bridge/hook/return) read off the SAME blueprint
        `_meter_findings` already requires.

        A blueprint section has always been able to carry `"function"`, and
        a blueprint has always been able to carry a top-level `"hooks"`
        list, and until now NOTHING past `quality/fit.py` read either field.
        `fit.py` has no reason to: it places lines in bars and time, and
        does not know or need to know what a section is FOR. This is that
        gap closed, on the same opt-in coordinate — pass no `blueprint` and
        this method is not called, exactly like `_meter_findings`.

        Rebuilds the blueprint's `Song` with THIS DRAFT'S current words,
        not the blueprint's own stored text: `compare_returns` and
        `hook_occurrences` both read `Line.text`, and grading the
        blueprint's ORIGINAL wording would silently stop reacting to every
        revision after the first. Lines correlate to the blueprint by
        POSITION, the same correlation `_meter_findings` enforces with its
        own length check — call this only after that one has already
        passed (`inspect()` always does, in that order).

        SEVERITY: everything here is a `note` except `HOOK_ABSENT`, which
        is a `flag`. The rest — RETURN_LOCKED, BRIDGE_IS_A_VERSE,
        RETURN_LENGTH_DRIFT and the like — are measurements against
        `POPULAR_SONG`, a CONVENTION (`grid.FormConvention`, explicitly
        labelled one, the same move `Meter.conventional_grouping` makes),
        not a mandate the writer declared. Doctrine 6 forbids a weighted
        score; doctrine 96 separately forbids failing `verify()` on a
        convention the writer is free to depart from.
        `HOOK_ABSENT` is different in kind: the writer supplied the exact
        hook TEXT, and it is a factual question — found in the draft's own
        words or not — with no convention in it at all, the same shape as
        `RETURN_NOT_VERBATIM` being a flag while `RETURN_LENGTH_DRIFT`'s
        sibling `RETURN_OUT_OF_RANGE` is a note.

        UNDER A PLAN (stage 5, owner's ruling 16 Nov 2026). When the
        blueprint was written by `plan.fill_plan` (`_blueprint_planned`) and
        `mandate` is given, the mandate's return classes are handed to
        `grid.song_function_report` as `classes`. The return answers about
        shapes the plan dealt are then not given: the plan's returns are
        judged once, by `Mandate.returns_check` (RETURN_NOT_VERBATIM, a flag,
        in `inspect`), and a broken new-words group is SCHEME_VIOLATION. The
        reprise-order question is `not_requested` under a plan, because the
        plan placed the reprise and no choice of words can move it. Without
        a plan, or without `mandate`, every answer is as it always was.
        """
        song, hooks = GR.song_from_blueprint(blueprint)
        for l, text in zip(song.lines, lines):
            l.text = text
        # A DECLARED HOOK SLOT IS READ FROM THIS DRAFT, NOT FROM THE
        # BLUEPRINT'S SNAPSHOT (`MISSING.md` M-212, 2026-09-03). A plan's
        # hook is a LINE NUMBER (`plan["hook_slot"]`); `fill_plan` copies
        # that line's words into `hooks` so `hook_occurrences` has a phrase
        # to look for. But the words are the draft's, and the draft moves:
        # the first `finish` on seed 7009 flagged the hook line itself
        # (PROMINENCE_OUT_OF_BAND, 8 of a 7 band) and every one-line
        # rewrite of it — carried to its verbatim return by M-201 — was
        # rejected for introducing HOOK_ABSENT, because the snapshot of the
        # OLD hook line occurred 0 times in the NEW draft. The loop was
        # asking a question whose every answer it refused. So when the
        # blueprint carries the slot, the hook phrase is whatever THIS
        # draft holds at that slot — the same "rebuild with the current
        # words" this method already does for `Line.text` two lines up. A
        # blueprint declaring `hooks` and no slot (every hand-written one,
        # and every fixture) is unchanged: its hook is a phrase the writer
        # named, and a phrase names itself.
        _hs = self._blueprint_hook_slot(blueprint)
        if _hs is not None and 1 <= _hs <= len(lines):
            hooks = [lines[_hs - 1]]
        # A DRAWN TITLE IS READ FROM THIS DRAFT TOO (2026-12-14), for the
        # hook's reason above: `fill_plan` drew it from the words its line
        # held then, and a revision of that line would leave it naming words
        # the draft no longer sings. The same stream draws it again from the
        # line as it stands. A given title has no `title_draw` and is kept.
        _td = self._blueprint_title_draw(blueprint)
        if _td is not None and 1 <= _td["line"] <= len(lines):
            from quality import plan as _PLN
            _now = _PLN.draw_title(_td, lines[_td["line"] - 1])
            song.title = _now["title"] if _now else ""
        classes, hook_in_class = None, False
        if mandate is not None and self._blueprint_planned(blueprint):
            dealt = tuple(frozenset(r) for r in mandate.returns
                          if not getattr(r, "placed", False))
            # `flagged_copies`: an undealt reprising copy whose line already
            # carries a SCHEME_VIOLATION flag joins its source here, so the
            # flag is its one name and no CROSS_FUNCTION_REPRISE note
            # restates it (`inspect`, AN UNDEALT COPY).
            classes = dealt + tuple(flagged_copies)
            # THE HOOK'S ANSWERS ARE WITHHELD ONLY WHERE THE MANDATE IN HAND
            # RETURNS THE HOOK LINE (2026-11-18, review S5). ~~The plan's key
            # alone withheld them~~: a blueprint that carried the key beside
            # a mandate with no such class lost HOOK_DOES_NOT_RECUR (a flag)
            # with no RETURN_NOT_VERBATIM to take its place. A plan's own
            # mandate always holds the class (`test_return_plan` §1), so a
            # planned song grades as it did.
            hook_in_class = _hs is not None and any(_hs in c for c in dealt)
        # A POINTER IS READ IN THE SONG'S LANGUAGE (2026-11-23): the
        # language this reviser reads in, through its own lexicon
        # (`_relation_phonology`). ~~None~~ asked every language's pointer.
        rep = GR.song_function_report(song, hooks=hooks,
                                      rhyme_key=GR.rime_cmudict(self.lex),
                                      classes=classes,
                                      hook_in_class=hook_in_class,
                                      language=self._relation_phonology().language,
                                      selected_roles=getattr(self.lex, "catalog_placement_roles", ()))
        # The plan's own reason for declaring no hook, or "" (see the note
        # at `unasked` below). Read once: the coverage rows and the refusal
        # note both speak from it.
        plan_declined = "" if hooks else self._blueprint_hook_declined(blueprint)
        if coverage_out is not None:
            # REQUESTED IS DECIDED PER REFUSAL, NOT PER LAYER (report Q20's
            # repair, narrowed 2026-09-23). `song_function_report` asks the
            # CONVENTION's questions as well as the writer's: `chorus` is
            # always asked, `bridge_contrast` always runs, and every
            # returning function is asked whether it returns. A refusal whose
            # whole content is "the premise this question needs is absent
            # from the declaration" -- no section declares the function
            # (FUNCTION_UNDECLARED), it occurs once and has no second time
            # (SINGLE_INSTANCE), there is nothing to contrast it with
            # (NO_COMPARATOR), a reprise side is missing
            # (REPRISE_SIDE_UNDECLARED), no title was declared
            # (TITLE_UNDECLARED) -- is a question NOBODY ASKED, and grid.py's
            # own gating says so ("an unasked question is in none of the
            # three counts"; "a single intro is not a question"). Counting
            # those as unjudged obligations made every planned song with a
            # once-drawn intro, or without a bridge, permanently
            # uncertified, so `song`/`finish`/`revise` could never exit 0 on
            # a blueprint at all. They stay on the report as refusal notes
            # and are disclosed here as `not_requested`, so nothing is
            # hidden; they just do not block certification.
            #
            # HOOK_UNDECLARED is the one conditional case: with a DECLARED
            # title the writer asked "is the title in the hook?", and the
            # missing hook is what refuses it -- a requested question the
            # harness could not answer, which is exactly what Q20 required
            # coverage to carry. With no title declared either, no hook
            # question was asked of the draft at all.
            #
            # AND WITH A TITLE, WHEN THE PLAN ITSELF DECLARED NO HOOK (issue
            # #676, 2026-11-12). The paragraph above was written for a
            # blueprint a WRITER declared: a title and no hook there is an
            # omission the writer can repair by naming the hook. A PLANNED
            # song is different in kind. Under a form that asks for no
            # return the planner declines to name a hook slot and says why
            # (`hook_slot_refused`; D7, 2026-10-27: "no hook check unless
            # the request asks for one"), and the verbs give a planned song
            # no way to declare one afterwards -- so a title on such a plan
            # turned the planner's own decision into a refused obligation
            # that no choice of words could answer, and every titled song
            # under the default form stopped at exit 2 for good (ten of the
            # twenty audited trials reached it; seven could only leave by
            # re-planning). A gate may only demand what some draft could
            # supply (M-84, M-86). The title is still carried as the song's
            # name; the question is disclosed as `not_requested`, with the
            # plan's reason on the refusal note, never as answered.
            unasked = set(NO_SUBJECT_REFUSALS)
            if not song.title or plan_declined:
                unasked.add("HOOK_UNDECLARED")
            if classes is not None:
                unasked.add("REPRISE_IS_NOT_LATER")   # the plan placed it
            requested = any(section.declared for section in song.sections) or bool(hooks)
            blocking = [r for r in rep["refusals"] if r.code not in unasked]
            coverage_out.append({"id": "function:draft", "layer": "function",
                                 "status": ("refused" if blocking else "answered")
                                 if requested else "not_requested",
                                 **({} if requested else
                                    {"message": _SECTION_TYPES_NOT_CHECKED})})
            if requested:
                seen_located = set()
                # WHICH FINDING IS A NUMBERED ROW'S OWN (bug hunt 2026-11-20,
                # finding 30; R2's review, 2026-11-23). One finding is written
                # per refusal, below, in this order. A refusal whose failed
                # words all have a draft line writes `:L<n>` rows and no
                # numbered one, so the numbered rows of a code can be fewer
                # than its findings, and counting rows named the wrong one.
                # Each numbered row carries its refusal's place among the
                # refusals of its code.
                place_in_code = collections.Counter()
                for index, refusal in enumerate(rep["refusals"]):
                    finding_index = place_in_code[refusal.code]
                    place_in_code[refusal.code] += 1
                    located = [f for f in refusal.failed_words if f.line is not None]
                    unlocated = [f for f in refusal.failed_words if f.line is None]
                    for f in located:
                        row = {
                            "id": f"function:{refusal.code}:L{f.line}",
                            "layer": "function", "status": "refused", "code": refusal.code,
                            "line": f.line, "token": f.token, "word": f.word,
                            "text": f.text}
                        key = tuple(sorted(row.items()))
                        if key in seen_located:
                            continue
                        seen_located.add(key)
                        coverage_out.append(row)
                    if located and not unlocated:
                        continue
                    record = {"id": f"function:{refusal.code}:{index}",
                              "layer": "function",
                              "status": ("not_requested" if refusal.code in unasked else "refused"),
                              "code": refusal.code, "finding_index": finding_index}
                    if unlocated:
                        # Expansion has section-local evidence, not a draft
                        # coordinate. It must not erase the known failures.
                        record["location_scope"] = "section_local"
                        record["failed_words"] = [
                            {"side": f.side, "section_line": f.section_line,
                             "token": f.token, "word": f.word, "text": f.text}
                            for f in unlocated]
                    coverage_out.append(record)
                # WHAT THE REGISTRY EXPECTS OF THESE SECTIONS AND NOTHING ASKED
                # (issue #676 gaps 3 and 5, 2026-11-13). `function:draft` reads
                # "answered" when every question PUT was answered. The
                # convention also expects a chorus to differ from its verse,
                # and a `build` to raise tension, and neither was put: one
                # contrast is measured (the bridge against the verse) and no
                # acoustic effect can be read off words. Until now the layer's
                # "answered" covered that silence. These are disclosed the way
                # NO_COMPARATOR already is, as `not_requested` rows carrying a
                # code -- with the grader's sentence on the row itself, since
                # nothing was measured and so there is no finding to carry it.
                # A `not_requested` row is never counted as answered or
                # refused and never withholds certification.
                for gap in rep.get("not_asked", ()):
                    coverage_out.append({"id": f"function:{gap.code}:draft",
                                         "layer": "function", "status": "not_requested",
                                         "code": gap.code, "message": gap.message,
                                         "evidence": gap.evidence})
            coverage_out.append({"id": "shape:draft", "layer": "shape", "status": "answered"})
        whole = []
        for f in rep["findings"]:
            whole.append(Finding(
                f.code, f.severity,
                f.message, f.evidence, [], subject=getattr(f, "subject", ())))
        for r in rep["refusals"]:
            evidence = r.evidence
            if r.code == "HOOK_UNDECLARED" and plan_declined and song.title:
                # Say what became of the title, on the note that explains
                # the missing hook -- a reader of the report must not have
                # to infer that the title question went unasked (#676).
                evidence = (
                    f"{evidence} The plan declared no hook: {plan_declined}. "
                    f"The title {song.title!r} is carried as the song's "
                    f"name; 'is the title in the hook?' was not asked, and "
                    f"is not counted as answered.")
            whole.append(Finding(r.code, "note", r.message, evidence,
                                 sorted({f.line for f in r.failed_words if f.line is not None})))

        # THE SHAPE LAYER, JOINED 2026-08-14, and it names the one defect this
        # harness was built for and could not see from here. `grid.stanza_lock`
        # says so in its own docstring: "THE SPECIFIC CLICHE THIS NAMES:
        # sixteen bars of 4/4 carrying four lines, repeated. Nothing in this
        # repo could see that before -- the rhyme checker would certify it as
        # clean, because every check it had was about words." It was reachable
        # from `lyric_harness.py`'s `grid` verb and from NOTHING that grades a
        # draft: `song_function_report` never calls it, so all six codes --
        # METER_LOCKED, SECTION_LENGTH_LOCKED, QUATRAIN_LOCK, DOWNBEAT_LOCKED,
        # UNIFORM_ANACRUSIS, PHRASE_LENGTH_LOCKED -- were computed by a
        # function no grading path reached. Same shape as OVERLAPPING_SPANS
        # (known gap 9) and as `song_function_report` itself before
        # 2026-08-11: built, tested, and wired to the wrong surface.
        #
        # NOT folded into `song_function_report`. That function's contract is
        # "every FUNCTION-dependent question, asked once", and it keeps a
        # doctrine-79 asked/answered/refused triple over questions of ONE
        # kind. `stanza_lock` reads bars, meters and line placement and never
        # touches `Section.function`, so counting it there would inflate a
        # triple whose own docstring records it already going negative once.
        #
        # NOTES, never flags, on the argument the docstring above makes for
        # RETURN_LOCKED: this is a measurement against a CONVENTION at an
        # uncalibrated 0.90 threshold (doctrine 16, and UNIFORM_ANACRUSIS's
        # own evidence says n=1 song is not a calibration, doctrine 72). 5/4
        # and an 11-bar bridge are choices, not repairs, so this may not be
        # the thing that fails `verify()` (doctrine 96).
        #
        # A PROPERTY OF THE DECLARED GRID, NOT OF THE WORDS, and the evidence
        # says so rather than leaving a reader to infer it: `uniformity` reads
        # sections, bars, meters and beats, so alone among everything this
        # method returns, the answer does NOT move when the draft is revised.
        # It is surfaced anyway because the writer is being told what container
        # they are writing into, which no per-line finding can say.
        for f in GR.stanza_lock(song):
            whole.append(Finding(
                f.code, "note", f.message,
                f.evidence + "  [SHAPE: read off the DECLARED grid — bars, "
                "meters and line placement — so unlike every other finding "
                "here it does not move when the words are revised.]", []))
        return whole

    # -- inspection -------------------------------------------------------

    def _floor_for(self, m):
        """A copy of the slop floor whose mandated pairs come from the MANDATE.

        `SlopFloor._pairs` and `QualityFeatures.extract` both route through
        `pairs_from_scheme`, which groups the scheme string by CHARACTER — so
        it reads X as a rhyme class. That is the fourth site of the defect
        CLAUDE.md records at `check_scheme`: on this repo's own song, 24 lines
        declared free became one 276-pair rhyme class and the brief demanded
        that `mailboxes` rhyme with `does`. Those files are not owned here, so
        the pairs are supplied instead of the string, on per-call SHALLOW
        COPIES — nothing the caller handed in is mutated, and the defect
        itself is still reachable through `SlopFloor` directly for whoever
        fixes it there.

        A DECLARED RETURN IS SUBTRACTED, because the floor would charge the
        writer for obeying the mandate. Doctrine 3's inversion is exactly this:
        where a return is REQUIRED, repetition IS the requirement, and
        `RefrainScheme.check_identity`'s own docstring already says handing
        these pairs to a rhyme grader "would flag every correct refrain".
        `to_mandate` acts on that by keeping identity out of `Mandate.groups`
        -- but an A-1 mark also carries a rhyme LETTER, so `to_mandate` builds
        groups from `blocks(self.code)` and the return pairs come back in
        through the rhyme half. `--returns=` is blunter still: it passes the
        same group list as both `groups` and `returns`. So on every path a
        writer actually uses, the floor was seeing the returns after all.

        WHAT THAT COST, measured on this repo's own villanelle fixture -- a
        formally perfect one:

            SHIPPED   pairs=93   REPEAT_IN_VERSE=1   ("carried by 6 of 93
                                 pairs, under the declared 50% needed to read
                                 it as a refrain")
            SUBTRACT  pairs=81   REPEAT_IN_VERSE=0

        while `returns_check` on the same draft returns [] -- the returns are
        perfect and the layer that understands them says so. Two layers, one
        draft, opposite verdicts, and the one that was wrong is the one that
        does not know what a refrain is. Before today's severity split those
        were FLAGS; the demotion masked this and never named it.

        SUBTRACT RATHER THAN LICENSE-IN-PLACE, which was the obvious-looking
        fix and is inverted. Licensing would route a 2x chorus into the
        one-off branch (`seen == 1`) and flag it as "recurs NOWHERE"; a 3x
        chorus would land on the recurring branch and be handed the
        refrain-licence disclosure (~~93.5%~~ 94.7% as of the 2026-08-14
        re-derivation -- see `SlopFloor.radif_min_pair_fraction`), which was
        measured on recurring rhyme REPETENDS and says nothing about a
        declared identity. There is no threshold that fixes
        it, because a return's pair-density is a fact about how many times the
        chorus repeats -- song structure, not craft.

        `return_pairs()` and not `identity_pairs()`: `requirement()` answers
        LICENSE_REPEAT for non-verbatim and UNKNOWN returns too, so an
        identical word is not a defect there either.

        SECOND-ORDER, AND THE REASON THIS IS NOT ONLY A SEVERITY QUESTION: the
        return pairs were also inflating `npairs`, the denominator every real
        radif is licensed against, so they could push a genuine refrain under
        `radif_min_pair_fraction` and un-license it. They leave the numerator
        and the denominator together.

        This changes the pair set the FEATURE layer sees as well, not just the
        relation layer -- `PREDICTABLE_RHYME`'s denominator moves on a draft
        with returns. That is defensible (a returned line's rhyme was already
        scored at its first instance, so those pairs were double-counted) but
        it is a change beyond the relation checks and is said out loud here
        rather than slipped in.
        """
        # The floor reads LINE ENDS. Project only obligations that bind both
        # ends; an internal/head/token mandate cannot license measuring an
        # unrelated pair of end words. Keep pairs declared at both places
        # once, and continue to subtract licensed returns.
        pairs = sorted((i - 1, j - 1) for i, j in _floor_pair_groups(m))
        qf = copy.copy(self.floor.qf)
        qf.pairs_from_scheme = staticmethod(lambda _s, _p=pairs: list(_p))
        fl = copy.copy(self.floor)
        fl.qf = qf
        fl._pairs = lambda _lines, _s, _p=pairs: list(_p)
        # The floor no longer reads the lines a plan requires to repeat: the
        # word-variety and same-first-word checks that excused them were
        # removed by the owner's ruling, 22 Nov 2026.
        return fl, "?" * m.n_lines

    def earned_pair_ban(self, v, profile=None):
        """The existing two-tier ban for one judged pair, shared by readers.

        It returns the same Finding inspect files; unrelated floor layers
        need not be executed to ask this named pair obligation.
        """
        if v["why"] or "REPEAT" in v["relations"]:
            return None       # a violation, or a declared identity
        # A PAIR JUDGED UNDER A DECLARED NON-DEFAULT STRUCTURE IS NOT
        # ASKED THIS QUESTION. Both tiers below are END-RHYME laziness
        # instruments — `spelled_rime` reads the spelled ENDING and the
        # modal table ranks END-RHYME partners over eng-song pairs — so
        # asking them of a skothending (coda-only, line-internal
        # anchors) or a Kalevala alliteration (word ONSETS) would grade
        # the wrong axis with the wrong corpus and call the answer
        # doctrine 9. The structure's own laziness regime arrives only
        # by preregistered calibration (Structure.calibrated), and until
        # one adopts, the honest state is DISCLOSED once per draft by
        # the uncalibrated-structure note rather than faked per pair
        # here (doctrine 20). `structure` is None on every mandate that
        # never learned the coordinate, so this line is unreachable on
        # every pre-catalog path.
        _vs = v.get("structure")
        if _vs is not None:
            from quality import structures as _STm
            # Corpus measurements keep the structure-specific calibration.
            # Writing checks only actual rhyme relations before calling here;
            # declaring a different structure cannot waive that pair ban.
            if _vs != _STm.DEFAULT and not self.writing:
                return None
        i, j = v["lines"]
        # THE WORDS THE RHYME JUDGE READ, folded and stripped as
        # `line_anchors` folds them. ~~`w.lower()`~~ REPLACED 2026-11-21 (bug
        # hunt F18): the raw token kept a closing quote mark, so `desire’`
        # was in no head and the ban was off while the rhyme still passed.
        wi, wj = (_end_key(w) for w in v["endwords"])
        # TIER 1 FIRST — HOMEOTELEUTON (owner's rule, 2026-08-18): the
        # pair's own SPELLINGS decide, no field consulted, so a
        # same-rime partner outside the finite field cannot slip
        # through. hAIR/chAIR, stOVE/cOVE, sOWN/grOWN: the rhyme was
        # found by pattern-matching the ending, and it is banned
        # whatever the corpus frequency says. Symmetric by
        # construction, and pursued mandatorily (loop.MANDATORY_PURSUE)
        # — the two-tier ban exists because a reviser iterating
        # candidates until the modal check passed was landing at rank 7
        # of the same predictability list, and same-spelled endings are
        # rank zero: the ones a search finds without even hearing them.
        # ~~`ri, rj = self._spelled_rime(wi), self._spelled_rime(wj)` and
        # `ri == rj`~~ REPLACED 2026-11-23: that compared FIRST readings, so
        # a word stressed two ways was cut at the wrong vowel when the pair
        # rhymed on its other reading (cat/combat, went/content). The pair
        # is asked through `_same_spelled_ending`, which keeps that
        # comparison and adds the readings that rhyme.
        ri = self._same_spelled_ending(wi, wj)
        # A HOMOPHONE PAIR IS NEVER CAUGHT (owner's ruling, 2026-11-20): the
        # ban stays for different-sounding words on one spelled ending, but a
        # word rhyming with itself (returned above) or with a homophone
        # (knight/night, read as RIME_RICHE) is identical rhyme.
        # WIDER THAN HOMOPHONES, AND MEANT (owner's decisions, 2026-11-27).
        # RIME_RICHE is every pair that sounds the same from the start of the
        # last stressed syllable: one word inside the other (day/today,
        # ground/playground) and two longer words (location/vacation,
        # inside/outside). Among the pairs of common words that rhyme on
        # their first readings that is 6,636 pairs of the first kind and
        # 34,722 of the second, all on one spelled ending (he was shown
        # 6,622 and 34,604, counted before words said as letters left those
        # endings and on first readings alone). Shown both with their
        # counts, the owner decided both stay allowed. The sentence writers are shown lists them
        # (`plan._limit_same_spelled_ending`).
        if ri and "RIME_RICHE" not in v["relations"]:
            return Finding(
                "HOMEOTELEUTON", "note",
                f"L{i}/L{j} rhyme on the SAME SPELLED ENDING "
                f"({v['endwords'][0]!r}/{v['endwords'][1]!r}, both "
                f"-{ri}) — banned before any frequency judgment",
                f"spelled rime {ri!r} on both sides.", [i, j],
                (v["label"],))
        # TIER 2 — the ~~frequency~~ EVIDENCE-GATED ban over the
        # differently-spelled remainder (2026-09-24, `MISSING.md` M-310:
        # only partners the song table has seen answer the call, at most
        # `modal_exclusion` of them; `joint_field` composes the same two
        # tiers for the OFFERS, so menu and verdict agree).
        # THE HEAD ONLY (M-185): `modal_field` also builds the offer,
        # and the offer now screens its words by their own heads.
        # The head from the table's own partners (`modal_head_evidenced`):
        # the same words `modal_head` would name past tier 1, without
        # building either word's whole field.
        forbidden_i = self.modal_head_evidenced(wi, profile=profile)
        forbidden_j = self.modal_head_evidenced(wj, profile=profile)

        # ~~"is one of the {modal_exclusion} most-predictable answers"~~ —
        # 2026-09-24, EVIDENCE-GATED HEAD (`_rank_field_compute`). The head
        # can now be SHORTER than `modal_exclusion`, so the sentence names
        # the head's own size and the count that put the word in it: a ban
        # that says "most predictable" states the evidence it rests on.
        def _said(partner, call, p_low, c_low, forbidden):
            n = FREQ.LAYER.conditional("eng-song", c_low,
                                       scoring=FREQ.UNSEEN).get(p_low, 0)
            same = self._same_ending_as(c_low)
            size = sum(1 for x in forbidden if not same(x))
            which = ("the most-predictable answer" if size == 1 else
                     f"one of the {size} most-predictable answers")
            return (f"{partner!r} is {which} to {call!r} — realised as its "
                    f"rhyme partner {n} time(s) in the song corpus")
        hits = []
        if wj in forbidden_i:
            hits.append(_said(v['endwords'][1], v['endwords'][0], wj, wi,
                              forbidden_i))
        if wi in forbidden_j:
            hits.append(_said(v['endwords'][0], v['endwords'][1], wi, wj,
                              forbidden_j))
        if not hits:
            return None
        return Finding(
            "MODAL_RHYME", "note",
            f"L{i}/L{j} rhyme, but the pair is one this word's own "
            f"forbidden-modal set would exclude if either line were "
            f"being revised",
            "; ".join(hits) + ". modal_exclusion="
            f"{self.rdecl.modal_exclusion} over the differently-spelled "
            "remainder, at most, and only partners the song corpus has "
            "seen answer the call (the same-spelled class is banned "
            "outright as HOMEOTELEUTON); set it to 0 to silence this the "
            "same way "
            "it silences the reactive check. Doctrine 9's "
            "exclusion is otherwise only consulted when fixing an "
            "already-flagged line; this asks the same question of a "
            "pair that never failed anything, because a first draft "
            "can reach for the predictable rhyme exactly as easily as "
            "a revision can.", [i, j], (v["label"],))

    def inspect(self, lines, mandate=None, profile=None, blueprint=None,
                subdivision=None, assume=None):
        """-> {line_no: [Finding]} plus a 'whole' key for item-level findings.

        Two sources, deliberately kept apart: the CORRECTNESS engine says
        whether a mandated rhyme holds, the SLOP FLOOR says whether the writing
        is outside the range human verse occupied. They fail for different
        reasons and a caller should see which is which.

        A THIRD SOURCE, OPT-IN. `blueprint` (a `quality/fit.py` path or dict)
        adds the syllable-fits-the-bar layer to the SAME finding set, which is
        what lets `verify()`'s existing net-negative rule catch a revision
        that fixes a rhyme and breaks the meter, without a new rule. Omit it
        and nothing changes — meter is not checked unless asked for.
        `subdivision` is a `quality.fit.Subdivision`, a real declared choice;
        without one, `_meter_findings` still runs and reports (once, not per
        line) that the subdivision-dependent findings were not answered,
        rather than silently skipping the layer.

        THE SAME `blueprint` ALSO ADDS `quality/grid.py`'s FUNCTION layer —
        does the chorus return the same shape, does the bridge contrast, does
        the declared hook actually recur. Not a fourth parameter: a
        blueprint's sections have always been able to declare `"function"`
        and a blueprint has always been able to carry top-level `"hooks"`,
        and nothing before this read either. See `_function_findings`.

        The returned dict's `"blueprint_declared"` key is `blueprint is not
        None`, restated in the data rather than left implicit in whatever the
        caller happened to pass — omitting meter/function is the ordinary
        case and NOT a Finding (a caller who never asked for that layer is
        not shown a note about not having asked), but a caller reading this
        dict alone, later, without the call site in view, has no other way
        to tell "meter is clean" from "meter was never asked."

        A FOURTH SOURCE, ALWAYS ASKED AND NEEDING NO PARAMETER —
        `quality/readability.py`'s own report, over EVERY line. The mandate's
        refusals (`SCHEME_UNREADABLE`) only ever covered pairs the mandate
        puts TOGETHER, so an unreadable end word on a line the mandate leaves
        FREE produced nothing at all, though `_matrix` computes the record for
        it on every run. Every one of those findings arrives as a NOTE even
        where `readability.report` calls it a flag — see the block itself for
        why, and for why that asymmetry resolves in this direction.

        A DECLARED `Mandate.scope` IS A Finding, and the difference from the
        paragraph above is the whole of doctrine 20. An omitted blueprint is a
        layer the caller declined to ask for; a declared scope is the caller
        DECLARING that the mandate does not speak about certain lines, and
        every collision touching one of them is then `UNDECLARED` rather than
        an unintended rhyme. Those come back as `COLLISION_UNDECLARED` per
        line plus one whole-draft `MANDATE_SCOPE_DECLARED`, both notes. With
        no scope — every mandate this repo builds from the CLI — neither is
        ever emitted and every finding here is bit-for-bit what it was.
        """
        if (getattr(self.lex, "catalog_selection", None)
                or isinstance(blueprint, dict) and blueprint.get("song_form")):
            from quality.catalog_grading import _count_readers
            best = None
            # One inspection owns the shared work. Pinned readers differ only
            # in their occurrence declarations. Keep every verdict separate.
            shared = {}
            for reader in _count_readers(self.lex, lines, blueprint):
                trial = Reviser(reader, self.decl, self.rdecl, self.floor, self.writing)
                trial._pronunciation_origin = self._pronunciation_origin
                from quality.lexicon_supplement import SupplementedLexicon
                # Both built-in readers leave their dictionary and supplement
                # unchanged on lookup. A fallback or subclass may carry state.
                if type(reader) in (Lexicon, SupplementedLexicon) and reader.g2p_fallback is None:
                    trial._count_work = shared
                result = trial.inspect(lines, mandate, profile, blueprint, subdivision, assume)
                cost = (len(result["coverage"]["refused_obligations"])
                        + sum(f.severity == "flag" for f in result["whole"])
                        + sum(f.severity == "flag" for fs in result["per_line"].values() for f in fs))
                if best is None or cost < best[0]:
                    best = cost, result
                if not cost:
                    break
            if best is not None:
                return best[1]
        m = self.mandate(lines, mandate)
        per, whole = {}, []
        seen = {}

        def add(ln, f):
            """One Finding per line, once. A floor finding carries every line
            it touches in `locations`, so a 18-pair SHARED_SUFFIX used to be
            appended to line 1 six times and printed six identical blocks
            (BACKLOG 1.5) — which does not hide a finding, it hides the OTHER
            findings underneath it."""
            bucket = seen.setdefault(ln, set())
            key = (f.code, f.message, f.evidence, tuple(f.locations))
            if self.writing and f.code in WRITING_BAN_CODES:
                key += (tuple(f.groups), tuple(f.subject))
            if key in bucket:
                return
            bucket.add(key)
            per.setdefault(ln, []).append(f)

        fl, pseudo = self._floor_for(m)
        omitted = sorted(set(m.pairs0()) - set(fl._pairs(lines, pseudo)) -
                         {(i - 1, j - 1) for i, j, *_ in m.return_pairs()})
        if omitted:
            whole.append(Finding(
                "FLOOR_LOCUS_SCOPE", "note",
                "end-rhyme floor checks exclude pairs declared only at other anchors",
                f"{len(omitted)} line pair(s) bind internal, head, token or other "
                "non-default anchors or structures. Their declared relations are graded at "
                "those anchors; no line-end predictability, suffix or stock-pair "
                "finding stands in for that measurement. Lexical and other "
                "whole-draft checks still run on the complete draft.", []))
        work = self._count_work
        if work is None or type(fl) is not SlopFloor:
            findings = fl.check(lines, pseudo)
        else:
            # The floor has its own fixed lexicon. _floor_for supplies the
            # projected pair list and pseudo-scheme, never the trial reader.
            key = (tuple(lines), pseudo, tuple(fl._pairs(lines, pseudo)))
            if key not in work:
                work[key] = fl.check(lines, pseudo)
            findings = copy.deepcopy(work[key])
        for f in findings:
            if f.locations:
                for ln in dict.fromkeys(f.locations):
                    add(ln, f)
            else:
                whole.append(f)

        # THE STANZA GROUND, FROM THE BLUEPRINT THE WRITER DECLARED. See
        # `grade`'s own docstring for why this is passed and never derived
        # here: an all-zero stanza vector is M-39(b)'s defect. `blueprint`
        # already carries a per-line section (it is what `_function_findings`
        # reads), so a writer who declared one has already supplied the
        # ground, and a writer who did not gets refusals from the five
        # `frame="stanza"` schemas rather than a manufactured frame.
        _sections = None
        if blueprint is not None:
            try:
                _song, _ = GR.song_from_blueprint(blueprint)
                _sections = [l.section for l in _song.lines][:len(lines)]
                if len(_sections) < len(lines):
                    _sections = None      # a partial map is not a ground
            except Exception:
                _sections = None
        rep = self.grade(lines, m, profile=profile, sections=_sections)
        # A DECLARED STRUCTURE WITH NO LAZINESS DATA IS SAID OUT LOUD, ONCE
        # PER DRAFT (doctrine 48: silence about it would read as clean).
        # `Structure.calibrated` is True only where a preregistered
        # calibration has ADOPTED a measured laziness regime under THAT
        # structure's own pairing relation — today exactly the comparator
        # sentinel. Every other declared row grades CORRECTNESS (its judge
        # answers true/false/refused) and cannot grade LAZINESS: the modal
        # table and the spelled-rime class are end-rhyme instruments, and
        # the pair check above skips these verdicts for exactly that
        # reason. One NOTE for the whole draft, not one per pair — the fact
        # is about the DECLARATION, not about any line's words, and a
        # per-pair charge would be the inflation `song_function_report`'s
        # counting docstring records (one fact, N records).
        if getattr(m, "structures", ()) and any(m.structures):
            from quality import structures as _STw
            # LANGUAGE-AWARE since the Kalevala adoption (2026-08-18):
            # `calibrated` is a tuple of language codes, and this Reviser
            # grades ENGLISH drafts, so the note fires unless the row's
            # regime covers "eng" — a Finnish-measured table declared on
            # an English draft is doctrine 8's case, disclosed rather
            # than silently borrowed.
            _uncal = sorted({name for name in m.structures
                             if name
                             and "eng" not in _STw.get(name).calibrated})
            if _uncal:
                whole.append(Finding(
                    "STRUCTURE_UNCALIBRATED", "note",
                    f"declared structure(s) {', '.join(repr(x) for x in _uncal)} "
                    f"have no measured laziness tier FOR THIS DRAFT'S "
                    f"LANGUAGE (eng) — correctness is graded "
                    f"by the catalog's own judge, "
                    + ("structure-specific laziness is NOT graded" if self.writing
                       else "laziness is NOT graded"),
                    f"Structure.calibrated is False for these rows: no "
                    f"preregistered calibration has adopted a predictability "
                    f"table or a lazy class under their own pairing "
                    f"relation. The writing bans (HOMEOTELEUTON / MODAL_RHYME) "
                    f"still apply when the actual bound words rhyme; "
                    f"they do not grade structure-specific laziness."
                    if self.writing else
                    f"Structure.calibrated is False for these rows: no "
                    f"preregistered calibration has adopted a predictability "
                    f"table or a lazy class under their own pairing "
                    f"relation, so the two-tier ban (HOMEOTELEUTON / "
                    f"MODAL_RHYME) does not apply to their pairs and nothing "
                    f"stands in for it. The meter-band pattern is the road: "
                    f"register -> measure -> adopt -> CI re-derives.", []))
        if not m.independent():
            whole.append(Finding(
                "MANDATE_NOT_INDEPENDENT", "note",
                "this mandate was DERIVED from the rhyme graph, so its groups "
                "band-pass by construction and an empty rhyme-violation list "
                "is an identity rather than a verdict",
                f"{m.origin}. Doctrine 14: a control may not be defined in "
                f"terms of the quantity it controls. What is still evidence "
                f"here: refusals, REPEAT edges the graph admits and a mandate "
                f"rejects, the slop floor, and grading this cover at a "
                f"DIFFERENT theta from the one that produced it.", []))

        # HELD RHYME PAIRS, UNDER A PLAN ONLY (stage 5). A plan puts a verbatim
        # copy in a group of its own, and that group gets its rhyme only
        # through the copy. So while a return class's members END on
        # different words, the SCHEME_VIOLATION and SCHEME_COLLISION pairs
        # inside the groups that class sits in are one fact, the class's
        # RETURN_NOT_VERBATIM (a flag, which blocks), and they are held. Once
        # the class agrees nothing is held and every pair is judged.
        #
        # A HELD PAIR STILL STANDS FOR `verify` (2026-11-18, review B1). A
        # held pair can be a fault of its own, not one the changed copy
        # made. Each pair not raised is kept in `_held` as the finding it
        # would be, and returned under "held"; `verify` counts those on both
        # sides of its diff. So the repair that makes the class agree is not
        # charged with the pair it uncovers, and a pair broken while it is
        # held is a new flag. ~~`_held` was a bare count of pairs~~.
        _holds, _held = [], []
        # AN UNDEALT COPY, UNDER A PLAN ONLY (stage 5, owner's calls A and B,
        # 16 Nov 2026). A later new-words instance copied whole from the
        # first, or a reprising line (an outro's) copied from the section it
        # reprises, is one fact with one name: the copied instance's
        # RETURNS_WITH_SAME_WORDS, or the line's SCHEME_VIOLATION where that
        # flag stands, else its CROSS_FUNCTION_REPRISE. The rhyme-layer notes
        # that only restate the copy (the copy against its source, or against
        # what its source already rhymes with) are held. A flag is never held
        # behind a note.
        _copy_of, _reprise_copies = {}, set()
        if blueprint is not None and self._blueprint_planned(blueprint):
            _holds = self._held_rhyme_lines(m, lines)
            _copy_of, _reprise_copies = self._undealt_copies(m, lines,
                                                             blueprint)
        _held_lines = set().union(*(held for _c, held, _l in _holds))
        _collided = {tuple(c["lines"]) for c in rep["collisions"]}

        _class_of = {x: frozenset(r) for r in m.returns
                     if not getattr(r, "placed", False) for x in r}

        def _restates_copy(i, j):
            # The pair restates the copy when the copy's source, or a line
            # the plan returns it as, already is, rhymes with, or collides
            # with the other side.
            if i not in _copy_of and j not in _copy_of:
                return False
            a, b = (_class_of.get(y, frozenset({y}))
                    for y in (_copy_of.get(i, i), _copy_of.get(j, j)))
            return bool(a & b) or any(
                (min(u, v), max(u, v)) in _collided
                or set(m.groups_of(u)) & set(m.groups_of(v))
                for u in a for v in b)

        from quality import pronunciation as _PRf
        _sv_lines = set()
        _short_filed = set()
        for v in rep["violations"]:
            i, j = v["lines"]
            if v.get("short"):
                # A LINE TOO SHORT FOR ITS WORD PLACE (`grade()`): one flag
                # on the short line itself, per group, saying how long it
                # must be. Never held: the line is short whatever the copy.
                for side in v["short"]:
                    ln = side["line"]
                    if (ln, v["label"]) in _short_filed:
                        continue
                    _short_filed.add((ln, v["label"]))
                    # Not in `_sv_lines`: that names a copied line by its
                    # rhyme flag, and a short line is another fact.
                    other = j if ln == i else i
                    add(ln, Finding(
                        "SCHEME_VIOLATION", "flag",
                        _PRf.short_line_sentence(
                            ln, side["words"], side["token"],
                            f"Group {v['label']}", side["left_out"]),
                        f"group {v['label']} {v['members']} ties word "
                        f"{side['token']} of line {ln} to line {other}, and "
                        f"the grader counts {side['words']} sung word"
                        f"{'' if side['words'] == 1 else 's'} on line {ln}, "
                        f"so the tie is not met until line {ln} has a word "
                        f"{side['token']}", [ln],
                        groups=(v["label"],)))
                continue
            _copied = "".join(f" L{x} copies L{_copy_of[x]}."
                              for x in (i, j) if x in _copy_of)
            _violation = Finding(
                "SCHEME_VIOLATION", "flag",
                f"L{i} and L{j} are both in group {v['label']} "
                f"{v['members']} but do not stand in the relation it "
                f"requires",
                f"{v['why']} (score {v['score']:.3f}; "
                f"{v['endwords'][0]!r} ~ {v['endwords'][1]!r})"
                f"{v.get('attribution', '')}{_copied}", [i, j],
                groups=(v["label"],))
            if i in _held_lines and j in _held_lines:
                _held.append((j, _violation))
                continue
            _sv_lines |= {i, j}
            add(j, _violation)
        if self.writing:
            for v in rep["verdicts"]:
                # The detector measures rhyme endings, not an unrelated
                # alliteration/assonance that satisfied a declared group.
                if not {"RHYME", "RIME_RICHE", "PROMOTED_RHYME"}.intersection(
                        v["relations"]):
                    continue
                finding = self.earned_pair_ban(v, profile)
                if finding is not None:
                    i, j = v["lines"]
                    # Pair words AND their actual bound slots are identity:
                    # swapping one prohibited pair for another is no repair.
                    subject = (self.writing_policy,
                               *(_end_key(w) for w in v["endwords"]),
                               _SL.spell_slot(m.slot_of(v["group"], i)),
                               _SL.spell_slot(m.slot_of(v["group"], j)))
                    add(j, replace(finding, severity="flag", subject=subject))
        default_licensed = self.rdecl.repeat_licence == "refrain"
        for v in rep["repeats"]:
            i, j = v["lines"]
            # Same gate as `grade()` above, and for the same reason: without
            # it a letter scheme's REQUIRE_RHYME answers before the switch is
            # read, and the REFRAIN_REPEAT notes below drop to zero at
            # repeat_licence="refrain".
            declared, is_violation = (
                (False, None) if not m.returns
                else m.requirement(i, j).decided("repeat_is_violation"))
            if declared:
                if is_violation:
                    continue          # SCHEME_VIOLATION already covers it
                req = m.requirement(i, j)
                if req is SC.REQUIRE_RHYME:
                    # A rhyme pair on one word (owner's ruling, 2026-11-20:
                    # a word may rhyme with itself) is identical rhyme, not
                    # a refrain; the floor's REPEAT_IN_VERSE note records it.
                    continue
                ev = (f"the MANDATE requires this: {req.gloss}. Doctrine 18's "
                      f"count-and-fraction test does not apply here — this "
                      f"is not a claim earned by measurement, it is a "
                      f"declared `Return`.")
            elif default_licensed:
                ev = ("the licence was DECLARED (repeat_licence='refrain'), "
                      "not earned: doctrine 18 wants a count AND a declared "
                      "fraction of the item's pairs before a repetend is a "
                      "form, and this loop measures neither")
            else:
                continue              # allowed and undeclared: identical
                                      # rhyme; the floor's note records it
            add(j, Finding(
                "REFRAIN_REPEAT", "note",
                f"L{i} and L{j} are the same end word inside group "
                f"{v['label']}, licensed as a refrain", ev, [i, j], (v["label"],)))
        # A DECLARED VERBATIM RETURN THAT DID NOT COME BACK VERBATIM. This is
        # the other half of the fix above: `grade()` now correctly stops
        # flagging a CORRECT refrain as a violation, and this is what makes
        # `verify()` able to see a BROKEN one -- without it, a revision that
        # rewrites a return's words and leaves its rhyme intact introduces no
        # finding at all, and the net-negative diff (doctrine 47) has nothing
        # to catch. Doctrine 24: named as the KIND of variation
        # (`quality.grid.compare_returns`), not a bare "changed" boolean, so a
        # word-order shift and a dropped line are not the same finding.
        from quality.grid import _KIND_GLOSS
        _placed_return_refusals = set()
        for label, i, j, kind, msg in m.placed_returns_check(lines, lex=self.lex):
            if kind != "NOT_RETURNED_AT":
                _placed_return_refusals.add(label)
            locations = sorted({ln for ret in m.returns if ret.placed and ret.label == label
                                for ln, _place in ret.members()})
            whole.append(Finding("RETURN_NOT_VERBATIM" if kind == "NOT_RETURNED_AT"
                                 else "RETURN_" + kind,
                                 "flag" if kind == "NOT_RETURNED_AT" else "note",
                                 msg, "Judged word identity at the declared placements.",
                                 locations, (label or "",)))
        # ONE CHANGE, ONE FLAG (stage 5, owner's call D: pasted lyrics too).
        # `returns_check` answers per PAIR, so one changed line in a class of
        # k gave k-1 flags, some on lines that did not change. Each class is
        # read whole instead: the reading most members hold is the reference
        # (a tie goes to the first line), and each member off it gets one
        # flag on its own line, naming the first reference line.
        _checked = m.returns_check(lines)
        _by_pair = {(i, j): (label, kind, msg)
                    for label, i, j, kind, msg in _checked
                    if i is not None and kind != "OUT_OF_RANGE"}
        _off = self._off_reference(m, lines) if _by_pair else []
        # THE GROUP MERGES, COMPUTED ONCE (2026-11-18, review N6): the
        # collision loop below reads them, and the held collisions have to
        # be known here, before the flags that count them. ~~A second
        # `group_merges` call counted the held collisions~~.
        merges = self._group_merges(lines, m, profile, _sections, rep=rep)
        absorbed = {(i, j) for mg in merges for i, j, *_ in mg["edges"]}
        for c in rep["collisions"] if _held_lines else ():
            i, j = c["lines"]
            code = self._collision_code(c["relations"], c.get("undeclared"))
            if ((i, j) not in absorbed and i in _held_lines
                    and j in _held_lines and code == "SCHEME_COLLISION"):
                _held.append((j, Finding(
                    code, "note",
                    f"L{i} and L{j} RHYME and share no mandated group",
                    "held while a return class's end words differ",
                    [i, j])))
        for ref, ln, same, _n_cls in _off:
            a, b = min(ref, ln), max(ref, ln)
            label, kind, msg = _by_pair[(a, b)]
            ev = _KIND_GLOSS.get(kind, "")
            # THE NEXT STEP, IN THE MESSAGE (2026-11-18, review N2).
            # ~~"L{ln} is off the reading L{ref} holds with k other line(s)
            # of the class's N"~~ named none.
            how = (f"L{ln} differs from L{ref} and {same - 1} other "
                   f"line{'' if same == 2 else 's'} that agree; make L{ln} "
                   f"the same as L{ref}"
                   if same > 1 else
                   f"these lines should be the same; change either one")
            # THE PAIRS HELD FOR THIS CLASS, ON THIS CLASS'S FLAGS ONLY, AS A
            # SENTENCE OF ITS OWN (2026-11-18, review S3). ~~The whole
            # draft's count and labels went on every flag, run on from the
            # kind gloss with no full stop~~, so a class whose end words
            # agree said pairs were held for it.
            _mine = next(((held, labels) for members, held, labels in _holds
                          if ln in members), None)
            _n = (sum(1 for _l, f in _held if set(f.locations) & _mine[0])
                  if _mine else 0)
            held = (f". While the class's end words differ, {_n} rhyme "
                    f"pair(s) with a line in group(s) "
                    f"{', '.join(_mine[1])} are held; they are judged "
                    f"again once every return class in those groups agrees."
                    if _n else "")
            add(ln, Finding("RETURN_NOT_VERBATIM", "flag", f"{msg}; {how}",
                            (f"{kind}: {ev}" if ev else kind) + held,
                            [a, b], (label or "",)))
        for label, i, j, kind, msg in _checked:
            if (i, j) in _by_pair:
                continue          # judged per line, above
            ev = _KIND_GLOSS.get(kind, "")
            if kind == "OUT_OF_RANGE":
                # `OUT_OF_RANGE` IS NOT A VARIATION KIND and `_KIND_GLOSS` has
                # no row for it -- it is the one member of `returns_check`'s
                # output that reports a mandate that could not be READ rather
                # than a return that came back wrong, so `ev` was the empty
                # string and this was the only Finding in this method shipped
                # with no evidence at all (doctrine 79: a count with no
                # coordinate, and here not even a count).
                #
                # WHAT REACHES THIS LINE, PRECISELY. Not the case the message
                # from `quality/schemes.py` names -- "the mandate declares N
                # lines and M were given" cannot happen here, because
                # `Reviser.mandate` is `SC.mandate(spec, n_lines=len(lines))`
                # and every constructor path in it REFUSES a length mismatch
                # with `NoMandate` several frames earlier. What can: a
                # `Mandate` assembled by hand (`dataclasses.replace`, direct
                # construction) carrying a `Return` whose line lies outside
                # its OWN 1..n_lines -- the one input `_normalise_returns`
                # exists to raise on, reached by going around it. The
                # evidence says which, since the message says the other.
                whole.append(Finding(
                    "RETURN_OUT_OF_RANGE", "note", msg,
                    f"return {label or '(unlabelled)'} declares L{i} and L{j} "
                    f"the SAME LINE and the draft has {len(lines)}, so this "
                    f"return's verbatim requirement was NOT CHECKED — "
                    f"unasked, not answered clean (doctrine 20). A mandate "
                    f"built through `quality.schemes.mandate` cannot get "
                    f"here: it refuses an out-of-range return line, and it "
                    f"refuses a draft whose length disagrees with the "
                    f"mandate's. This one was built around that constructor.",
                    [x for x in (i, j) if x <= len(lines)]))
                continue
            add(j, Finding("RETURN_NOT_VERBATIM", "flag", msg,
                           f"{kind}: {ev}" if ev else kind, [i, j], (label or "",)))
        for v in rep["excused"]:
            i, j = v["lines"]
            # WHICH GROUP EXCUSED WHICH LINE. `grade()` grants the excuse per
            # LINE and both endpoints have to earn it separately, so a finding
            # that named neither was reporting the conclusion and withholding
            # the whole of the reason -- on the one reading where a line
            # having more than one group is the entire subject (doctrine 2).
            by = "; ".join(f"L{ln} answers {', '.join(labs)}"
                           for ln, labs in sorted(v.get("excused_by",
                                                        {}).items()))
            add(j, Finding(
                "MANDATE_EXCUSED_BY_OVERLAP", "note",
                f"L{i}/L{j} fail group {v['label']} and were EXCUSED because "
                f"overlap_rule='disjunctive'",
                f"{v['why']}. {by}. EVERY line of the pair had to answer "
                f"another of its OWN groups in full — a line in one group "
                f"has nothing else to answer and is never excused here, "
                f"which is doctrine 20 held at the line: an obligation "
                f"dropped with nothing answered in its place is a vacuous "
                f"pass. Under the declared default (conjunctive) this is a "
                f"violation. The disjunctive reading gets weaker the more "
                f"structure you declare, which is why it is reachable and "
                f"not the default.", [i, j], (v["label"],)))
        # A REFUSAL IS NOT A VIOLATION. Before the readability fix these
        # arrived as violations and this loop briefed a model to rewrite
        # lines that rhyme perfectly well -- Barnes's Dorset `drong`/`zong`
        # among them. Now they arrive separately and the brief says the
        # harness could not read the line, which is a different instruction
        # to a writer than "this does not rhyme".
        for r in rep["refusals"]:
            i, j = r["lines"]
            for ln in (i, j):
                add(ln, Finding(
                    "SCHEME_UNREADABLE", "note",
                    (f"L{i}/L{j} are mandated together (group(s) "
                     f"{', '.join(r['groups']) or '-'}) and a word's readings "
                     f"disagree on what the declared structure compares, so "
                     f"this rhyme is UNDECIDED rather than absent — choose a "
                     f"reading (pronunciation_options)"
                     if r.get("cause") == "readings" else
                     f"L{i}/L{j} are mandated together (group(s) "
                     f"{', '.join(r['groups']) or '-'}) under a declared "
                     f"structure the harness cannot judge from two end "
                     f"words, so this rhyme is UNKNOWN rather than absent"
                     if r.get("cause") == "structure" else
                     f"L{i}/L{j} are mandated together (group(s) "
                     f"{', '.join(r['groups']) or '-'}) and the harness could "
                     f"not read a declared rhyme anchor, so this rhyme is UNKNOWN rather "
                     f"than absent"),
                    r["reason"], [i, j], groups=tuple(r["groups"]),
                    # An unanchored member travels as data: the tag, then
                    # (line, word, where the type reads it) per member, so the
                    # connector words its own advice from the record and
                    # parses no sentence. The loop reads the lines out of
                    # either tag (`loop._unjudged_on`).
                    subject=(("unanchored_member",
                              *(x for row in r["unanchored"] for x in row))
                             if r.get("unanchored") else
                             ("unreadable_anchor", *r["repair_lines"])
                             if r.get("repair_lines") else ())))
        # THE READABILITY REPORT, JOINED — AND IT IS THE SAME LAYER AS THE
        # BLOCK ABOVE, WHICH IS WHY IT SITS HERE.
        #
        # `refusals_for_pairs` (above) is scoped to pairs the MANDATE puts
        # together, so an unreadable end word on a line the mandate leaves
        # FREE produced NOTHING AT ALL — while `_matrix` had already computed
        # a `readability_records` entry for that very line, on every run, and
        # thrown it away. MEASURED on a 4-line draft with `zzzqx` at the end
        # of L4 and only L1/L2 mandated: `readability.report` says
        # UNREADABLE_END_WORD on L4 and `inspect()` said nothing whatsoever.
        # Put the identical word on a MANDATED line and SCHEME_UNREADABLE
        # fires — so the defect is invisible to exactly the input a reader
        # reaches for first.
        #
        # ONE DEFINITION, TWO SURFACES, the same move `fit.overlap_findings`
        # makes for meter: `readability.report` is what the `readability` verb
        # prints, and calling it is a call rather than a second copy of the
        # by_token/by_piece partition and its evidence prose. Its records are
        # recomputed rather than handed `_matrix`'s, because `report(lex,
        # lines)` is that module's signature and this cell does not own that
        # file — and the two CANNOT disagree about the only field these
        # findings read: `final_unreadable` is `not line_anchors(...)`, and
        # `promote` — the one coordinate `_matrix` passes and `report` does
        # not — flips it on 0 of 4,784 real corpus lines and 0 of 41 fixture
        # lines, at BOTH of the boolean's values. Pinned in test_revise.py
        # test 34 rather than left as a hope. Warm cost 0.009s against
        # inspect()'s tens of seconds.
        #
        # SEVERITY IS RE-DECIDED HERE, AND THAT IS THE DECISION — the one
        # place this method departs from `_meter_findings`'s "severity is not
        # re-decided here", so it owes a reason. `readability.report` calls
        # UNREADABLE_END_WORD and UNREADABLE_END_WORD_PIECE **flags**; every
        # one of them arrives here as a **note**.
        #
        #  - A REFUSAL IS NOT A VIOLATION, and this loop has already paid for
        #    getting that backwards once: the comment above this block records
        #    that these arrived as violations before the readability fix and
        #    the loop "briefed a model to rewrite lines that rhyme perfectly
        #    well — Barnes's Dorset `drong`/`zong` among them". The gap is the
        #    LEXICON'S, not the poet's (doctrine 79 — a refusal in the
        #    numerator charges the wrong layer), and `verify()`'s gate is the
        #    numerator: it rejects on `new_flags` alone.
        #  - INTERNAL CONSISTENCY DECIDES IT EVEN IF THE ABOVE DID NOT.
        #    `SCHEME_UNREADABLE` — the SAME refusal, on a pair the mandate
        #    DECLARED — is a note. Importing these as flags would make an
        #    unreadable word on a line nobody mandated fail HARDER than the
        #    identical word on a line the mandate put in a group. There is no
        #    reading of doctrine 79 under which that is coherent.
        #  - WHY fit.py'S SEVERITY IS KEPT AND THIS ONE IS NOT: `FitFinding.
        #    satisfiable` answers a LOOP question — the writer's own
        #    declaration contradicts itself and only the writer can resolve
        #    it. `readability.py`'s severity answers a REPORT question — does
        #    this hole invalidate the rate being printed — and that module's
        #    own `Finding` docstring says it is shaped so "a caller that
        #    already renders floor findings renders these with no new code".
        #    It is built for RENDERING, not for gating.
        #  - AND THE LOOP HAS NO MOVE. None of these codes is in
        #    RHYME_FINDINGS, so `brief()` hands the line back with an EMPTY
        #    candidate field. As a flag each one would be briefed, attempted
        #    and never resolved. MEASURED both ways on a 4-line draft whose
        #    only defect is `zzzqx` ending a FREE line: as a note the loop
        #    returns SUCCESS in 0 rounds; kept at `readability.report`'s own
        #    `flag` it returns NO_PROGRESS after 1 round with L4 permanently
        #    `unresolved`. Add a genuinely fixable SCHEME_VIOLATION on L1/L2
        #    and the flag variant returns NO_PROGRESS after 2 rounds, still
        #    unresolved on L4. NOT `ROUND_LIMIT`: the loop notices a round
        #    that fixed nothing before it exhausts `max_rounds`, so the cost
        #    is a destroyed SUCCESS rather than a burnt budget — which is the
        #    same conclusion `quality/loop.py`'s docstring reaches about
        #    promoting the three whole-draft flags, arrived at one stop
        #    condition earlier.
        #
        # NO NEW OPT-OUT, and the reason is that one already exists AT THE
        # RIGHT LAYER. `modal_exclusion=0`, `field_band='scalar'` and the rest
        # are switches on a JUDGEMENT with two defensible answers. This is not
        # a judgement: CMUdict either has the word or it does not, and the
        # declared coordinate that moves that answer is `Lexicon(fallback=
        # "high"|"low")` (doctrine 1). MEASURED: `viewest` at the end of a
        # free line reports UNREADABLE_END_WORD at the shipped default and
        # CLEAN at both `high` and `low`. A second switch in `ReviseDeclara-
        # tion` would be a second place to change one answer, which is the
        # thing doctrine 1 forbids.
        #
        # THE BLAST RADIUS IS AT `verify()`, AND IT MOVES BOTH WAYS — MEASURED
        # on the same 4-line draft, join on against join off:
        #   unreadable -> readable   was accepted=False, fixed=[] ("nothing
        #                            was fixed" — a real repair called a
        #                            no-op); is now accepted=True with
        #                            fixed=[(4, UNREADABLE_END_WORD)]
        #   readable -> unreadable   was accepted=True with new_notes=[] —
        #                            the loop could not see the regression AT
        #                            ALL; is now accepted=True with the code
        #                            in `new_notes` and never in `new_flags`
        # So the join lets `verify()` see a change it was blind to in both
        # directions, and — because every one of these is a note — it still
        # cannot REJECT on one. That is doctrine 7 exactly: the loop discloses
        # the refusal and does not order the writer around it.
        #
        # AND ONE MORE CODE JOINED THE SAME CALL 2026-08-14, WITH NO SECOND
        # WIRE. `readability.substitution_report` — the sharper half by its
        # own docstring, "the substituted word is a plausible English word and
        # nothing about the output looks wrong" — sat 100 lines below
        # `report` in that module with two callers: its own `main()`, which
        # prints a COUNT and never a word, and one test. It is now folded
        # into `report`'s own finding list as `SUBSTITUTED_END_WORD`, so this
        # loop reaches it through the call it already makes rather than
        # through a second one (the same "one definition, two surfaces" the
        # paragraph above states).
        # WHAT IT ADDS IS NARROWER THAN THE CODE COUNT SUGGESTS, MEASURED:
        # over the 143 English song files 8,840 of 8,842 substitution lines
        # are ALREADY `UNREADABLE_END_WORD` — the LINE was never silent, only
        # the WORD was — so this is the actionable half of a finding that
        # already existed, not a newly visible population. The exception is
        # real and small: 2 lines whose end token READS and yields no
        # syllable (`...on the turf,[mm]`) are anchored on the previous word,
        # reported readable, and reached by NOTHING else in either module.
        # It arrives a NOTE from `report` itself and needs no downgrade.
        # COST, warm, on the 16-line `quality/fixtures/song.txt`: `report`
        # goes 0.0181s -> 0.0260s, of which 0.0079s is the new call, against
        # `inspect()`'s tens of seconds on the same draft.
        #
        # PER LINE, NOT WHOLE-DRAFT: these findings NAME the lines they are
        # about, so they follow the floor's own branch at the top of this
        # method — one Finding appended to each line in its `locations`, which
        # is what lets `verify()`'s multiset diff see ONE line stop being
        # unreadable while the others still are. As per-line NOTES they are
        # briefed and disclosed and start no round: `revise_loop`'s `flagged`
        # filter reads severity, so SUCCESS, NO_PROGRESS and ROUND_LIMIT all
        # mean exactly what they meant before this block existed.
        _downgraded = (
            " SEVERITY: `readability.report` calls this a FLAG; the revision "
            "loop files it as a NOTE. A refusal is not a violation "
            "(doctrine 79), and `SCHEME_UNREADABLE` — the same refusal on a "
            "pair the mandate DECLARED — is already a note, so a flag here "
            "would fail an unmandated line harder than a mandated one. The "
            "lexicon cannot read the word; the line is not thereby wrong. "
            "`Lexicon(fallback='high'|'low')` is the declared coordinate that "
            "changes what is readable (doctrine 1) — there is no second "
            "switch for it in `ReviseDeclaration`.")
        for f in RD.report(self.lex, lines)["findings"]:
            ev = f.evidence + (_downgraded if f.severity == "flag" else "")
            note = Finding(f.code, "note", f.message, ev, list(f.locations),
                           obligations=tuple((ln,) for ln in f.locations))
            if note.locations:
                for ln in dict.fromkeys(note.locations):
                    add(ln, note)
            else:
                whole.append(note)
        # THE SENTENCEHOOD LAYER (2026-08-25, `MISSING.md` M-110) — the one
        # question no sound layer asks: is this line an utterance or a stack
        # of nouns. `quality/sentencehood.py` owns the predicate and the
        # calibration; severities are CONSTRUCTED there and not re-decided
        # here (`STACKED_LINE` a per-line note, `STACKED_DRAFT` a whole-draft
        # flag of the floor's own species — it fails `song` and rejects a
        # regressing revision through `new_flags`, and it cannot stop the
        # loop, as no whole-draft flag can). An environment
        # with no tagger gets `sentencehood_checked=False` and ZERO findings
        # — a disclosed refusal, never a silent pass, the same shape
        # `blueprint_declared` already has (doctrine 20).
        try:
            _sh = SH.report(lines)
        except Exception:                                 # noqa: BLE001
            _sh = {"available": False, "findings": []}
        _sh_checked = bool(_sh.get("available"))
        for f in _sh["findings"]:
            g = Finding(f.code, f.severity, f.message, f.evidence,
                        list(f.locations))
            if g.locations:
                for ln in dict.fromkeys(g.locations):
                    add(ln, g)
            else:
                whole.append(g)
        # THE COLLISION SET, PARTITIONED. Two moves and neither changes the
        # SET: it is still every pair at or above `THETA_COLLISION` sharing no
        # group, still exactly `check_scheme`'s. What changes is which LAYER
        # each member is charged to, which is this repo's own triage rule
        # (ingestion / projection / anchor / comparator / band / structure /
        # value) applied to the only output the loop has on a passing song.
        # (`merges` and `absorbed` are computed above, before the return
        # flags that count the held collisions.)
        # `_kept_back`: the collisions a hold keeps back below (2026-11-18,
        # review N6). `near` counts the collisions raised one by one that are
        # not rhymes, so the note that states it gives its total without the
        # pairs kept back. ~~The total was the whole set~~, and a near
        # collision that was held read as one of the rhymes. No plan, no
        # hold: the total is the whole set, as it always was.
        near = _kept_back = 0
        for mg in merges:
            if _copy_of and all(_restates_copy(i, j)
                                for i, j, *_ in mg["edges"]):
                continue          # held: see AN UNDEALT COPY above
            la, lb = mg["labels"]
            ma, mb = mg["members"]
            ev = "; ".join(f"L{i}~L{j} {wa!r}~{wb!r} {sc:.3f} "
                           f"{relation_label(set(rel))}"
                           for i, j, sc, rel, wa, wb in mg["edges"])
            if mg["declared"]:
                whole.append(Finding(
                    "GROUPS_DECLARED_RETURN", "note",
                    f"groups {la} {ma} and {lb} {mb} are the same section "
                    f"returning, and the mandate SAYS SO, so the "
                    f"{len(mg['edges'])} cross pair(s) below are the form "
                    f"and not a defect",
                    f"{mg['how']}. Reported once, about the mandate, rather "
                    f"than once per line: {ev}", list(mg["lines"]), groups=(la, lb)))
            else:
                whole.append(Finding(
                    "MANDATE_GROUPS_INDISTINGUISHABLE", "note",
                    f"groups {la} {ma} and {lb} {mb} would pass as ONE group "
                    f"— every cross pair scores at or above the collision "
                    f"cut ({THETA_COLLISION}), rhyme or near rhyme alike "
                    f"(the edges below name which) — so the mandate splits a "
                    f"group the graph does not, and each of the "
                    f"{len(mg['edges'])} cross pairs is reported as a "
                    f"collision purely because the letters differ",
                    f"{mg['how']} (doctrine 2: a letter is a property of a "
                    f"LINE, so no letter scheme can say 'these two groups are "
                    f"the same words coming back'). THIS DOES NOT SAY WHICH "
                    f"IT IS: a section returning and a rhyme sound reused by "
                    f"accident are the same picture in the graph, and the "
                    f"loop does not read intent out of a score. If it is a "
                    f"return, declare it and these stop being findings; if it "
                    f"is not, one of the two groups needs a different sound. "
                    f"Edges: {ev}", list(mg["lines"]), groups=(la, lb)))
        for c in rep["collisions"]:
            i, j = c["lines"]
            if (i, j) in absorbed:
                continue
            code = self._collision_code(c["relations"], c.get("undeclared"))
            if (code == "SCHEME_COLLISION" and i in _held_lines
                    and j in _held_lines):
                _kept_back += 1
                continue          # held: see HELD RHYME PAIRS above
            if _restates_copy(i, j):
                _kept_back += 1
                continue          # held: see AN UNDEALT COPY above
            _crel = relation_label(set(c["relations"]))
            pair = (f"{c['endwords'][0]!r} ~ {c['endwords'][1]!r} "
                    f"{c['score']:.3f} {_crel}"
                    f"{c.get('attribution', '')}")
            gi = ", ".join(m.labels[k] for k in m.groups_of(i)) or "free"
            gj = ", ".join(m.labels[k] for k in m.groups_of(j)) or "free"
            if not set(c["relations"]) & (RHYME_RELATIONS | {"REPEAT"}):
                # COUNTED OFF THE RELATION, not off which code was emitted.
                # `COLLISION_CUT_IS_SCALAR_ONLY` is a statement about the CUT,
                # and the cut is applied identically to every pair in the set,
                # so an undeclared near-relation belongs in this count exactly
                # as much as a declared one — and its denominator is the whole
                # collision set either way. On a mandate with no scope nothing
                # is undeclared and this is the same number the `else` branch
                # below used to increment.
                near += 1
            if code == "COLLISION_UNDECLARED":
                out = c.get("undeclared_lines") or []
                which = " and ".join(f"L{x}" for x in out) or f"L{i}/L{j}"
                is_are = "is" if len(out) == 1 else "are"
                would = self._collision_code(c["relations"])
                msg = (f"L{i} and L{j} collide — {pair} — and the mandate "
                       f"DOES NOT SPEAK about {which}: UNDECLARED, not an "
                       f"unintended rhyme")
                ev = (f"`Mandate.scope` declares {len(m.scope)} of "
                      f"{m.n_lines} line(s) and {which} {is_are} outside it, "
                      f"so "
                      f"`requirement(L{i}, L{j})` is UNDECLARED — 'cannot "
                      f"tell' — and NOT `FREE`'s 'nothing required here' "
                      f"(doctrine 28). Reported rather than SUPPRESSED, "
                      f"because those two are also both different from "
                      f"silence: dropping this pair would make a scoped run "
                      f"indistinguishable from one where these lines were "
                      f"checked and came back clean, which is doctrine 20's "
                      f"collapse pointed the other way. It would be reported "
                      f"as {would} if the mandate reached these lines. "
                      f"Whether the collision is a defect is not a question "
                      f"this mandate asked, so the loop states the sonic "
                      f"fact and charges nothing")
            elif code == "SCHEME_COLLISION":
                msg = (f"L{i} ({gi}) and L{j} ({gj}) RHYME and share no "
                       f"mandated group — {pair}")
                ev = ("an unintended rhyme across groups. Whether that is a "
                      "defect is the writer's call and the loop does not "
                      "take it: an unmandated rhyme is quite often the best "
                      "thing in a song, and doctrine 7 makes this a floor "
                      "rather than a ranking. It is reported because it is "
                      "the one thing here that IS about the writing")
            elif code == "REPEAT_ACROSS_GROUPS":
                msg = (f"L{i} ({gi}) and L{j} ({gj}) END ON THE SAME WORD and "
                       f"share no mandated group — {pair}")
                ev = ("REPEAT, not rhyme. Doctrine 3's first sentence, and "
                      "the relation that inverts by context: a violation "
                      "inside a verse, the REQUIREMENT across chorus "
                      "instances, licensed as radif or refrain. Nothing in a "
                      "score separates those, so the loop names the relation "
                      "and stops")
            else:
                msg = (f"L{i} ({gi}) and L{j} ({gj}) collide as "
                       f"{_crel}, WHICH IS NOT A RHYME — {pair}")
                # ASKED, NOT ASSERTED — 2026-08-22. This sentence used to
                # state `admits()` is FALSE (the mandate cut)` as a fixed
                # fact, which was true only while the DEFAULT admit set was
                # the two rhyme relations. The default now admits all four,
                # so for an ASSONANCE or CONSONANCE collision the two cuts
                # AGREE and the old text told the writer their clean pair
                # would be charged. Doctrine 45's shape, in prose rather
                # than in a checker: a sentence that silently picks one
                # answer to a question the declaration decides.
                _adm = bool(set(c["relations"]) & set(self.decl.admit))
                ev = (f"scalar {c['score']:.3f} >= {THETA_COLLISION} (the "
                      f"collision cut) and `admits()` is "
                      f"{'TRUE' if _adm else 'FALSE'} (the mandate cut, "
                      f"under this run's declared admit set "
                      f"{tuple(self.decl.admit)}), so this same module "
                      + (f"would ACCEPT the pair if L{i} and L{j} were "
                         f"mandated together — it is reported here because "
                         f"the collision detector's cut is the SCALAR "
                         f"alone and says nothing about whether the "
                         f"relation was wanted"
                         if _adm else
                         f"would call the pair a VIOLATION if L{i} and "
                         f"L{j} were mandated together")
                      + ". See the whole-draft note below")
            if c.get("carried") and code != "COLLISION_UNDECLARED":
                # The group tags above read the RAW groups, where a returned
                # line is in none, so "share no mandated group" would be
                # false here: `requirement()` says these two must RHYME.
                ri, rj = c["carried"]
                via = "; ".join(f"L{x} returns L{r}" for x, r in
                                ((i, ri), (j, rj)) if x != r)
                msg = (f"L{i} and L{j} must RHYME through a declared return "
                       f"({via}; L{min(ri, rj)}/L{max(ri, rj)} is a mandated "
                       f"rhyme) and they END ON THE SAME WORD — {pair}")
                ev = (f"the mandate requires a rhyme here, carried through "
                      f"the return, and this copy no longer ends on its "
                      f"original's word, so the judged pair L{ri}/L{rj} does "
                      f"not speak for it. Identity is not rhyme (doctrine 3)")
            add(j, Finding(code, "note", msg, ev, [i, j]))
        if near:
            # Said ONCE. The argument is a property of the cut, not of any
            # one pair, and repeating it under every line is the shape of the
            # duplicate-findings defect BACKLOG 1.5 was about: it does not
            # hide a finding, it hides the OTHER findings underneath it.
            # WHAT THE WRITER READS IS THE CURRENT FACT; THE HISTORY LIVES
            # HERE (2026-09-30, song run B). This evidence string used to
            # carry the whole change record — the struck RHYME_RELATIONS, the
            # 2026-08-16 typing of `check_scheme`'s members, the single
            # `THETA_COLLISION` constant — about 1,800 characters repeated in
            # every revise brief, and it named `self.decl.admit` as what "this
            # run declared" on a run whose mandate declared
            # `schema:perfect rhyme`, which `grade()` judges without
            # consulting `admits()` at all. The record: the set is still
            # exactly `check_scheme`'s, the cut is ONE constant
            # (`lyric_harness.THETA_COLLISION`, imported), each member is
            # typed (doctrine 24), and making the two questions one was
            # MEASURED on 2026-08-16 to make NEAR_COLLISION unreachable
            # (recorded beside the cut in `Reviser._matrix`).
            _declared = sorted({str(m.relation_of(k))
                                for k in range(len(m.groups))
                                if m.relation_of(k)})
            _door = (f"its group's declared relation "
                     f"({', '.join(_declared)})" if _declared else
                     f"`admits()` at the declared admit set "
                     f"{tuple(self.decl.admit)} or a registry schema")
            whole.append(Finding(
                "COLLISION_CUT_IS_SCALAR_ONLY", "note",
                f"{near} of the {len(rep['collisions']) - _kept_back} "
                f"collision(s) on this "
                f"draft are NOT rhymes under this harness's own band, and the "
                f"collision detector reported them anyway",
                f"the collision cut is `total >= {THETA_COLLISION}`, the "
                f"scalar alone; a MANDATED pair is judged by {_door}. So a "
                f"collision here may be a pair the grade would not accept as "
                f"its rhyme. The two cuts differ on purpose (one cut would "
                f"leave NEAR_COLLISION unreachable); each collision is typed "
                f"by its own relation", []))
        if getattr(m, "scope", ()):
            # SAID ONCE, ABOUT THE MANDATE, and only when the coordinate was
            # DECLARED — a mandate with no scope speaks about every line and
            # has nothing to disclose, which is why the default path never
            # reaches this branch. Doctrine 1: an analysis states its
            # assumptions, and "which lines am I even talking about" is the
            # assumption every collision above rests on. Doctrine 79: the
            # counts are kept SEPARATE rather than summed, because "collides
            # inside what the mandate speaks about" and "collides where it
            # does not" ask different things of a writer.
            und = [c for c in rep["collisions"] if c.get("undeclared")]
            outside = sorted(i for i in range(1, m.n_lines + 1)
                             if not m.in_scope(i))
            whole.append(Finding(
                "MANDATE_SCOPE_DECLARED", "note",
                f"this mandate SPEAKS ABOUT {len(m.scope)} of {m.n_lines} "
                f"line(s); of its {len(rep['collisions'])} collision(s), "
                f"{len(rep['collisions']) - len(und)} are inside that scope "
                f"and {len(und)} touch a line it does not speak about",
                f"the {len(und)} are reported as COLLISION_UNDECLARED and "
                f"charged to nobody: `Mandate.requirement` answers UNDECLARED "
                f"there, which is 'cannot tell' and not `FREE`'s 'nothing "
                f"required' (doctrine 28). Lines outside the scope: "
                f"{outside}. "
                f"They are still graded by every mandate-INDEPENDENT layer in "
                f"this loop — the slop floor, the readability refusals, meter "
                f"and song function if a blueprint was declared — because "
                f"none of those consults a mandate at all (doctrine 96: two "
                f"sources, deliberately kept apart). A scope narrows what the "
                f"MANDATE claims, never what the draft is measured on",
                outside))
        _function_coverage = []
        if blueprint is not None:
            m_per, m_whole = self._meter_findings(lines, blueprint,
                                                   subdivision, assume)
            for ln, fs in m_per.items():
                for f in fs:
                    add(ln, f)
            whole.extend(m_whole)
            whole.extend(self._function_findings(
                lines, blueprint, coverage_out=_function_coverage, mandate=m,
                flagged_copies=tuple(frozenset({_copy_of[x], x})
                                     for x in sorted(_reprise_copies & _sv_lines))))
        else:
            _function_coverage = [
                {"id": "function:draft", "layer": "function",
                 "status": "not_requested",
                 "message": _SECTION_TYPES_NOT_CHECKED},
                {"id": "shape:draft", "layer": "shape",
                 "status": "not_requested"}]
        # No calibrated band is enforced any more (owner rulings 2026-09-28
        # and 2026-10-01; see `_band_findings`): it only fills the M-115
        # stress-run disclosure below.
        _prom_runs, _coverage_rows = {}, list(_function_coverage)
        self._band_findings(lines, runs_out=_prom_runs)
        # `blueprint_declared` is NOT a Finding. Meter/function are an OPT-IN
        # third source (see this method's own docstring) and omitting them is
        # the ordinary, common case, not a defect on the draft -- so it does
        # not belong in `whole`, which callers scan for things WRONG with the
        # song. It exists because `per_line`/`whole` being silent about meter
        # is indistinguishable from meter having been checked and found
        # clean, and a caller reading this dict alone (the CLI already prints
        # its own disclosure separately; see `_say_blueprint` in
        # lyric_harness.py) has no other way to tell the two apart.
        # `mixed_span_groups` is call metadata on the same argument (M-114):
        # a DEFAULT-relation group mixing front-of-word spans with rime
        # spans is a fact about the DECLARATION — the writer must know that
        # `21.endword` asks the spelling-class question while its siblings
        # ask the rhyme question — and it is not a defect on the draft, so
        # it is a key and never a Finding.
        # `prominence_runs` (M-115) is the same kind of key: per line, the
        # (longest stress run, longest weak run) the band's COUNT cannot
        # see — captured off the same read the band findings made, disclosed
        # and uncalibrated, never a Finding and never charged.
        from quality.floor import LENGTH_GATE_CODES
        _coverage_rows.append({"id": "sentencehood:draft", "layer": "sentencehood",
                               "status": "answered" if _sh_checked else "refused"})
        _coverage_rows.append({"id": "floor:draft", "layer": "floor",
                               "status": "refused" if any(f.code in LENGTH_GATE_CODES
                                                           for f in whole) else "answered"})
        # Undeclared setting coordinates remain outside certification.
        for layer, requested in (("meter", blueprint is not None),
                                 ("slot_grid", subdivision is not None),
                                 ("setting", assume is not None)):
            _coverage_rows.append({"id": layer + ":draft", "layer": layer,
                                   "status": "answered" if requested else "not_requested"})
        if blueprint is not None:
            for f in whole:
                if f.code in {"NOTHING_READ", "COUNT_IS_A_LOWER_BOUND",
                              "PROMINENCE_UNDECIDED", "BEATGRID_INCOMPLETE"}:
                    for ln in f.locations:
                        _coverage_rows.append({"id": f"meter:{f.code}:L{ln}",
                                               "layer": "meter", "line": ln,
                                               "status": "refused"})
        _rhyme_unknown = set(map(tuple, rep.get("refused_obligations", ())))
        for i, j, k in m.pairs():
            _coverage_rows.append({"id": f"rhyme:{i}:{j}:{k}", "layer": "rhyme",
                                   "status": "refused" if (i, j, k) in _rhyme_unknown else "answered"})
        for i, j, ret in m.return_pairs():
            _coverage_rows.append({"id": f"return:{i}:{j}", "layer": "return",
                                   "status": "refused" if ret.verbatim is SC.UNKNOWN or
                                   (ret.placed and ret.label in _placed_return_refusals)
                                   else "answered"})
        from quality.pronunciation import declaration_coverage
        _coverage_rows.extend(declaration_coverage(
            getattr(self.lex, "pronunciations", ()), lines,
            original_lines=self._pronunciation_origin))
        catalog = None
        if getattr(self.lex, "catalog_selection", None) or (isinstance(blueprint, dict) and blueprint.get("song_form")):
            from quality.catalog_grading import inspect_catalog
            catalog = inspect_catalog(self.lex, lines, blueprint, m, rep)
        if catalog:
            for index, check in enumerate(catalog["checks"]):
                location = check.get("address") or check.get("label") or str(index)
                obligation = f"catalog:{catalog['id']}:{check['kind']}:{location}"
                unknown = check["outcome"] == "unknown"
                row = {"id": obligation, "layer": "catalog_form",
                       "status": "refused" if unknown else "answered"}
                if unknown:
                    row.update(_catalog_refusal(self.lex, lines, check))
                elif check.get("lines"):
                    row["lines"] = check["lines"]
                _coverage_rows.append(row)
                if check["outcome"] == "fail":
                    affected = check.get("lines", [])
                    finding = Finding("CATALOG_FORM_MISMATCH", "flag",
                                      f"{catalog['id']}: {check['kind']} at {location}",
                                      str(check.get("expected", check.get("labels", ""))),
                                      affected, subject=(obligation,))
                    if affected:
                        for ln in affected:
                            if ln <= len(lines):
                                add(ln, finding)
                    if not affected or max(affected) > len(lines):
                        whole.append(finding)
        _refused_ids = [row["id"] for row in _coverage_rows if row["status"] == "refused"]
        _coverage = {k: rep[k] for k in ("pairs_mandated", "pairs_judged", "pairs_refused")}
        # The pairs a declared return excused from the collision set, listed
        # so a reader can audit them rather than find them simply gone.
        # Only when there is one: a run with none prints the coverage line
        # byte-identical to before, which recorded replays compare exactly.
        if catalog:
            _coverage["catalog_form"] = catalog
        if rep.get("required_echoes"):
            _coverage["required_echoes"] = [
                {"lines": list(e["lines"]), "requirement": e["requirement"]}
                for e in rep["required_echoes"]]
        _coverage.update(scope="requested_layers", certified=not _refused_ids,
                         obligations=_coverage_rows, refused_obligations=_refused_ids)
        return {"per_line": per, "whole": whole, "mandate": m, "grade": rep,
                "coverage": _coverage,
                # [(line, Finding)]: the rhyme pairs not raised while a
                # return class's end words differ. Never a finding of this
                # draft; `verify` reads them (see HELD RHYME PAIRS).
                "held": _held,
                "merges": merges, "blueprint_declared": blueprint is not None,
                "sentencehood_checked": _sh_checked,
                "mixed_span_groups": (m.mixed_span_groups()
                                      if hasattr(m, "mixed_span_groups")
                                      else []),
                "prominence_runs": _prom_runs}

    # -- the brief --------------------------------------------------------

    def _splice(self, text, slot, word):
        """-> `text` with `word` spliced in at `slot` under this lexicon's
        cut (its reader scheme and its aside rule, the coordinate `grade()`
        resolves the slot in), or None where the loop has no such move.
        The grading lexicon itself goes too, so under `v2` the splice
        replaces the occurrence `grade()`'s own `slots.resolve` binds (with
        this lexicon's declared readings), or refuses."""
        from quality.loop import swap_at_slot
        import lyric_harness as _LH
        return swap_at_slot(text, slot, word, scheme=_LH._scheme_of(self.lex),
                            strip_parens=getattr(self.lex, "strip_parens", True),
                            lex=self.lex)

    def _anchors_at(self, text, slot, word):
        """-> bool. Whether `word`, spliced in at `slot`, gives the grade an
        anchor there: the test `grade()`'s `_anchorless` applies, asked of
        the line the writer would hand back."""
        trial = self._splice(text, slot, word)
        if trial is None:
            return False
        anc, label, _ = _SL.resolve(self.lex, trial, slot)
        return bool(anc and label)

    def declared_offer(self, candidates, lines, m, line, slot, group_indices,
                       profile=None, sections=None, limit=None,
                       requested_obligations=None):
        """Filter word suggestions using the exact bound grade operation.

        The replacement is made at its declared locus and mirrored only to
        its actual verbatim class. Unknown at the requested locus never
        advertises a verified offer; unchanged collateral obligations retain
        their explicit unresolved or violated status.
        For a partial menu, requested_obligations names exact (i, j, group)
        identities to answer; other existing failures may remain, but none
        may be introduced. Omission requests every incident pair as before.
        The finite input is a suggestion pool, not an impossibility proof.
        """
        requested = set(group_indices)
        relevant = set(requested)
        ret = m.return_of(line)
        targets = tuple(ret.lines) if ret is not None and ret.verbatim is True else (line,)
        relevant.update(k for ln in targets for k in m.groups_of(ln))
        target_set = set(targets)

        def failures(grade):
            # Exact obligation identity, not failure prose or guessed endpoint
            # independence: a changed head can alter a mosaic end-word score.
            return {(min(v["lines"]), max(v["lines"]), v["group"])
                    for v in grade["violations"]}

        def demanded(obligations):
            return any(k in requested and target_set.intersection((i, j))
                       and (requested_obligations is None or
                            (i, j, k) in requested_obligations)
                       for i, j, k in obligations)

        baseline_bad = baseline_unknown = moot = None
        kept, refused = [], []
        for word in dict.fromkeys(candidates):
            text = self._splice(lines[line - 1], slot, word)
            if text is None:
                refused.append(word)
                continue
            trial = list(lines)
            for ln in targets:
                trial[ln - 1] = text
            # A failed requested relation cannot be rescued by collateral
            # checks. Reject it first, before paying for an unrelated default
            # whole-vocabulary fan. The complete draft and mandate still reach
            # the grader, including every global frame and verbatim target.
            demanded_grade = self.grade(trial, m, profile=profile, sections=sections,
                                        _only_groups=requested,
                                        _verdicts_only=True)
            demanded_unknown = set(map(tuple, demanded_grade.get("refused_obligations", ())))
            if demanded(failures(demanded_grade) | demanded_unknown):
                refused.append(word)
                continue
            # Materialize the original collateral state only if a candidate
            # answers the requested place. Accepted candidates still undergo
            # the same complete relevant-group comparison as before.
            if baseline_bad is None:
                baseline = self.grade(lines, m, profile=profile, sections=sections,
                                      _only_groups=relevant,
                                      _verdicts_only=True)
                baseline_bad = failures(baseline)
                baseline_unknown = set(map(tuple, baseline.get("refused_obligations", ())))
                # An obligation the draft already left undecided and this
                # word was not asked to answer is no regression whether the
                # trial holds it or leaves it undecided: only FAILED moves
                # the verdict below, so `grade` skips the search there.
                moot = {o for o in baseline_unknown if not demanded((o,))}
            graded = self.grade(trial, m, profile=profile, sections=sections,
                                _only_groups=relevant, _verdicts_only=True,
                                _moot=moot)
            bad = failures(graded)
            unknown = set(map(tuple, graded.get("refused_obligations", ())))
            unanswered = demanded(bad | unknown)
            # A per-place menu must answer its requested relation. Existing
            # failures/refusals at another place remain open for their own
            # question; this word must not introduce any new collateral one.
            regressed = bool((bad - baseline_bad) or (unknown - baseline_unknown))
            (refused if unanswered or regressed else kept).append(word)
            if limit is not None and len(kept) >= limit:
                break
        return kept, refused

    def _widening_filter(self, lines, m, line, slot, group_indices, endwords,
                         profile=None):
        """-> `keep(word)` for the whole-lexicon widening at ONE place, or
        None when nothing could be derived and the search skips nothing.

        Every declared relation of every group bound here is asked, against
        each partner whose text stays fixed in every trial draft, what it
        NEEDS from the word at this place (`quality/relation_index.py`). A
        word is dropped only where one of those requirements provably fails,
        so `declared_offer` — which still grades every word kept — would have
        refused it too: the offer is the one a full scan returns, reached
        without grading words that cannot stand in the relation.

        `keep.filtered` / `keep.unfiltered` name the relations that did and
        did not contribute a requirement, so a caller can say which searches
        are indexed and which still scan everything.
        """
        if getattr(self.lex, "pronunciations", ()):
            # A member's reading may come from the declaration, not the
            # dictionary; nothing here reads declarations.
            return None
        from quality import relation_index as RI
        from quality import relations as _RL
        from quality import rhyme_types as _RT
        phon = self._relation_phonology()
        # `score()`'s own conjunctive-band switch for this call: a profile
        # with a zero coda weight turns it off, and RHYME then needs no
        # channel to agree.
        from lyric_harness import channel_profile as _CP
        _prof = _CP(profile)
        conj = self.decl.conjunctive_band and not (
            _prof and _prof.get("weights", {}).get("coda", 1.0) == 0.0)
        _struct = any(getattr(m, "structures", ()) or ())
        if _struct:
            from quality import structures as _ST_mod
        ret = m.return_of(line)
        targets = (set(ret.lines) if ret is not None and ret.verbatim is True
                   else {line})
        slotted = m.slots_declared()
        box = {}

        def stream():
            if "s" not in box:
                box["s"] = _RL.build_stream(lines, phon)
            return box["s"]

        def token_at(li, sl):
            """The stream token a slot binds on 0-based line `li`, resolved
            as `pair_satisfies` resolves it (and the default slot as the
            `line_final_token` locus does)."""
            st = stream()
            if li >= len(st.lines) or not st.lines[li]:
                return None
            if sl is None or _SL.is_default(sl):
                # The END word (fix-list r16): before a closing sung ad-lib.
                from quality.relations import _line_end_token
                e = _line_end_token(st, li)
                return e if e is not None else st.units[st.lines[li][-1]].line_tokens - 1
            t = _SL.token_of(sl)
            if t is not None and t < 0:
                # -1 is the END word (fix-list r16), as `pair_satisfies`
                # resolves it.
                from quality.relations import _resolve_token
                t = _resolve_token(st, li, t)
            return t

        def unit_sets(li, t):
            ids = stream().tokens.get((li, t)) if t is not None else None
            if not ids:
                return None
            return RI.syllable_sets([stream().units[i].syl for i in ids])

        def single(sl):
            return (sl is None or _SL.is_default(sl)
                    or (_SL.token_of(sl) is not None
                        and RI._confined(_SL.as_slot(sl).rule)))

        # THE PLACE ITSELF MUST MAP TO ONE WORD IN EVERY TRIAL: the token the
        # slot binds in the stream is the word the swap replaces.
        own_t = token_at(line - 1, slot)
        own_word = self._incumbent(lines, line, slot) or ""
        own_ids = (stream().tokens.get((line - 1, own_t))
                   if own_t is not None else None)
        own_ok = bool(own_ids) and own_word.isalpha() and (
            stream().units[own_ids[0]].token_text.lower() == own_word.lower())
        tests, filtered, unfiltered = [], [], []
        for k in group_indices:
            wants = _relations_of(m, k)
            # A BARE group is judged at the admit door, and only there, when
            # its schema route is closed and it declares no structure.
            door = (not wants and not self.schema_route_open(m, k)
                    and not (_struct
                             and m.structure_of(k) != _ST_mod.DEFAULT))
            if not wants and not door:
                continue
            sl_c = m.slot_of(k, line) if slotted else None
            for x in m.groups[k]:
                if x == line or x in targets:
                    continue
                if getattr(m.requirement(line, x), "name", "") != "REQUIRE_RHYME":
                    continue
                sl_p = m.slot_of(k, x) if slotted else None
                both_default = ((sl_c is None or _SL.is_default(sl_c))
                                and (sl_p is None or _SL.is_default(sl_p)))
                lo = min(line, x)
                sl_lo = m.slot_of(k, lo) if slotted else None
                position = _SL.position_of(sl_lo or lo)
                pw = self._slot_word(lines, m, k, x, endwords)
                # WHERE EACH SPAN ENDS: the syllable `channel_agreement`
                # compares last, and whether its coda is the word's own.
                coarse_ok = single(sl_c) and single(sl_p)
                w_c = RI.span_end(None if sl_c is None or _SL.is_default(sl_c)
                                  else _SL.as_slot(sl_c).rule)
                w_p = RI.span_end(None if sl_p is None or _SL.is_default(sl_p)
                                  else _SL.as_slot(sl_p).rule)
                if door:
                    alts = (RI.door_requirement(self.decl.admit, conj)
                            if coarse_ok else None)
                    lp = RI.last_syllables(self.lex, pw, w_p) if alts else None
                    if lp is not None:
                        tests.append(("last", (alts, w_c), lp))
                        filtered.append("admit door")
                    else:
                        unfiltered.append("admit door")
                    continue
                for want in wants:
                    try:
                        canon, kind = _RT.resolve_relation(want)
                    except Exception:
                        unfiltered.append(want)
                        continue
                    added = False
                    if kind == "named" and single(sl_c) and single(sl_p):
                        req = RI.type_requirement(canon, position)
                        sp = RI.word_sets(phon, pw) if req else None
                        if req == ():
                            tests.append(("sets", (), None))
                            added = True
                        elif req is not None and sp is not None:
                            tests.append(("sets", req, sp))
                            added = True
                    elif kind == "schema" and own_ok:
                        # The two routes `grade()` takes: the default slots
                        # through `line_pairs_for` over the pair-adapted
                        # schema, a declared slot through `pair_satisfies`
                        # over the registry row itself.
                        route = "default" if both_default else "token"
                        sch = (_RL.declared_pair_schema(
                                   _RL.REGISTRY[canon],
                                   promote=self._promote())
                               if both_default else
                               _RL.declared_token_schema(
                                   _RL.REGISTRY[canon],
                                   promote=self._promote()))
                        cells = RI.schema_requirement(sch, route)
                        sp = unit_sets(x - 1, token_at(x - 1, sl_p))
                        if cells is not None and sp is not None:
                            tests.append(("sets", (cells,), sp))
                            added = True
                    elif kind == "class" and coarse_ok:
                        need = RI.class_requirement(canon, conj)
                        lp = (RI.last_syllables(self.lex, pw, w_p)
                              if need else None)
                        if lp is not None:
                            tests.append(("last", ((need,), w_c), lp))
                            added = True
                    (filtered if added else unfiltered).append(want)
        if not tests:
            return None

        def keep(word):
            sw = None
            for kind, req, p in tests:
                if kind == "sets":
                    if req == ():
                        return False
                    if sw is None:
                        sw = RI.word_sets(phon, word) or ()
                    if sw and not any(RI.meets(alt, sw, p) for alt in req):
                        return False
                else:
                    alts, where = req
                    kw = RI.last_syllables(self.lex, word, where)
                    if kw and not RI.coarse_meets(alts, kw, p, self.decl):
                        return False
            return True
        keep.filtered = tuple(dict.fromkeys(filtered))
        keep.unfiltered = tuple(dict.fromkeys(unfiltered))
        return keep

    def schema_route_open(self, m, group_index):
        """Does ONE GROUP accept a pair through any registry schema?

        THE ONE DEFINITION OF THE GROUP-LEVEL GATE (M-116/M-139), read by
        `grade()` and `brief()` alike: the declaration sits at the default
        door, the group declares no relation of its own, and it declares no
        non-default structure. Every pair's schemas are computed and
        reported regardless; a declared relation or structure narrows the
        REQUIREMENT, not which relations are judged.

        LAZY exactly as `grade()` is -- a mandate declaring no structure
        anywhere never imports `quality.structures`.
        """
        from lyric_harness import admit_is_default as _AID
        if not _AID(self.decl):
            return False
        if (m.relation_of(group_index)
                if hasattr(m, "relation_of") else ""):
            return False
        if not any(getattr(m, "structures", ()) or ()):
            return True
        from quality import structures as _ST_mod
        return m.structure_of(group_index) == _ST_mod.DEFAULT

    def field_declaration(self):
        """The candidate field's own coordinates, as one printable string.

        Doctrine 1: every analysis states its assumptions. Doctrine 58: a
        bare count is a coordinate of a setting nobody wrote down, and the
        counts this loop prints — how many words are offered, how many are
        forbidden, whether a pivot has any joint candidate at all — are all
        coordinates of these two.
        """
        d = self.rdecl.field_depth
        return (f"field_depth={'complete pool' if d is None else d}, "
                f"field_band={self.rdecl.field_band!r}")

    def _word_anchors(self, word):
        key = (word, self._promote())
        hit = self._anchor_cache.get(key)
        if hit is None:
            ancs, last, _ = line_anchors(self.lex, word,
                                         promote=self._promote())
            hit = self._anchor_cache[key] = (ancs, last)
        return hit

    def _field(self, calls, profile=None):
        """-> ordered candidate words for each call word, under the GRADER'S
        OWN PREDICATE.

        THE BRIEF AND THE VERDICT HAVE TO ASK THE SAME QUESTION. A default
        group is satisfied by a pair that stands in ANY relation: an
        admitted coarse relation at its own cut (`admits_decl`, reading
        `decl.admit` and `theta_by_relation`), or any registry schema
        (`relations.whole_vocabulary_pairs` in `grade()`). The field asks
        both of every candidate in the engine's pool: the coarse half on
        `best_score` over every variant of both sides, the schema half at
        the two end tokens (`_end_pair_schemas`, the judgement
        `lyric_harness.screen_pairs` makes). A caller who NARROWS
        `decl.admit` narrows the field with it and shuts the schema half,
        exactly as `schema_route_open` shuts it in `grade()`.

        Measured before the schema half existed (2026-08-26): 15 of 452
        mandated pairs (3.32%) were accepted only by a schema, every one
        scoring below `theta_rhyme` (0.395-0.705), so none was offerable
        from a field pre-cut at the scalar.
        """
        return [self._field_one(w, profile=profile) for w in calls]

    def _field_memo_key(self, key):
        """-> the PROCESS-level key for one `_field_one` answer, or None.

        THE PER-INSTANCE KEY BELOW OMITS THE LEXICON AND THE REST OF THE
        DECLARATION BECAUSE BOTH ARE CONSTANT FOR ONE `Reviser`. A memo that
        outlives the instance (`_FIELD_MEMO`, `MISSING.md` M-217) must carry
        them, or one declaration's field is served to another's caller — the
        substitution doctrine 1 exists for, and the reason M-155's
        `_WVP_MEMO` keys on the phonology's own declaration. Everything the
        answer reads is here: the instance key (word, promotion, depth, band,
        profile, theta, admit), every declared field of `Declaration`
        (`discriminate.declaration_tuple` — the same spelling the feature
        cache uses), and the lexicon's identity (its dictionary file, its
        aside rule, its G2P fallback and that fallback's floor, its reader
        scheme and the process's). A lexicon
        this cannot describe returns None and the process memo is bypassed
        for it — a miss, never a wrong hit.
        """
        dl = self._decl_lex_key()
        return None if dl is None else (key,) + dl

    def _decl_lex_key(self):
        """-> (declaration tuple, lexicon identity), the two coordinates
        every process-level memo on this class must carry (M-217), or None
        when the lexicon cannot be described — a miss, never a wrong hit."""
        try:
            from quality.field_store import declaration_tuple
            from quality.pronunciation import fingerprint
            from lyric_harness import CMUDICT_PATH as _cmudict_path
            import lyric_harness as _LH
            dt = tuple(sorted(declaration_tuple(self.decl).items()))
            lex = self.lex
            fb = getattr(lex, "g2p_fallback", None)
            lk = (type(lex).__name__,
                  getattr(lex, "strip_parens", None),
                  None if fb is None else (type(fb).__name__,
                                           getattr(fb, "min_confidence", None)),
                  str(_cmudict_path),
                  fingerprint(getattr(lex, "pronunciations", ())),
                  # A SupplementedLexicon reads one more file; its digest is a
                  # coordinate of every reading (quality/lexicon_supplement.py).
                  getattr(lex, "supplement_sha256", None),
                  # The reader scheme cuts every line these answers read, on
                  # the supplement's rule; with the process's scheme beside
                  # it, because the shared relation reader (no lexicon) cuts
                  # under that one. A warm worker serves v1 replays and v2
                  # work from one memo.
                  _LH._scheme_of(lex), _LH.resolve_reader_scheme(None))
            return (dt, lk)
        except Exception:
            return None

    def _score_memo_key(self, profile):
        """-> the draft-independent half of a pair-score memo key, or None."""
        dl = self._decl_lex_key()
        return None if dl is None else (self._promote(), profile) + dl

    def _end_pair_schemas(self, a, b):
        """-> frozenset of the registry schemas the words `a` and `b` stand
        in when each ends a line: every schema bindable at two line ends,
        judged by `relations.pair_satisfies` at the two end tokens of the
        screen's own carrier lines -- the judgement `lyric_harness.
        screen_pairs` makes. Schemas that refuse or cannot decide at the
        pair contribute nothing. Memoised per (a, b) for the lexicon."""
        dl = self._decl_lex_key()
        key = (a, b, None if dl is None else dl[1])
        if dl is not None:
            store = _END_PAIR_MEMO
        else:
            store = getattr(self, "_end_pair_cache", None)
            if store is None:
                store = self._end_pair_cache = {}
        hit = store.get(("end-pair",) + key)
        if hit is not None:
            return hit
        from lyric_harness import _SCREEN_CARRIERS, _screen_not_applicable
        from quality import relations as _RL
        phon = getattr(self, "_rel_phon", None)
        if phon is None:
            phon = self._rel_phon = self._relation_phonology()
        na = _screen_not_applicable()
        found = set()
        carriers = [_SCREEN_CARRIERS[0].format(w=a),
                    _SCREEN_CARRIERS[1].format(w=b)]
        try:
            st = _RL.build_stream(carriers, phon)
        except Exception:
            st = None
        if st is not None:
            for nm in sorted(_RL.REGISTRY):
                sch = _RL.REGISTRY[nm]
                if nm in na or sch.normative in ("forbidden", "deprecated"):
                    continue
                try:
                    ans = _RL.pair_satisfies(sch, st, (0, -1), (1, -1))
                except Exception:
                    continue
                if not isinstance(ans, _RL.Refusal) and ans is True:
                    found.add(nm)
        if found:
            # AND THE GRADER'S OWN JUDGE MUST FIND IT AT THAT LINE PAIR
            # (2026-09-24). `pair_satisfies` at two forced end tokens is not
            # the question `grade()` asks: `grade()` reads
            # `relations.whole_vocabulary_pairs`, which judges each schema at
            # its OWN loci. For an `any_token` figure the two disagree --
            # MEASURED: `alliteration` (and `Kalevala alliteration (weak)`)
            # hold of sum/save and can/case at the forced end tokens, but the
            # whole-vocabulary judge pairs no two lines on alliteration at
            # all (not even 'silver sun' / 'silent sea'), so `grade()` never
            # accepts a default group through it. The field offered those
            # words and the verdict refused them: `test_revise.py` §18
            # counted 8 such offers of 639 on the song. A schema now enters
            # the field only when BOTH judges hold it -- a subset of what
            # the grader accepts at the same carrier pair.
            # No handler: `found` is non-empty only when the stream above
            # built, and a failure here is a real one, not a shorter field.
            #
            # ONLY `found` IS ASKED (2026-09-25, `MISSING.md` M-312). The
            # intersection below reads no other schema's verdict and the
            # judge answers each schema on its own, so asking the rest of the
            # registry changed nothing but the cost -- 72% of the sampled
            # time of `test_revise.py` §24, whose field this is.
            wvp = _RL.whole_vocabulary_pairs(carriers, phon,
                                             requested_pairs={(1, 2)},
                                             schemas=found,
                                             bound={(1, 2): (-1, -1)})
            found &= set(wvp.get((1, 2)) or ())
        out = frozenset(found)
        store[("end-pair",) + key] = out
        if store is _END_PAIR_MEMO:
            while len(_END_PAIR_MEMO) > END_PAIR_MEMO_CAP:
                _END_PAIR_MEMO.popitem(last=False)
        return out

    def _offerable(self, a, b, s):
        """Does the word pair (a, b), scored `s` by `best_score`, satisfy a
        default group? The field's own predicate: an admitted coarse
        relation at its cut, or -- when `decl.admit` is the default -- any
        schema at the two line ends (`_end_pair_schemas`)."""
        if s is not None and admits_decl(s, self.decl):
            return True
        from lyric_harness import admit_is_default as _AID
        return bool(_AID(self.decl) and self._end_pair_schemas(a, b))

    def _field_one(self, word, profile=None):
        """-> the complete field of one call word: every candidate in the
        engine's pool standing in any relation the default group accepts,
        in pool order. The coarse half is computed eagerly
        (`_field_split`); the schema half is judged per candidate
        (`_member`). The ranking reads the two halves lazily; this eager
        form is for callers that want the whole population."""
        coarse, pending = self._field_split(word, profile=profile)
        return list(coarse) + [w for w in pending
                               if self._member(word, w, profile=profile)]

    def _member(self, call, w, profile=None):
        """Is `w` in `call`'s field? The field's own predicate, memoised per
        (call, w): in the coarse half, or an admitted coarse relation on
        `best_score`, or -- under the default admit -- any schema at the two
        line ends (`_offerable`)."""
        coarse, pending = self._field_split(call, profile=profile)
        if getattr(self, "_coarse_sets", None) is None:
            self._coarse_sets, self._member_cache = {}, {}
        cs = self._coarse_sets.get((call, profile))
        if cs is None or cs[0] is not coarse:
            if len(self._coarse_sets) > 256:
                self._coarse_sets.clear()
            cs = self._coarse_sets[(call, profile)] = (coarse, set(coarse),
                                                       set(pending))
        if w in cs[1]:
            return True
        if w not in cs[2]:
            return False
        key = (call, w, profile)
        hit = self._member_cache.get(key)
        if hit is not None:
            return hit
        anc_q, w_q = self._word_anchors(call)
        anc_c, w_c = self._word_anchors(w)
        s = (best_score(anc_q, anc_c, self.decl, w_q, w_c, profile=profile)
             if anc_q and anc_c else None)
        out = self._offerable(call, w, s)
        if len(self._member_cache) > 200_000:
            self._member_cache.clear()
        self._member_cache[key] = out
        return out

    def _field_split(self, word, profile=None):
        """-> (coarse, pending): the call's engine pool split into the words
        already known to be in its field (an admitted coarse relation on
        `best_score`, asked of pool words the engine scores >= theta_rhyme)
        and the rest of the pool, whose membership `_member` decides on
        demand. Under a narrowed `decl.admit` or `field_band='scalar'`
        nothing is pending: the schema half is shut.

        THE POOL: the engine's scalar candidates first, then every other
        frequency-listed word sharing a channel a schema could bind at the
        anchor (stressed nucleus, coda, onset) or the spelled ending, in
        frequency order. Pending words are judged lazily, only as far as a
        menu or the ban reaches, and each (call, candidate) answer is
        memoised."""
        rd = self.rdecl
        # `decl.admit` IS PART OF THE KEY since 2026-08-26 (M-139): it is a
        # coordinate of this answer, and a cache keyed without it would serve
        # one door's field to the other's caller (doctrine 1).
        key = ("split", word, self._promote(), rd.field_depth, rd.field_band,
               profile, self.decl.theta_rhyme, frozenset(self.decl.admit))
        hit = self._field_cache.get(key)
        if hit is not None:
            return hit
        # THE PROCESS MEMO (M-217, 2026-09-03). A field is a pure function of
        # (word, declaration, lexicon); a fresh `Reviser` per request would
        # otherwise rebuild every pool. LRU at a derived bound, bypassed by
        # `LYRIC_FIELD_MEMO=0`, with a readable tally.
        mkey = self._field_memo_key(key) if _field_memo_enabled() else None
        if mkey is not None:
            mhit = _FIELD_MEMO.get(mkey)
            if mhit is not None:
                _FIELD_MEMO.move_to_end(mkey)
                _FIELD_MEMO_TALLY["hit"] += 1
                self._field_cache[key] = mhit
                return mhit
            _FIELD_MEMO_TALLY["miss"] += 1
        depth = rd.field_depth
        if depth is None:                 # the COMPLETE pool, not a literal
            depth = len(self.engine.index) + 1
        res = _engine_candidates(self.engine, word, depth)
        rows = res.get("candidates", [])
        # THE CALL WORD IS NOT ITS OWN CANDIDATE, HOWEVER IT IS WRITTEN (the
        # review of bug hunt F18's fix, 2026-11-23). The engine leaves out
        # its query as typed, so a call written with a quote mark on its
        # edge (`blown'`, as a brief hands a partner line's end word over)
        # got the dictionary word `blown` back as a candidate of itself, and
        # the question listed it among the words that call bans. The word as
        # the rhyme judge reads it (`_end_key`) is left out too, under either
        # spelling the dictionary may hold it by. The QUERY is not folded:
        # `singin'` is read as written. For a call with no mark on its edge
        # this is the word the engine already left out.
        own = _end_key(word)
        rows = [c for c in rows
                if c["word"] != own
                and not ("'" in c["word"] and _end_key(c["word"]) == own)]
        if rd.field_band == "scalar":
            coarse = tuple(c["word"] for c in rows
                           if c["score"] >= self.decl.theta_rhyme)
            pending = ()
        elif rd.field_band == "grader":
            from lyric_harness import admit_is_default as _AID
            schemas_open = _AID(self.decl)
            anc_q, w_q = self._word_anchors(word)
            coarse, pending = [], []
            for c in rows:
                cand = c["word"]
                if c["score"] >= self.decl.theta_rhyme:
                    anc_c, w_c = self._word_anchors(cand)
                    sc = best_score(anc_q, anc_c, self.decl, w_q, w_c,
                                    profile=profile)
                    if admits_decl(sc, self.decl):
                        coarse.append(cand)
                        continue
                if schemas_open:
                    pending.append(cand)
            if schemas_open and anc_q:
                # BEYOND THE SCALAR POOL: a word can stand in a registry
                # schema with the call while scoring low on the scalar (a
                # consonance, an alliteration, an eye rhyme). Every indexed
                # word that shares a channel a schema could bind at the
                # anchor -- the stressed nucleus, the coda, the onset -- or
                # the spelled ending is added, in frequency order, after the
                # scalar pool; `_member` decides each lazily.
                seen = set(coarse) | set(pending) | {word.lower(), own}
                keys = set()
                for a in anc_q:
                    if a:
                        keys.add(("n", a[0]["nucleus"]))
                        keys.add(("c", tuple(a[-1]["coda"])))
                        keys.add(("o", tuple(a[0]["onset"])))
                tail = (w_q or word).lower()[-3:]
                extra = []
                for cand, anc_c, rank in self.engine.index:
                    if cand in seen or not anc_c or (
                            "'" in cand and _end_key(cand) == own):
                        continue
                    if (("n", anc_c[0]["nucleus"]) in keys
                            or (("c", tuple(anc_c[-1]["coda"])) in keys
                                and anc_c[-1]["coda"])
                            or (("o", tuple(anc_c[0]["onset"])) in keys
                                and anc_c[0]["onset"])
                            or (len(tail) == 3 and cand.endswith(tail))):
                        extra.append((rank, cand))
                pending.extend(c for _r, c in sorted(extra))
            coarse, pending = tuple(coarse), tuple(pending)
        else:
            # An undeclared value must be loud, not silently one of the two.
            raise ValueError(
                f"ReviseDeclaration.field_band must be 'grader' or 'scalar', "
                f"got {rd.field_band!r}")
        out = (coarse, pending)
        if len(self._field_cache) > 64:
            self._field_cache.clear()
        self._field_cache[key] = out
        if mkey is not None:
            _FIELD_MEMO[mkey] = out
            _FIELD_MEMO.move_to_end(mkey)
            while len(_FIELD_MEMO) > FIELD_MEMO_CAP:
                _FIELD_MEMO.popitem(last=False)
                _FIELD_MEMO_TALLY["evicted"] += 1
        return out

    def _spelled_rimes(self, words):
        """-> {word: `_spelled_rime(word)`} for every word in `words`.

        The same answers, read through the same memo, with the memo's key
        (`_decl_lex_key`, a sort of the whole declaration) built once for the
        batch instead of once per word: a three-call ranking asked it about
        100,000 times on one request (2026-10-15)."""
        dl = self._decl_lex_key() if _rank_memo_enabled() else None
        out = {}
        for word in words:
            if word in out:
                continue
            rk = None if dl is None else (word, dl[1])
            hit = None if rk is None else _RIME_MEMO.get(rk)
            if hit is None:
                hit = self._spelled_rime_compute(word)
                if rk is not None:
                    _RIME_MEMO[rk] = hit
                    while len(_RIME_MEMO) > RIME_MEMO_CAP:
                        _RIME_MEMO.popitem(last=False)
            out[word] = hit
        return out

    def _spelled_rime(self, word):
        """The word's letters from its RHYMING vowel to the end -- the
        spelling the same-spelled-ending ban compares.

        THE ANCHOR is the rhyme judge's own (`lyric_harness.anchor`): the
        latest stressed vowel, primary or secondary. ~~the same anchor rule
        the comparator declares (last primary stress)~~ CORRECTED 2026-11-22
        (bug hunt finding 17): the judge never preferred the primary, so
        `sunlight` was cut at `unlight` while its rhyme with `tight` was
        judged from `light`, and the pair was never asked.

        THE LETTERS come from `quality.letter_sound`, which lines the word's
        letters up with its sounds. ~~`lyric_harness.spelled_rime` counted
        from the end~~ REPLACED the same day: that count was of vowel LETTER
        groups, taken for vowel SOUNDS, so a silent e (`nicely` -> `ely`),
        two sounds in one group (`create` -> `eate`) and a vowel letter
        standing for a consonant (`queen` -> `ueen`) each moved the cut.

        silver/deliver anchor at SIL/LIV and spell 'ilver'/'iver' --
        different, NOT one spelled ending -- where the bare last-group form
        would merge the whole feminine -er space into one banned class, the
        "closing rhyme classes" the owner ruled out. An OOV word falls back
        to the bare form, and a word whose letters do not line up with its
        sounds to the counted form used before.

        A WORD SAID AS ITS LETTERS' NAMES (`tv`, `fbi`, `tvs`) HAS A KEY OF
        ITS OWN: `letter_sound.letters_key`, a mark that holds a space and
        then its letters ('letters fbi'). The owner's decision, 2026-11-27
        ("Never refuse these pairs"): a pair with such a word in it is never
        refused by this ban. Every other key is cut from a spelling, which
        holds no space, so no word shares this one, and every reader of the
        key agrees without being told: the ban, the search that may not
        offer what the ban refuses, and the capacity table's classes. ~~the
        counted form used before~~ (his first answer the same evening): it
        cut `fbi` at `i`, the ending of `hi` and `alibi`. The whole word
        would not do either, in small letters or in capitals: `eu` would
        meet `bleu`, at once or after one fold of letter case. The word's
        FIRST reading decides, as it decides the ending of every other word:
        `ip` and `abs` are said as their letters first and as ordinary words
        second, and no further reading of such a word sets a cut
        (`_spelled_rime_readings` reads `letter_sound.spelled_from`, which
        gives it no ending at any vowel)."""
        # A PURE FUNCTION OF (word, lexicon), asked 2.1 M times per warm fold
        # by `_rank_field` over every candidate of every field (M-217's
        # remainder, lever 3): remembered per lexicon identity for the
        # process. Bypassed with the ranking memo's own switch.
        dl = self._decl_lex_key() if _rank_memo_enabled() else None
        rk = None if dl is None else (word, dl[1])
        if rk is not None:
            hit = _RIME_MEMO.get(rk)
            if hit is not None:
                return hit
        out = self._spelled_rime_compute(word)
        if rk is not None:
            _RIME_MEMO[rk] = out
            while len(_RIME_MEMO) > RIME_MEMO_CAP:
                _RIME_MEMO.popitem(last=False)
        return out

    def _spelled_rime_compute(self, word):
        phones, oov = self.lex.transcribe_word(word)
        if oov or not phones:
            return spelled_rime(word)
        vowels = [p for p in phones if p[-1:].isdigit()]
        if not vowels:
            return spelled_rime(word)
        anchor = None
        for idx in range(len(vowels) - 1, -1, -1):
            if vowels[idx][-1] in "12":
                anchor = idx
                break
        if anchor is None:
            anchor = len(vowels) - 1
        from_end = len(vowels) - anchor
        if _LS.said_as_letters(word, phones):
            return _LS.letters_key(word)
        ending = _LS.spelled_from(word, phones, from_end)
        if ending is None:
            return spelled_rime(word, stress_from_end=from_end)
        return ending

    def _spelled_rime_readings(self, word):
        """-> ((sounds, letters), ...): the ways the word can start a rhyme
        of its own, one for each reading that has a stressed vowel.

        `sounds` is the reading from its latest stressed vowel to the end,
        stress marks dropped; `letters` is the word's spelling from that
        vowel on. The first entry is the first reading, and its letters are
        `_spelled_rime`'s value. The readings are the rhyme judge's own list
        for an end word (`pronunciation_variants`).

        ADDED 2026-11-23, following bug hunt finding 17. `_spelled_rime`
        reads the FIRST reading only. `combat` is COM-bat first, so its
        ending was `ombat`, and cat/combat, which rhymes on com-BAT, was
        never asked. A word stressed two ways has an ending per stress.

        ONLY A STRESSED VOWEL SETS A CUT. A reading with no stressed vowel
        adds nothing here: the bare last syllable would merge every word in
        -er into one banned class, which the owner ruled out (see
        `_spelled_rime`). So a hearing a reader adds at a line's end for a
        word with no stress of its own sets no cut either.

        THE LETTERS ARE ALWAYS CUT ON THE FIRST READING. A further reading
        only says WHICH vowel of the word it stresses; the letters from that
        vowel on are read off the first reading's own line-up, the one
        `_spelled_rime` uses. A further reading is never lined up with the
        letters afresh: that was measured to go wrong on a reading with an r
        left unsounded (`square` came out `e` and met `anywhere` there, 'are'
        against 'ere'). So a reading stressed on the same vowel as the first
        has the first reading's letters, whatever it sounds like.

        WHICH VOWEL: the vowel of the first reading with the same consonants
        before it and as many vowels before it; failing that, the vowel in
        the same place when both readings have as many vowels. The two were
        compared over every dictionary word and never named different vowels
        (72,829 readings both could place). A reading neither can place (a
        word also read as its letters spelled out) adds nothing."""
        dl = self._decl_lex_key() if _rank_memo_enabled() else None
        rk = None if dl is None else (word, dl[1])
        if rk is not None:
            hit = _RIME_READINGS_MEMO.get(rk)
            if hit is not None:
                return hit

        def place(phones):
            """-> (vowel positions, index of the latest stressed one)."""
            vidx = [n for n, ph in enumerate(phones) if ph[-1:].isdigit()]
            return vidx, next((n for n in range(len(vidx) - 1, -1, -1)
                               if phones[vidx[n]][-1] in "12"), None)

        def before(phones, upto):
            """The consonants before a vowel, each vowel as one mark."""
            return tuple("V" if ph[-1:].isdigit() else ph
                         for ph in phones[:upto])

        out = []
        lex = self.lex
        first, oov = lex.transcribe_word(word)
        vidx_f, anchor_f = place(list(first)) if first and not oov else ([], None)
        if anchor_f is not None:
            first = list(first)
            own = self._spelled_rime(word)
            where = {before(first, at): n for n, at in enumerate(vidx_f)}
            cuts = {anchor_f: own}
            variants = (lex.pronunciation_variants(word)
                        if hasattr(lex, "pronunciation_variants")
                        else lex.entries.get(word.lower(), ()))
            for phones in [first] + [list(v) for v in variants]:
                vidx, anchor = place(phones)
                if anchor is None:
                    continue
                n = where.get(before(phones, vidx[anchor]))
                if n is None and len(vidx) == len(vidx_f):
                    n = anchor
                if n is None:
                    continue
                if n not in cuts:
                    cuts[n] = _LS.spelled_from(word, first, len(vidx_f) - n)
                if not cuts[n]:
                    continue
                entry = (tuple(ph.rstrip("012") for ph in phones[vidx[anchor]:]),
                         cuts[n])
                if entry not in out:
                    out.append(entry)
        out = tuple(out)
        if rk is not None:
            _RIME_READINGS_MEMO[rk] = out
            while len(_RIME_READINGS_MEMO) > RIME_MEMO_CAP:
                _RIME_READINGS_MEMO.popitem(last=False)
        return out

    def _same_spelled_ending(self, a, b):
        """-> the spelled ending `a` and `b` share, or None.

        The one statement of "spelled the same from the vowel the rhyme
        starts on", for the ban and for the search that must not offer what
        the ban refuses. Two ways to share an ending:

        1. their `_spelled_rime` keys are equal -- the rule as it stood, so
           every pair caught before 2026-11-23 is caught still;
        2. some reading of each sounds the same from its stressed vowel on
           and is spelled the same from there (`_spelled_rime_readings`),
           AND no two of their readings sound the same there while being
           spelled differently.

        The second is narrower than "any two readings share letters": the
        two readings must be ones that rhyme. Its last clause is the owner's
        standing rule that a word passes if any way of singing it works:
        `defect` and `effect` rhyme stressed on the last syllable ('ect'
        twice) and stressed on the first ('efect' against 'effect'), and the
        second singing is a rhyme the ban has no quarrel with, so the pair
        is left alone, as it was before. Whether the pair is a rhyme at all
        is the caller's question, asked before this one. The answer does not
        depend on which word is given first."""
        return self._same_ending_as(b)(a)

    def _same_ending_as(self, b):
        """-> ask(a, key=None): `_same_spelled_ending(a, b)` for one `b`
        and many `a`.

        The search asks the question of every candidate of a call, and of
        every outranker of every candidate, always with one fixed word. Its
        part is worked out here once; `ask` then costs a memo read and a
        test of `a`'s spelling for almost every word. `key` is `a`'s
        `_spelled_rime`, for a caller that already holds it."""
        rb = self._spelled_rime(b)
        spelled_b = {}
        for sound, letters in self._spelled_rime_readings(b):
            spelled_b.setdefault(sound, set()).add(letters)
        # `a` IS READ READING BY READING ONLY IF ITS SPELLING ALLOWS A SHARED
        # ENDING. An ending is the word's own letters from some vowel on, or
        # its `_spelled_rime` value, so `a` can share one of `b`'s only if it
        # ends in it. Without this test each candidate's readings were lined
        # up to answer None (measured over 90 calls: 334 seconds of search
        # against 94).
        ends = tuple(sorted({letters for theirs in spelled_b.values()
                             for letters in theirs}))
        readings, letters_of = self._spelled_rime_readings, _LS.letters_of

        def ask(a, key=None):
            ra = self._spelled_rime(a) if key is None else key
            if ra and ra == rb:
                return ra
            if not ends:
                return None
            own = a if a.isalpha() and a.islower() else letters_of(a)
            if ra not in ends and not own.endswith(ends):
                return None
            shared = []
            for sound, letters in readings(a):
                theirs = spelled_b.get(sound)
                if theirs is None:
                    continue
                if theirs != {letters}:
                    return None
                shared.append(letters)
            # Two words can share more than one ending (`coordinates` and
            # `subordinates`: 'ordinates' and 'ates'). The longest is named,
            # whichever word is asked first.
            return max(shared, key=lambda x: (len(x), x)) if shared else None
        return ask

    def joint_field(self, calls, exclude=(), profile=None):
        """-> (offered, forbidden). The candidate field that answers EVERY
        call word, with the most PREDICTABLE members forbidden as modal.

        For a single call this is `modal_field` and behaves exactly as it did.
        For a PIVOT — a line in two groups — it is the intersection, and the
        intersection can be EMPTY. That is not a failure of the writer; it is
        the mandate reporting that its own conjunction is unsatisfiable at
        this line, which is a sentence a letter scheme cannot form because it
        cannot put a line in two classes to begin with.

        AN EMPTY INTERSECTION IS A COORDINATE OF `field_depth`, and saying so
        is the whole of doctrine 58. At the old hard-coded depth of 200 this
        song's own pivot — L14/L34, which must answer `does`, `five`,
        `drive`, `of` and `alive` at once — reported the conjunction
        unsatisfiable and told the writer to revise the MANDATE. Six words
        (`love`, `above`, `thereof`, `buzz`, `glove`, `gov`) answer all five
        under the grader's own predicate; they were simply below rank 200 in
        three of the five score-ordered pools. The claim was not wrong about
        the lexicon, it was a claim about a constant.

        WHAT "PREDICTABLE" IS RANKED OVER, WIRED 2026-08-11. Primarily the
        CONDITIONAL, P(partner | call) measured over corpus/song/
        (`quality/frequency.py`'s `eng-song` cell, `scoring=UNSEEN` because a
        freshly drafted line is in no corpus), summed over every call the
        line must answer — the instrument doctrine 9 actually names, not a
        global word count. Measured leave-one-author-out
        (`quality/RESULTS_SONG_FREQUENCY.md`): the six words this ranks
        highest cover 63.2% of what a held-out writer actually reached for,
        against 16.9% for the web list this field used to rank on. The
        conditional is SPARSE (76.1% of end-word types have fewer than 6
        realised partners, `data/sources.tsv`'s row for
        `song_rhymepair_en.tsv`), so a candidate with zero observed count for
        every call falls back to `lex.freq_rank`, a global spoken-register
        list — not a claim that it is unpredictable, only that this table has
        no evidence either way. UNTIL 2026-09-24 that backoff ALSO FILLED THE
        FORBIDDEN HEAD whenever the table knew fewer than `modal_exclusion`
        partners, so the sentence above was true of the ranking and false of
        the ban (`MISSING.md` M-310). SINCE 2026-09-24 THE BACKOFF ORDERS THE
        OFFER ONLY: the head is EVIDENCE-GATED, so no evidence either way
        cannot put a word in it, and a call the table knows fewer than
        `modal_exclusion` partners for gets a shorter head — empty when it
        knows none (`_rank_field_compute`).

        Ties are broken on (frequency rank, position in the first field) and
        never on set iteration order — doctrine 66, a tie broken by iterating
        a set is a result that does not reproduce.
        """
        offered, forbidden, _dropped = self.joint_field_screened(
            calls, exclude=exclude, profile=profile)
        return offered, forbidden

    def empty_head_cause(self, calls, offered, profile=None):
        """-> which of `EMPTY_HEAD_CAUSES` holds for `calls` whose brief came
        back with an EMPTY forbidden list and `offered` as its offer
        (2026-09-24, `MISSING.md` M-310).

        Read off `_rank_field` — the one ranking the head is cut from, and
        memoised, so on the brief's own path it is a memo hit — in the
        order `EMPTY_HEAD_CAUSES` states. Ask it only of an empty brief
        list: DECLARED_RELATION means the RANKING's head was not empty,
        which is the one state in which the brief's list can still be."""
        _rest, forbidden, fields = self._rank_field(list(calls),
                                                    profile=profile)
        if forbidden:
            return "DECLARED_RELATION"
        if not fields or not fields[0] or not offered:
            return "NO_ANSWER"
        if self.rdecl.modal_exclusion <= 0:
            return "DECLARED_ZERO"
        return "UNEVIDENCED"

    def modal_head(self, call_word, profile=None):
        """-> the FORBIDDEN head of one call word's field and nothing else —
        the two tiers (`joint_field`'s own composition) with no offer built.

        THE GRADER'S ACCESSOR (M-185, 2026-09-01). `grade()`'s MODAL_RHYME
        check needs only the head; it used to take it off `modal_field`,
        which also builds the OFFER, and the offer now screens each of its
        words by asking for THAT word's head — a recursion the grader has no
        use for and would pay on every satisfied pair. Same ranking, same
        two tiers, same answer as `modal_field(...)[1]`; `test_revise.py`
        pins the identity.
        """
        _, forbidden, _ = self._rank_field([call_word], profile=profile)
        return forbidden

    def modal_head_evidenced(self, call_word, profile=None):
        """-> tier 2 of `modal_head` alone: the evidence-gated head, without
        the same-spelled class, computed from the song table's own partners
        instead of from the whole field.

        WHY IT EXISTS (2026-09-30). `earned_pair_ban` asks every mandated
        pair for both words' heads, and `modal_head` builds each word's
        COMPLETE field to answer — a scan of the whole candidate pool, then a
        sort of every member. MEASURED on a 104-line draft with 141 mandated
        pairs: 69% of a 14-minute grade, and the connector kills a grade at
        600 s, so no song that long could be graded at all. The head never
        needs the pool: since M-310 a word enters it only when the song
        table has seen it answer the call (`cond > 0`), and the ranking's
        primary key is that count. So the candidates are the table's own
        partners — tens, not tens of thousands — and each is asked the
        field's own membership question directly.

        THE SAME ANSWER, NOT AN APPROXIMATION. Membership is the predicate
        `_field_split` and `_member` apply, asked of one word: in the engine
        pool (scored at `theta_rhyme - 0.15`, the cut `candidates` keeps),
        coarse when an admitted relation holds on `best_score`, otherwise
        pending when the schema half is open, or pending as a channel-sharing
        extra; a pending word is a member when `_offerable` says so. The
        order is the ranking's: count, then frequency rank (unique per word,
        so the pool-order tiebreak never decides). The same-spelled class is
        left out because the one caller answers it first, by spelling
        (tier 1), and a partner sharing the call's spelled rime never
        reaches this question. A declared `field_depth` cuts the pool by
        rank, which only the full scan can apply, so that case asks
        `modal_head` itself. `test_homeoteleuton.py` pins the identity
        against `modal_head` word for word.
        """
        rd = self.rdecl
        same_as_call = self._same_ending_as(call_word)
        if rd.field_depth is not None:
            return [w for w in self.modal_head(call_word, profile=profile)
                    if not same_as_call(w)]
        cache = getattr(self, "_evidenced_head_cache", None)
        if cache is None:
            cache = self._evidenced_head_cache = {}
        key = (call_word, profile, self._promote(), rd.field_band,
               rd.modal_exclusion, self.decl.theta_rhyme,
               frozenset(self.decl.admit))
        hit = cache.get(key)
        if hit is not None:
            return list(hit)
        from lyric_harness import (admit_is_default as _AID, anchor as _anc,
                                   score as _score, syllabify as _syl)
        cond = collections.Counter()
        # THE CALL WORD AS THE RHYME JUDGE READS IT (`_end_key`), wherever the
        # search looks it up as text: this table's key here, the same table
        # in `_rank_field_compute`, and the comparisons in `_widen_pool`,
        # `_offer_reopens` and `_field_split`. ~~`call_word.lower()`~~
        # REPLACED 2026-11-23 (the review of bug hunt F18's fix): a brief
        # hands the search a partner line's end word as written, so a closing
        # quote mark on it found no row here and the search stopped leaving
        # out the banned partners, while `earned_pair_ban` (which folds)
        # still banned them. `call_low` below is left as it was: the call
        # word itself is also left out by its spelled ending, so no result
        # depends on it.
        cond.update(FREQ.LAYER.conditional(
            "eng-song", _end_key(call_word), scoring=FREQ.UNSEEN))
        index = getattr(self, "_engine_word_index", None)
        if index is None:
            index = self._engine_word_index = {}
            for word, anc, rank in self.engine.index:
                index.setdefault(word, anc)
        theta = self.decl.theta_rhyme
        # The engine's own reading of the query (`CandidateEngine.candidates`)
        phones, words, _oov = self.lex.transcribe(call_word)
        anc_e = _anc(_syl(phones))
        query_word = words[-1].lower() if words else ""
        anc_q, w_q = self._word_anchors(call_word)
        band = rd.field_band
        if band not in ("grader", "scalar"):
            raise ValueError(
                f"ReviseDeclaration.field_band must be 'grader' or 'scalar', "
                f"got {band!r}")
        schemas_open = band == "grader" and _AID(self.decl)
        keys = set()
        if schemas_open and anc_q:
            for a in anc_q:
                if a:
                    keys.add(("n", a[0]["nucleus"]))
                    keys.add(("c", tuple(a[-1]["coda"])))
                    keys.add(("o", tuple(a[0]["onset"])))
        tail = (w_q or call_word).lower()[-3:]
        call_low = call_word.lower()

        def standing(w):
            """-> 'coarse', 'pending', or None (not in the field's pool)."""
            anc_c = index.get(w)
            if anc_c is None or w == call_low:
                return None
            if anc_e and w != query_word:
                total = _score(anc_e, anc_c, self.decl, query_word, w)["total"]
                if total >= theta - 0.15:
                    if band == "scalar":
                        return "coarse" if total >= theta else None
                    if total >= theta:
                        anc_w, w_w = self._word_anchors(w)
                        sc = best_score(anc_q, anc_w, self.decl, w_q, w_w,
                                        profile=profile)
                        if admits_decl(sc, self.decl):
                            return "coarse"
                    return "pending" if schemas_open else None
            if schemas_open and anc_q and (
                    ("n", anc_c[0]["nucleus"]) in keys
                    or (("c", tuple(anc_c[-1]["coda"])) in keys
                        and anc_c[-1]["coda"])
                    or (("o", tuple(anc_c[0]["onset"])) in keys
                        and anc_c[0]["onset"])
                    or (len(tail) == 3 and w.endswith(tail))):
                return "pending"
            return None

        def member(w, where):
            if where == "coarse":
                return True
            anc_w, w_w = self._word_anchors(w)
            s = (best_score(anc_q, anc_w, self.decl, w_q, w_w,
                            profile=profile)
                 if anc_q and anc_w else None)
            return self._offerable(call_word, w, s)

        where = {w: standing(w) for w, n in cond.items() if n > 0}
        ranked = sorted((w for w, at in where.items() if at),
                        key=lambda w: (-cond[w],
                                       self.lex.freq_rank.get(w, 10 ** 9), w))
        head = []
        for w in ranked:
            if len(head) >= rd.modal_exclusion:
                break
            if same_as_call(w):
                continue
            if member(w, where[w]):
                head.append(w)
        cache[key] = tuple(head)
        return head

    def _rank_field(self, calls, profile=None):
        """-> (rest_ranked, forbidden, fields): the two-tier ranking over the
        conjunction of `calls`' fields, with the ban applied and NO offer
        chosen. The one ranking `joint_field_screened` and `modal_head`
        share (doctrine 1)."""
        # THE RANKING MEMO (M-217's remainder, lever 3). The fields hit
        # since M-217; RANKING them — the conditional table, the frequency
        # rank, `_spelled_rime` over every candidate — was recomputed on
        # every call. A ranking is a pure function of the calls, the
        # profile, this instance's field coordinates and the ban width,
        # under one declaration and lexicon; remembered on that key, the
        # lists handed back as copies so a caller's edit poisons nothing.
        rd = self.rdecl
        mk = None
        if _rank_memo_enabled():
            dl = self._decl_lex_key()
            if dl is not None:
                mk = ((tuple(calls), profile, self._promote(), rd.field_depth,
                       rd.field_band, self.decl.theta_rhyme,
                       frozenset(self.decl.admit), rd.modal_exclusion) + dl)
                hit = _RANK_MEMO.get(mk)
                if hit is not None:
                    _RANK_MEMO.move_to_end(mk)
                    _RANK_MEMO_TALLY["hit"] += 1
                    return list(hit[0]), list(hit[1]), [list(f) for f in hit[2]]
                _RANK_MEMO_TALLY["miss"] += 1
        res = self._rank_field_compute(calls, profile=profile)
        if mk is not None:
            _RANK_MEMO[mk] = (tuple(res[0]), tuple(res[1]),
                              tuple(tuple(f) for f in res[2]))
            while len(_RANK_MEMO) > RANK_MEMO_CAP:
                _RANK_MEMO.popitem(last=False)
                _RANK_MEMO_TALLY["evicted"] += 1
        return res

    def _rank_field_compute(self, calls, profile=None):
        # THE FIELDS, READ LAZILY. Each call's field is its coarse half plus
        # the pending words `_member` admits; the ranking walks candidates
        # in rank order and asks `_member` only where the answer decides the
        # HEAD, so the schema half is judged for the words that can change
        # the ban, and the offer asks it for the words it actually scans.
        # The head is exactly the head of the complete field.
        splits = [self._field_split(c, profile=profile) for c in calls]
        fields = [list(co) + list(pe) for co, pe in splits]
        if not fields or not fields[0]:
            return [], [], fields
        common = set(fields[0])
        for f in fields[1:]:
            common &= set(f)
        coarse_all = set(splits[0][0])
        for co, _pe in splits[1:]:
            coarse_all &= set(co)

        def member(w):
            return w in coarse_all or all(
                self._member(c, w, profile=profile) for c in calls)
        order = {w: i for i, w in enumerate(fields[0])}
        cond = collections.Counter()
        for call in calls:
            cond.update(FREQ.LAYER.conditional(
                "eng-song", _end_key(call), scoring=FREQ.UNSEEN))
        ranked = sorted(common,
                        key=lambda w: (-cond.get(w, 0),
                                       self.lex.freq_rank.get(w, 10 ** 9),
                                       order.get(w, 10 ** 9), w))
        # THE TWO-TIER BAN (owner's rule, 2026-08-18). Tier 1: HOMEOTELEUTON
        # — a candidate whose SPELLED RIME equals any call word's
        # (`lyric_harness.spelled_rime`) was found by pattern-matching the
        # ending. Ranked beneath everything and
        # banned whatever the corpus says. Tier 2: ~~the top
        # `modal_exclusion` most-predictable of the DIFFERENTLY-SPELLED
        # remainder~~ AT MOST `modal_exclusion` of the DIFFERENTLY-SPELLED
        # remainder, the most-predictable of those the song table has seen
        # answer a call (2026-09-24, M-310; the gate is below). Before the
        # split, the class words and the frequency
        # words competed for the same k slots — 'hair' spent two of six on
        # air/fair, and 'prayer' (rank 7) walked through the gap; a reviser
        # iterating candidates until the checker passed landed on rank 7
        # EVERY time. The tiers close the gap from both sides, and the
        # OFFERS below are built from what survives both, ~~so the menu and
        # the verdict cannot disagree~~ — STRUCK 2026-09-01 (M-185): they
        # disagreed in the OTHER direction, the call sitting in the offered
        # word's own head, and `joint_field_screened` closes that side.
        # ~~`rimes[w] in call_rimes`, first readings only~~ REPLACED
        # 2026-11-23 with the ban's own question (`_same_spelled_ending`),
        # so a word stressed two ways is not offered where the ban would
        # refuse it. The first-reading keys still answer first, in one
        # batch; only the words they leave are asked reading by reading.
        call_rimes = {self._spelled_rime(c) for c in calls}
        rimes = self._spelled_rimes(ranked)
        asks = [self._same_ending_as(c) for c in calls]
        same = {w for w in ranked
                if rimes[w] in call_rimes
                or any(ask(w, rimes[w]) for ask in asks)}
        homeo = [w for w in ranked if w in same and member(w)]
        rest_ranked = [w for w in ranked if w not in same]
        k = self.rdecl.modal_exclusion
        # The head: the first k MEMBERS of the remainder in rank order.
        # -- AND, SINCE 2026-09-24, ONLY MEMBERS THE CONDITIONAL RANKED
        # (`MISSING.md` M-310), so "first k" is now "at most k".
        # Words after the head stay in `rest` unjudged; the offer screen
        # asks `_member` of the ones it reaches.
        #
        # EVIDENCE-GATED, 2026-09-24: a word enters the head only when
        # `cond[w] > 0`, the ranking's own primary key, so the
        # song corpus has seen `w` realised as a rhyme partner of (one of)
        # the calls. Past the last such word the order is the BACKOFF
        # (`lex.freq_rank`), and the backoff has no evidence either way
        # (`joint_field`'s docstring has said so since 2026-08-11); filling
        # the head from it banned `it`, `is`, `in`, `this` as the "most
        # predictable answers" to `thing` over the unbanned `anything`, and
        # MODAL_RHYME asserted it (`test_revise.py` §22). A thin table now
        # yields a SHORT head, possibly an empty one — cannot-tell is not
        # modal (doctrine 20/28), and doctrine 9 names the rhyme a writer
        # reaches for, which only the table measures. `k` stays the CEILING
        # and nothing replaces it. Tier 1 is untouched: it bans by spelling
        # and never read the table. Zero-evidence words stay in `rest`, in
        # the order they always had, for the offer.
        head, cut = [], 0
        for n, w in enumerate(rest_ranked):
            if len(head) >= k or cond.get(w, 0) <= 0:
                break
            cut = n + 1
            if member(w):
                head.append(w)
        forbidden = homeo + head
        return rest_ranked[cut:], forbidden, fields

    def schema_screen(self, offered, calls, schema_name):
        """-> (kept, refused): the offer, judged by the SCHEMA the verdict
        will judge it by (`MISSING.md` M-204).

        THE DEFECT THIS CLOSES. `joint_field_screened` reads the SCALAR band
        and the coarse admit set; `grade()` judges a group carrying a
        `schema:` relation through `relations.pair_satisfies`. Two judges,
        one list, and the brief hands the list over under a heading that
        promises it answers the group. MEASURED on seed 1067 group B
        (`late`, `schema:semirhyme`): the offer held 24 words and
        `pair_satisfies` accepts **0 of the 24** — every one a flush
        monosyllable where `require_b` demands the overhang. The words that
        DO work (`lately`, `greatly`, `stately`) are absent, and the scalar
        ranks them BELOW the useless ones because
        `trailing_syllable_penalty` docks exactly the overhang the schema
        requires. Not merely different instruments: on that schema, opposed.

        WHY THIS AND NOT A WARNING. The entry's second draft proposed to
        DISCLOSE the mismatch — name the schema, warn the list came from
        another door — and the owner refused it: *"you are compensating for
        the shortcomings of the program, which is rowing against our north
        star."* Better warning text makes the WRITER route around a loop
        that is not doing its job. So the offer is CORRECTED instead.

        AND IT REPAIRS THE DISPATCH IN THE SAME MOVE. `joint_conflict` fires
        on an EMPTY offer, which is why a field of 24 unusable words kept
        tier 2 shut (M-204's own second half). Screened, that field is empty
        BECAUSE nothing in it can pass — so "did we find any words" becomes
        "can any word we found pass", which is the question the trigger
        should always have asked. One repair, both halves.

        COST, MEASURED: 25.6 ms per candidate, 0.62 s over a 24-word field.
        Paid once per briefed line, against a brief that already costs
        seconds. TWO COUNTS, NEVER SUMMED (doctrine 79): what survives, and
        what the schema refused — the second is not "no rhyme exists", it is
        "the band admitted these and the declared relation does not".
        """
        if not offered or not schema_name or not calls:
            return list(offered), []
        try:
            from quality import relations as _RL
        except Exception:
            return list(offered), []
        name = schema_name.split(":", 1)[1] if ":" in schema_name \
            else schema_name
        sch = getattr(_RL, "REGISTRY", {}).get(name)
        if sch is None:
            # AN UNKNOWN SCHEMA NARROWS NOTHING. A screen that cannot read
            # its own declaration must not silently empty the offer — that
            # would read as "the lexicon has no answer" (doctrine 20).
            return list(offered), []
        # The DECLARED row, as `grade()` judges it at a declared token: the
        # offered word ends its carrier line, so it gets the promoted final
        # where the declaration promotes (`MISSING.md` M-319).
        sch = _RL.declared_token_schema(sch, promote=self._promote())
        lex = _relation_phonology()
        kept, refused = [], []
        for w in offered:
            ok = True
            for c in calls:
                if not c:
                    continue
                try:
                    # ONE FRAME FOR THE TWO CARRIER LINES (`MISSING.md`
                    # M-257, round 24). Without it a `frame="stanza"`
                    # schema — `analysed rhyme` above all — REFUSED every
                    # word for want of the capability, and a refusal read
                    # here as `got is not True` emptied the offer: forty-
                    # three kitchen runs were told "nothing in the lexicon
                    # answers" a place the grade judges and accepts. The
                    # grade's own stream frames the draft from its declared
                    # sections; the pair route judges at the two declared
                    # tokens and never quantifies the figure over the frame,
                    # so the frame here is the capability gate and nothing
                    # else (M-39(b) is about a figure quantified over a
                    # frame nobody declared, which this route does not run).
                    pair = ["the %s one" % c, "it was %s" % w]
                    st = _RL.build_stream(pair, lex,
                                          declaration={"language": "eng"},
                                          stanzas=False)
                    # STANDING RULE 5, as `grade()` judges the same pair: a
                    # None the two words' readings leave is asked again under
                    # each whole reading, paired within one accent.
                    build = _RL.cached_builder(
                        lambda ph, pair=pair: _RL.build_stream(
                            pair, ph, declaration={"language": "eng"},
                            stanzas=False))
                    got, _ = _RL.pair_satisfies_any(sch, st, (0, 1), (1, -1),
                                                    build)
                except Exception:
                    got = False         # unknown cannot be a verified offer
                if isinstance(got, _RL.Refusal):
                    # CANNOT TELL IS NOT A NO (doctrine 20): a capability
                    # this probe still lacks leaves the word in the offer
                    # rather than striking it as refused by the relation.
                    got = False
                if got is not True:
                    ok = False
                    break
            (kept if ok else refused).append(w)
        return kept, refused

    @staticmethod
    def schema_refuses_rhyme_band(schema_name):
        """-> True when the named `schema:` relation cannot be answered by
        ANY word of the call's rhyme band, by construction (M-257).

        A rhyme band is the words whose nucleus AND coda agree with the
        call's. A schema whose channel rule DIFFERs on the nucleus or the
        coda (`analysed rhyme`: nucleus AGREE, coda DIFFER; `pararhyme`:
        the vowel differs) therefore refuses every member of that band —
        `schema_screen` is then correct and the offer is empty for a reason
        that is neither the ban nor the lexicon. Read off the schema
        object; an unknown or unreadable schema answers False.
        """
        try:
            from quality import relations as _RL
        except Exception:
            return False
        name = schema_name.split(":", 1)[1] if ":" in schema_name \
            else schema_name
        sch = getattr(_RL, "REGISTRY", {}).get(name)
        if sch is None:
            return False
        return any(getattr(r, "channel", "") in ("nucleus", "coda")
                   and getattr(getattr(r, "predicate", None), "name", "")
                   == "DIFFER"
                   for r in getattr(sch, "channels", ()) or ())

    def _widen_pool(self, call, profile=None):
        """-> the VOWEL BAND of `call`: every lexicon word whose anchor
        syllable carries the call's anchor NUCLEUS, in the lexicon's own
        frequency order — read off the engine's index, never scored
        (M-257). Memoised on this instance beside the field.

        NOT THE COMPARATOR'S POOL BELOW THETA. That pool is ordered by the
        scalar, and the scalar ranks a near vowel with a matching coda
        (`you`, `to`, `blue` against `sea`) above the exact vowel with a
        different coda (`seem`, `need` — index ~6,200 of 10,298 on the
        round-24 probe), so a bounded scan from its head never reaches the
        words this door exists to offer. The nucleus is the one channel the
        DIFFER-coda relation agrees on, so it is the band.
        """
        key = ("widen", call, self._promote(), profile)
        hit = self._field_cache.get(key)
        if hit is not None:
            return hit
        try:
            ancs, _last = self._word_anchors(call)
            nuc = ancs[0][0]["nucleus"] if ancs and ancs[0] else None
        except Exception:
            nuc = None
        out = []
        if nuc:
            call_l = _end_key(call)
            rows = []
            for word, anc, rank in self.engine.index:
                # The call word is left out under either spelling the
                # dictionary holds it by, as `_field_split` leaves it out
                # (R2's read of the fold, 2026-11-23). ~~`word == call_l`
                # alone~~: `call_l` has lost its edge marks, so a word the
                # dictionary spells with an apostrophe in front (`'round`)
                # no longer equalled itself here and came back as its own
                # offer.
                if not anc or word == call_l or (
                        "'" in word and _end_key(word) == call_l):
                    continue
                if anc[0].get("nucleus") == nuc:
                    rows.append((rank, word))
            rows.sort()
            out = [w for _, w in rows]
        self._field_cache[key] = out
        return out

    def schema_widened_field(self, calls, schema_names, exclude=(),
                             profile=None):
        """-> the offer for a place whose declared relation refuses the
        rhyme band by construction (`schema_refuses_rhyme_band`): the words
        that share the call's VOWEL BAND, in the comparator's own order,
        screened by every `schema:` relation bound at the place (M-257).

        WHY A SEPARATE DOOR AND NOT A WIDER `_field`. The field is doctrine
        9's population — the words that RHYME with the calls, ranked by how
        predictable they are, with the head forbidden. A word that shares
        only the vowel is not in that population and no modal ban applies
        to it: `grade()` files MODAL_RHYME on a rhyming pair, and these do
        not rhyme. So this offer carries no ban and no `dropped`; it is
        judged by the relation's own judge and nothing else, which is the
        one promise an offered word makes (M-204).

        MEASURED, round 24 (2026-09-07): the call `sea` under
        `schema:analysed rhyme` — 0 offered from the rhyme band on every one
        of forty-three kitchen runs; from this door `seem`, `dream`, `need`,
        `seat` and their kin, every one accepted by `pair_satisfies` and by
        `grade()` on the round's own draft.
        """
        if not calls or not schema_names:
            return []
        drop = {w.lower() for w in exclude if w}
        pools = [self._widen_pool(c, profile=profile) for c in calls if c]
        if not pools or not pools[0]:
            return []
        common = set(pools[0])
        for pl in pools[1:]:
            common &= set(pl)
        ranked = [w for w in pools[0] if w in common and w not in drop
                  and (len(w) >= 2 or w in ("a", "i"))]
        offered = ranked
        for name in schema_names:
            if not offered:
                break
            offered, _ = self.schema_screen(offered, list(calls), name)
        return offered[:self.rdecl.offered]

    def joint_field_screened(self, calls, exclude=(), profile=None):
        """-> (offered, forbidden, dropped): `joint_field` with its third
        count exposed — the words the offer PASSED OVER because taking them
        would re-open the line (M-185).

        THE MENU AND THE VERDICT DISAGREED, and the sentence above this
        function said they could not. The MODAL_RHYME note `grade()` files
        is SYMMETRIC — `wj in head(wi) OR wi in head(wj)` — while the offer
        was screened in ONE direction only, the head of the CALLS' field.
        MEASURED on the 2026-09-01 audit's probe: every one of the first
        six words offered for the call `door` (lenore, bore, gore, yore,
        implore, wore) has `door` in ITS OWN head, so taking any of them
        filed MODAL_RHYME, the loop pursued it (`MANDATORY_PURSUE`), and the
        line the writer had just fixed re-opened at exit 3. `_offer_reopens`
        asks the other direction of each candidate before it is offered;
        the words it drops are counted and returned, never folded into the
        offer or the head (doctrine 79).
        """
        rest_ranked, forbidden, fields = self._rank_field(calls,
                                                          profile=profile)
        if not fields or not fields[0]:
            return [], [], []
        drop = set(forbidden) | {w.lower() for w in exclude if w}
        # RHYMES BEFORE NEAR RELATIONS, in the OFFER only. The ranking is
        # doctrine 9's (partner count given the calls, then frequency) and
        # it decides the HEAD; the head is untouched here. But once the
        # screen below removes the observed partners of a common call — for
        # `door` every one of them has `door` in its own head — the ranking's
        # tail is the menu, and the tail of a zero-evidence tier ordered by
        # global frequency is `i, on, was, are`: function words the widened
        # admit door (M-59; priced at M-138) types as ASSONANCE or CONSONANCE.
        # A menu headed by them is a menu no writer can use. So every
        # candidate is first TYPED by the relation SET it stands in with
        # every call (`best_score(...)["relations"]`, the object `grade()`
        # reads): a word whose set holds a rhyme relation with every call is
        # screened and offered first in its doctrine-9 order; then the other
        # words in every call's coarse half; then words that reach a call
        # only through another reading or a registry schema. A partition, not a
        # re-ranking: within each part the order is what it always was.
        anc_calls = [self._word_anchors(c) for c in calls]
        coarse_all = None
        for c in calls:
            co = set(self._field_split(c, profile=profile)[0])
            coarse_all = co if coarse_all is None else coarse_all & co
        rhymes, nears, schema_only = [], [], []
        for w in rest_ranked:
            if w in drop:
                continue
            # single letters are lexicon artifacts, not words a writer can use
            if len(w) < 2 and w not in ("a", "i"):
                continue
            if w not in coarse_all:
                # Not in every call's coarse half: in the field only through
                # another reading or a schema, which `_member` decides when
                # the menu reaches it (never for the whole pool).
                schema_only.append(w)
                continue
            anc_w, lab_w = self._word_anchors(w)
            if all(best_score(anc_c, anc_w, self.decl, lab_c, lab_w,
                              profile=profile)["relations"] & RHYME_RELATIONS
                   for anc_c, lab_c in anc_calls):
                rhymes.append(w)
            else:
                nears.append(w)
        # THE SCREEN looks through every candidate of each part and stops
        # only when the menu is full. `dropped` is the RHYME-typed words the
        # screen refused — the count that says whether this call can be
        # rhymed cleanly at all.
        rest, dropped = [], []
        for w in rhymes:
            if len(rest) >= self.rdecl.offered:
                break
            if self._offer_reopens(w, calls, fields, profile=profile):
                dropped.append(w)
                continue
            rest.append(w)
        for part in (nears, schema_only):
            for w in part:
                if len(rest) >= self.rdecl.offered:
                    break
                if part is schema_only and not all(
                        self._member(c, w, profile=profile) for c in calls):
                    continue
                if self._offer_reopens(w, calls, fields, profile=profile):
                    continue
                rest.append(w)
        return rest, forbidden, dropped


    def _offer_reopens(self, w, calls, fields, profile=None):
        """Would taking `w` file MODAL_RHYME against one of `calls` from
        `w`'s OWN side — is some call in `w`'s head? (M-185)

        EXACT WOULD COST A LEXICON PASS PER OFFERED WORD. `modal_head(w)`
        scores every entry against `w` (`engine.candidates`, ~2.7 s cold,
        43,250 `score` calls — profiled 2026-09-01), and a 25-line drawn
        plan briefs ~15 lines × 12 offers per round with a 64-entry field
        cache, so the exact form is minutes per brief. This answers the
        same question CONSERVATIVELY: `w`'s head is the top
        `modal_exclusion` of its band-passing, differently-spelled field
        ranked by (partner count given `w`, frequency rank), so a call `c`
        is OUTSIDE it exactly when at least `modal_exclusion` words outrank
        `c` there. Outrankers are counted only where they can be proven —
        `w`'s observed partners and the call's own family (both already in
        hand), each scored against `w` by the grader's own predicate — so
        every counted outranker is real, the count can only be LOW, and a
        low count DROPS the word. A dropped word was therefore never
        offered wrongly; a kept word has `modal_exclusion` proven
        outrankers and cannot be in the head. The words this cannot see
        (a rhyme of `w` outside the call's family and unobserved beside it)
        cost offers, never verdicts. Ties at the frequency floor (both
        words absent from the list) are not counted as outrankers for the
        same reason — `joint_field`'s tie-break there is field order,
        which this does not rebuild.

        AND ONE CASE IS EXACT (2026-09-24): the head is EVIDENCE-GATED —
        only partners the song table has seen answer `w` can be in it — so
        a call with no count beside `w` is outside `w`'s head by
        construction and is never counted against the word. Where the
        call HAS a count every outranker needs at least that count, so the
        outranker argument above is unchanged.
        """
        k = self.rdecl.modal_exclusion
        if k <= 0:
            return False
        anc_w, lab_w = self._word_anchors(w)
        same_as_w = None
        cond_w = FREQ.LAYER.conditional("eng-song", w.lower(),
                                        scoring=FREQ.UNSEEN)
        for c, cfield in zip(calls, fields):
            c = _end_key(c)
            cond_c = cond_w.get(c, 0)
            if cond_c <= 0:
                # EVIDENCE-GATED HEAD (2026-09-24, `_rank_field_compute`):
                # `w`'s head holds only words the table has seen answer
                # `w`, so a call it has not seen there is outside that
                # head EXACTLY — no outrankers to count, nothing reopens.
                continue
            fr_c = self.lex.freq_rank.get(c, 10 ** 9)
            pool = set(cond_w) | set(cfield)
            pool.discard(c)
            pool.discard(w)
            outrank = 0
            later = []
            for x in sorted(pool):
                cx = cond_w.get(x, 0)
                fx = self.lex.freq_rank.get(x, 10 ** 9)
                if not (cx > cond_c or (cx == cond_c and fx < fr_c)):
                    continue
                if len(x) < 2 and x not in ("a", "i"):
                    continue
                if same_as_w is None:
                    same_as_w = self._same_ending_as(w)
                if same_as_w(x):
                    continue                    # homeo: ranked beneath the head
                anc_x, lab_x = self._word_anchors(x)
                if not anc_x:
                    continue
                sc = best_score(anc_w, anc_x, self.decl, lab_w, lab_x,
                                profile=profile)
                if admits_decl(sc, self.decl):
                    outrank += 1
                    if outrank >= k:
                        break
                else:
                    later.append(x)
            # The schema half of the same predicate (`_offerable`), asked
            # only when the coarse outrankers did not already reach k.
            for x in later:
                if outrank >= k:
                    break
                if self._offerable(w, x, None):
                    outrank += 1
            if outrank < k:
                return True
        return False

    def modal_field(self, call_word, exclude=(), profile=None):
        """-> (offered, forbidden). The forbidden set is the MOST PREDICTABLE
        band-passing candidates — what a writer is most likely to reach for
        GIVEN this call word, not merely the commonest words in English.

        The population it is the head of is `_field_one`'s — the words the
        GRADER would accept, over the COMPLETE pool. Both halves of that are
        load-bearing and both were wrong: ranked over the scalar-only pool at
        depth 200, `ones` had five of its six forbidden words outside its own
        field, so the exclusion was spent on words nobody could take.

        WHAT THE RANKING IS OVER, said out loud because it decides which way
        this pushes, and WIRED 2026-08-11 to answer doctrine 9 properly.
        Primarily the CONDITIONAL, P(partner | call) measured over
        corpus/song/ (`quality/frequency.py`'s `eng-song` cell): `night`'s
        realised partners are `light`, `sight`, `right`, `bright` — not
        `that`, `not`, `at`, `but`, which is where any global unigram rank
        spends the head of a rhyme field, because the head of any unigram
        list is function words. A call word the table has no data for falls
        back to `lex.freq_rank`, now `data/opensubtitles_en_50k.tsv` — a
        spoken-register global rank that replaced the 2006 web crawl this
        used to read (`software` was rank 151, `weep` was absent entirely).
        Until 2026-09-24 that backoff also filled the FORBIDDEN head — which
        is how `thing`'s head came to hold `it`/`is`/`in`/`this`, the very
        failure the paragraph above describes (`MISSING.md` M-310). Since
        2026-09-24 it orders the OFFER only, and the head holds the table's
        own evidence and nothing else (`_rank_field_compute`), so the first
        sentence of this docstring is true of the forbidden set again.
        `quality/RESULTS_SONG_FREQUENCY.md` measures both steps: +4.5pp from
        the register fix alone, and the conditional itself covers 63.2% of
        what a held-out writer reached for against 16.9% for the old web
        list. See `joint_field` for the exact ranking and the sparsity it
        falls back on.
        """
        return self.joint_field([call_word], exclude=exclude, profile=profile)

    def _place_field(self, *args, **kwargs):
        """`_place_field_compute` inside one `_field_scope()`: the slot's
        joint field, its per-call fields and the declared-relation widening
        read the same words and rankings, and are computed once each."""
        with _field_scope():
            return self._place_field_compute(*args, **kwargs)

    def _place_field_compute(self, lines, m, ln, sk, ks, groups, endwords,
                             viol_slots, sl, profile=None, blueprint=None,
                             _verify_fields_only=False):
        """-> `SlotField`: the offer, the forbidden head and everything the
        brief records about line `ln` at ONE place (`sk`, slot `sl`), bound
        there by the groups `ks`, against the draft as it stands.

        FACTORED OUT OF `brief()` UNCHANGED (LOOP_REDESIGN.md §2.8 G,
        2026-10-02), so that the group question's one-move menu for a member
        (`member_place_field`) is computed by exactly this code and never by a
        copy of part of it: widening, the anchorless filter and the ban's
        exclusions included.
        """
        _sl = sl
        _calls = [self._slot_word(lines, m, k, x, endwords)
                  for k in ks for x in dict(groups)[k]]
        _calls = [c for c in dict.fromkeys(_calls) if c]
        _cur = self._incumbent(lines, ln, _sl)
        _schema_ref = []
        _widened = 0
        if _calls:
            _off, _forb, _drop = self.joint_field_screened(
                _calls, exclude=(_cur,), profile=profile)
            # VERIFY READS NO OFFER (LOOP_REDESIGN.md §2.6, 2026-10-02).
            # `verify()` asks this brief for `slot`,
            # `forbidden_incumbent` and `forbidden_modal` only. The
            # forbidden head below is computed by exactly the code
            # a full brief runs; the OFFER and every search that
            # only fills it (schema widening, the whole-lexicon
            # pool, the per-call fallback) are skipped. MEASURED
            # before this: the offer was ~2/3 of a warm acceptance
            # check on the same line and ~94% on another line of
            # the 24-line fixture (261.1 s vs 89.4 s; 1,832.4 s vs
            # 112.1 s, the latter without rule 3's head).
            if _verify_fields_only:
                _off = []
            # THE OFFER IS JUDGED BY THE JUDGE THAT WILL JUDGE
            # IT (`MISSING.md` M-204). Every group binding this
            # line HERE is asked of the MANDATE for its declared
            # relation — never inferred from the words — and a
            # `schema:` one narrows the field to what
            # `pair_satisfies` accepts. On a group declaring no
            # schema this is a no-op and the field is the one it
            # always was.
            # Heuristic fields supply candidates only. Actual
            # declaration, orientation and locus are checked by
            # declared_offer below on the complete proposed text.
            _sref = []
            # THE VOWEL-BAND DOOR (`MISSING.md` M-257, round
            # 24). A relation that DIFFERs on the nucleus or
            # the coda refuses the whole rhyme band by
            # construction, so an empty offer here is neither
            # the ban's nor the lexicon's: the words that answer
            # it share the call's vowel and not its rhyme, and
            # they were never in `_field`'s population. Asked
            # only when the screened offer is empty and such a
            # relation binds this place; screened by every
            # schema bound here, so a word offered answers them
            # all (M-204's promise, kept).
            _bound_schemas = []
            for _k in ks:
                try:
                    _r2s = _relations_of(m, _k)
                except Exception:
                    _r2s = ()
                _bound_schemas.extend(
                    str(_r2) for _r2 in _r2s
                    if str(_r2).startswith("schema:"))
            if not _off and not _verify_fields_only and any(
                    self.schema_refuses_rhyme_band(_r2)
                    for _r2 in _bound_schemas):
                _off = self.schema_widened_field(
                    _calls, _bound_schemas, exclude=(_cur,),
                    profile=profile)
                _widened = len(_off)
            # ITS OWN COUNT, NOT `screened_out` (doctrine 79).
            # Folding these into the ban's drop list was this
            # repair's own first draft and it made the renderer
            # LIE: `screened_out` prints "the call word sits in
            # their own modal head", which is true of the ban and
            # false of a schema refusal. "The band admitted these
            # and the declared relation does not" is a different
            # fact and gets a different field.
            _schema_ref = list(dict.fromkeys(_sref))
        else:
            _off, _forb, _drop = [], [], []
        _explicit = any(m.relation_of(k) or
                        not self.schema_route_open(m, k) for k in ks)
        _sections = None
        if _calls and blueprint is not None:
            _song, _ = GR.song_from_blueprint(blueprint)
            _sections = [row.section for row in _song.lines]
        _grader_ref = []
        if _explicit and _calls:
            _off, _rejected = self.declared_offer(
                _off, lines, m, ln, _sl, ks,
                profile=profile, sections=_sections)
            _forb, _bad_ban = self.declared_offer(
                _forb, lines, m, ln, _sl, ks,
                profile=profile, sections=_sections)
            _schema_ref.extend(_rejected + _bad_ban)
            if not _off and not _verify_fields_only:
                # The named relation may live below the scalar
                # rhyme cut. Search the declared finite ranking
                # without that cut, then ask the same grade.
                _pool = [word for word, _anchor, _rank in
                         sorted(self.engine.index, key=lambda row: (row[2], row[0]))
                         if word not in {_cur, *_forb}]
                for _call in _calls:
                    if any(str(_w).startswith("schema:") for k in ks
                           for _w in _relations_of(m, k)):
                        _pool.extend(self._widen_pool(_call, profile=profile))
                    _raw = _engine_candidates(
                        self.engine, _call, len(self.engine.index))
                    _pool.extend(row["word"] for row in _raw.get("candidates", ())
                                 if row["word"] not in {_cur, *_forb})
                _cand = [w for w in dict.fromkeys(_pool)
                         if w not in {_cur, *_forb, *_drop}]
                # THE WIDENING INDEX (2026-09-28). The pool is the
                # whole lexicon; every word in it is still looked
                # at, and the ones each declared relation's own
                # definition says cannot stand in it are not
                # graded (`_widening_filter`). The words kept go
                # through the same full grade in the same order.
                _keep = self._widening_filter(lines, m, ln, _sl,
                                              ks, endwords,
                                              profile=profile)
                if _keep is not None:
                    _cand = [w for w in _cand if _keep(w)]
                _extra, _no = self.declared_offer(
                    _cand,
                    lines, m, ln, _sl, ks,
                    profile=profile, sections=_sections,
                    limit=self.rdecl.offered)
                _off = _extra[:self.rdecl.offered]
                _widened += len(_off)
            _off = [w for w in _off if w not in {_cur, *_forb, *_drop}]
        # A WORD THE SLOT CANNOT ANCHOR IS NOT AN ANSWER (song
        # run A, 2026-09-30). At a declared token the grade asks
        # `slots.resolve` for an anchor and REFUSES the pair when
        # there is none (`_anchorless` in `grade()`): `on`, `by`
        # and `in` carry no stress there, so a writer who took
        # `on` off this menu — it was offered FIRST — was
        # rejected for turning a judged pair into a refused one.
        # The same predicate, asked of the word spliced in, keeps
        # the menu to words the grade can compare; the rest are
        # `grader_refused`, whose published sentence ("with one
        # of them here the grader could no longer judge this
        # pair") is exactly what happens.
        if _off and not _SL.is_default(_sl):
            _unanch = [w for w in _off
                       if not self._anchors_at(lines[ln - 1], _sl, w)]
            if _unanch:
                _off = [w for w in _off if w not in _unanch]
                _grader_ref = list(dict.fromkeys(
                    [*_grader_ref, *_unanch]))
        # THE JOINT OFFER IS NOT SCREENED HERE, AND THE REASON IS
        # THE REFUSAL'S OWN TRIGGER RATHER THAN ITS COST
        # (`MISSING.md` M-315). A word in the joint offer answers
        # EVERY call at this place, so every pair it makes passes
        # the coarse relations, `v["why"]` is None, and `grade()`
        # never reaches the whole-vocabulary schema fan that files
        # "the default relation remains unresolved in schema(s)".
        # The refusal is reachable only where the coarse relations
        # FAIL and a satisfying schema comes back undecided —
        # which is the per-call fallback's own population, one
        # call answered and the rest failing. So the screen goes
        # exactly there, and MEASURED on the live seed-7 brief it
        # is also where every published-but-unusable word was.
        _jc = (len(_calls) > 1 and not _off and not _forb)
        # THE PER-CALL FALLBACK (`MISSING.md` M-202). Run ONLY
        # when the conjunction came back empty at a place with
        # more than one call, and run through the SAME screened
        # door the joint offer uses, so a word reachable here is
        # a word the joint offer would have been allowed to name.
        # A call nothing answers contributes NO entry rather than
        # an empty one: "asked and nothing came back" and "not
        # asked" are the same answer here, because every call is
        # asked, and an empty tuple in the list would be read as
        # a menu (doctrine 20 is satisfied by the count of
        # entries against the count of calls, printed by the
        # renderers).
        _bycall = []
        if _jc and not _verify_fields_only:
            for _c1 in _calls:
                _o1, _f1, _d1 = self.joint_field_screened(
                    [_c1], exclude=(_cur,), profile=profile)
                if _o1:
                    # A fallback answers one call, but under the
                    # same declared relation and actual locus as
                    # the joint menu. Scalar rhyme alone is not
                    # evidence for a named consonance offer.
                    # ASKED WHETHER A RELATION IS DECLARED OR NOT
                    # (`MISSING.md` M-315): this is the menu the
                    # live run published and the menu whose every
                    # word the grader rejected, and the screen was
                    # skipped on exactly the mandate a caller gets
                    # by declaring nothing.
                    _obligations = {
                        (min(ln, x), max(ln, x), k)
                        for k in ks for x in dict(groups)[k]
                        if self._slot_word(lines, m, k, x, endwords) == _c1}
                    # Every word on the menu goes through the grade. `limit` stops the
                    # screen once the menu is full; it never stops it short of that.
                    _o1, _no = self.declared_offer(
                        _o1,
                        lines, m, ln, _sl, ks,
                        profile=profile, sections=_sections,
                        limit=self.rdecl.offered,
                        requested_obligations=_obligations)
                    if not _explicit:
                        _grader_ref = list(
                            dict.fromkeys([*_grader_ref, *_no]))
                if _o1:
                    _bycall.append((_c1, tuple(_o1)))
        return SlotField(
            slot=_sl, labels=tuple(m.labels[k] for k in ks),
            calls=tuple(_calls), incumbent=_cur or "",
            offered=_off, forbidden=_forb,
            violated=sk in viol_slots,
            joint_conflict=_jc,
            dropped=tuple(_drop),
            by_call=tuple(_bycall),
            schema_refused=tuple(_schema_ref),
            grader_refused=tuple(_grader_ref),
            widened=_widened)

    def member_place_field(self, lines, mandate, line, group_index,
                           profile=None, blueprint=None):
        """-> the `SlotField` for `line` at the place group `group_index`
        binds it, with every OTHER line keeping its words, or None when that
        group does not bind the line.

        THE ONE-MOVE MENU (LOOP_REDESIGN.md §2.4 and §2.8 G, 2026-10-02). A
        group question used to search a member's menu only against its OTHER
        groups, so a member of one group (every plain couplet) was printed
        `(none offered)` — defect 4, reproduced in Phase 1. This is the menu
        a line question would offer at that place: computed by `brief()`'s
        own per-place code (`_place_field`), with the pivot's current word
        among the calls. It works for a member with no per-line finding,
        which `brief()` would not brief at all.
        """
        m = self.mandate(lines, mandate)
        groups = m.partners(line)
        if not any(k == group_index for k, _ in groups):
            return None
        _slotted = m.slots_declared()
        slot_of = {k: (m.slot_of(k, line) if _slotted else None)
                   for k, _ in groups}
        skey = {k: (None if _SL.is_default(sl) else str(sl))
                for k, sl in slot_of.items()}
        sk = skey[group_index]
        ks = [k for k, _ in groups if skey[k] == sk]
        _, endwords, _, _ = self._matrix(lines, profile=profile)
        return self._place_field(lines, m, line, sk, ks, groups, endwords,
                                 (), slot_of[ks[0]], profile=profile,
                                 blueprint=blueprint)

    def brief(self, lines, mandate=None, profile=None, blueprint=None,
              subdivision=None, assume=None, *, include_offers=True,
              target_lines=None, _verify_fields_only=False, _inspect=None):
        """-> [Brief], one per line that needs work. Lines with no findings are
        absent, because the loop revises FLAGGED LINES ONLY.

        RAISES `NoMandate` when handed nothing to check against. It used to
        return `[]`, which a caller printed as "nothing flagged".

        `blueprint`/`subdivision`/`assume` pass straight through to
        `inspect()` — see there for what they add, and for
        `"blueprint_declared"`, which this method does NOT surface (a
        `Brief` is a per-LINE record and whether meter was asked at all is a
        whole-draft fact); call `inspect()` directly for that. A line whose
        only findings are meter (no rhyme finding) is still briefed, with an
        empty candidate field: `wants` below only checks `RHYME_FINDINGS`, and a
        meter code is never in it, so a meter-only line is never handed a
        list of rhyme words it has no use for.

        WHY A COLLISION EARNS NO FIELD — asked as an open question and
        answered by measurement rather than by taste.

        The proposal was that the collision codes join `RHYME_FINDINGS` so
        they get a candidate field like the rest. They do not, and the reason
        is mechanical rather than aesthetic: **a candidate field is generated
        from a POSITIVE call.** `joint_field` intersects the rhyme fields of
        the words a line must ANSWER, which is why it is small enough to hand
        to a writer — on this song's own lines the intersection runs from 1
        word to a few dozen. A collision is the opposite constraint: do NOT
        rhyme with this word. Measured against the shipped lexicon of 18,010
        entries, the satisfying set of that constraint is

            does   17,713 words (98.35%)      will   17,795 (98.81%)
            ear    17,873 (99.24%)            floor  17,878 (99.27%)

        so a "candidate field" for a collision is not a field, it is a copy of
        the dictionary with a rhyme class deleted. And doctrine 9's mechanism
        on top of it is worse than useless: the modal head of 98% of English
        is `you, i, the, to, a, 's` — the six commonest words in
        `data/opensubtitles_en_50k.tsv`, `lex.freq_rank`'s source — so the
        exclusion that exists to push a writer off the predictable RHYME
        would be forbidding the six commonest words in the language. The
        mechanism is aimed at a positive field; a negative constraint has no
        modal head worth excluding, at any distribution. (Which is also why
        wiring `joint_field` to the call-conditional table in `modal_field`
        does not change this either: a collision has no call word to
        condition on, so there is no conditional to consult. The defect is
        the POLARITY of the constraint, not the ranking over it.)

        The second reason is doctrine 7, and it is the one that decides what
        the loop IS. The loop is a floor: rejection, not selection. A
        collision on a draft with zero violations is not a rejection — the
        mandate was satisfied — so offering replacement words would be
        ordering the permitted region, which is the one thing the floor is
        forbidden to do. It would also be the harness deciding that an
        unmandated rhyme is a defect, and an unmandated rhyme is quite often
        the best thing in a song.

        So the collision half of the brief is made useful the other way: by
        PARTITIONING it and naming the layer each part belongs to
        (`group_merges`, `_collision_code`), which is what this harness
        promises on its first page — locate the defect, name the layer, hand
        the line back. On this repo's two songs that takes 38 undifferentiated
        "unintended rhyme" notes down to 3 that are about the writing.
        """
        briefs, _ = self._brief_with_inspection(
            lines, mandate, profile=profile, blueprint=blueprint,
            subdivision=subdivision, assume=assume, include_offers=include_offers,
            target_lines=target_lines, _inspect=_inspect)
        return briefs

    def _brief_with_inspection(self, lines, mandate, *, profile, blueprint,
                               subdivision, assume, include_offers,
                               target_lines=None, _inspect=None):
        # Assessment and writer guidance share the complete finding set.
        # Only an actual requested question needs candidate enumeration;
        # selecting a question never restricts the underlying inspection.
        targets = None if target_lines is None else frozenset(target_lines)
        found = (_inspect or self.inspect)(lines, mandate, profile=profile,
                             blueprint=blueprint, subdivision=subdivision,
                             assume=assume)
        m = found["mandate"]
        _, endwords, _, _ = self._matrix(lines, profile=profile)
        briefs = []
        _rule_rows = declared_rule_rows(m, promote=self._promote())
        for ln in sorted(found["per_line"]):
            if targets is not None and ln not in targets:
                continue
            fs = found["per_line"][ln]
            b = Brief(line_no=ln, text=lines[ln - 1], findings=fs,
                      offers_requested=include_offers,
                      field_declaration=self.field_declaration(),
                      keep=[i for i in range(1, len(lines) + 1)
                            if i not in found["per_line"]])
            groups = m.partners(ln)
            # ===============================================================
            # THE MANDATE BLOCK IS GATED ON THE MANDATE. THE CANDIDATE FIELD
            # IS GATED ON THE FINDING SET. THEY ARE TWO GATES — FIXED
            # 2026-08-16, FOUND BY WRITING A SONG THROUGH `--propose=defer:`.
            # ===============================================================
            # Both used to sit behind `wants and groups`, so a line flagged
            # for METER ALONE while sitting in a mandated group was briefed
            # with NO `must_answer` at all — and `quality/propose.py`'s
            # `_mandate_block`, finding nothing to print, fell through to its
            # default sentence: `(no rhyme group declared for this line)`.
            #
            # THAT SENTENCE IS ABOUT THE MANDATE AND THE CONDITION WAS ABOUT
            # THE FINDINGS. Doctrine 1: one question, two readings, and the
            # rendered one was FALSE. MEASURED on a two-line draft
            # (fingerprint `385ff1e4055e`, mandate `AA`, 2 bars of 4/4 at
            # `--subdivision 2`): L1 carries `SLOTS_EXCEEDED` and no rhyme
            # finding, `m.groups_of(1)` is `[0]` label `A` and
            # `m.requirement(1, 2)` is `REQUIRE_RHYME` — and the tier-1 prompt
            # told the writer no group was declared.
            #
            # THE COST IS NOT THE SENTENCE, IT IS WHAT A WRITER DOES NEXT.
            # Told no group existed, the writer fixed the meter by shortening
            # the line to five syllables and changed its end word. `verify()` ACCEPTED it, correctly by its
            # own rules (a flag fixed, none introduced), and the word the
            # OTHER half of the only mandated pair has to answer had silently
            # changed. Recorded in full at
            # `quality/COVERAGE_PREREGISTRATION.md`, rung 1.
            #
            # THE FIELD STAYS BEHIND `wants`, and this method's own docstring
            # is why: "a meter-only line is never handed a list of rhyme words
            # it has no use for". That argument is about the OFFER and it
            # still holds — a line whose rhyme is satisfied needs the
            # CONSTRAINT stated and needs no replacement words. It also keeps
            # `verify()`'s RULE 3 honest by construction: the modal exclusion
            # is enforced off `b.forbidden_modal` — the brief's own list — so
            # a line offered no field is a line the rule does not enforce
            # against, and the writer is never rejected for taking a word
            # nobody forbade.
            #
            # `joint_conflict` STAYS INSIDE THE FIELD BRANCH, deliberately:
            # it reports that the CONJUNCTION of a pivot's groups is
            # unsatisfiable, which is a fact about a search that was run, and
            # it is what `quality/loop.py` dispatches tier 2 on. Setting it
            # from a branch that computes no field would make it a claim about
            # a search nobody performed (doctrine 20).
            #
            # EVERY group, not one. The old `_partner` picked the first
            # mate of the line's single letter, which is all a letter
            # scheme can express and is wrong for a pivot by construction.
            # THE BINDING SITE, resolved once for this line and read by
            # every word this brief names. A line in several groups that
            # declare DIFFERENT places cannot be answered by one swap, and
            # that is reported (`slot_conflict`) rather than resolved by
            # picking the first — picking would hand the writer a rewrite
            # that satisfies one group and silently breaks the other.
            # ONE PLACE, ONE FIELD (M-184, 2026-09-01). Every group the line
            # is in is resolved to the place it binds THIS line at; the
            # groups are bucketed by place; and the finding(s) on the line
            # say which places are VIOLATED. The old code took the first
            # group's slot as `b.slot`, handed EVERY group's calls to one
            # `joint_field` (an intersection across places, which is empty
            # whenever the places' families differ), and told the writer
            # "the MANDATE is what needs revising" about a line that needed
            # one ordinary swap at its T2 word.
            _slotted = m.slots_declared()
            _slot_of = {k: (m.slot_of(k, ln) if _slotted else None)
                        for k, _ in groups}
            _skey = {k: (None if _SL.is_default(sl) else str(sl))
                     for k, sl in _slot_of.items()}
            b.group_slots = {m.labels[k]: _skey[k] for k, _ in groups}
            # A NOTE NEVER ASKS FOR A WORD TO CHANGE (2026-10-27, D6 on
            # #519): only flagged findings and the grade's own incident
            # verdicts make a group violated. A group with notes alone holds
            # and is recorded in `noted_groups` below for the report.
            _violated = self._violated_groups(
                m, ln, groups, [f for f in fs
                                 if getattr(f, "severity", "flag") != "note"])
            # Pair findings are assigned once, to the later endpoint. That
            # reporting ownership cannot establish that an earlier endpoint
            # holds. Read the authoritative incident verdicts as well, before
            # choosing places or generating offers (M-305).
            _incident = {v["label"] for v in found["grade"]["violations"]
                         if ln in v["lines"]}
            _violated.update(k for k, _ in groups if m.labels[k] in _incident)
            b.violated_groups = tuple(m.labels[k] for k, _ in groups
                                      if k in _violated)
            # A GROUP ATTRIBUTED ONLY BY NOTES HOLDS. It is not in
            # `violated_groups` above; it is recorded here with its note
            # codes so the renderers can report them (flags and notes kept
            # apart, never summed: doctrine 79).
            _flagged = self._violated_groups(
                m, ln, groups, [f for f in fs
                                 if getattr(f, "severity", "flag") != "note"])
            _flagged.update(k for k, _ in groups
                            if m.labels[k] in _incident)
            _noted = {}
            for f in fs:
                if getattr(f, "severity", "flag") != "note":
                    continue
                for k in self._violated_groups(m, ln, groups, [f]):
                    if k not in _flagged and f.code not in _noted.get(k, ()):
                        _noted[k] = _noted.get(k, ()) + (f.code,)
            b.noted_groups = {m.labels[k]: _noted[k] for k, _ in groups
                              if k in _noted}
            _by_slot = {}
            for k, _mates in groups:
                _by_slot.setdefault(_skey[k], []).append(k)
            _viol_slots = [sk for sk in _by_slot
                           if any(k in _violated for k in _by_slot[sk])]
            # THE PRIMARY PLACE: the violated one; the first violated one
            # when several are (and `slot_conflict` says so); the first
            # group's place when no finding can name one — which is exactly
            # the old choice, kept for that case alone.
            _primary = (_viol_slots[0] if _viol_slots
                        else (_skey[groups[0][0]] if groups else None))
            b.slot = (_slot_of[_by_slot[_primary][0]]
                      if groups else None)
            b.slot_conflict = len(_viol_slots) > 1
            b.slot_groups = tuple(m.labels[k]
                                  for k in _by_slot.get(_primary, ()))
            _returns = []
            for k, mates in groups:
                b.must_answer.append(
                    (m.labels[k], list(m.groups[k]),
                     [(x, self._slot_word(lines, m, k, x, endwords))
                      for x in mates]))
                # WHICH KIND OF REQUIREMENT THIS GROUP IS. Asked of the
                # MANDATE, never inferred from the words: `Mandate.
                # requirement` is the one object that holds both kinds, and
                # a renderer that guessed from `returns` membership would be
                # a second statement of it (doctrine 1).
                if mates and all(getattr(m.requirement(ln, x), "name", "")
                                 == "REQUIRE_RETURN" for x in mates):
                    _returns.append(m.labels[k])
            b.return_groups = tuple(_returns)
            b.group_rules = {m.labels[k]: _rule_rows[m.labels[k]]
                             for k, _ in groups
                             if m.labels[k] in _rule_rows
                             and m.labels[k] not in _returns}
            _ret = m.return_of(ln)
            b.return_members = (tuple(_ret.lines)
                                if _ret is not None and _ret.verbatim is True
                                else ())
            if groups and groups[0][1]:
                _first = groups[0][1]
                b.must_rhyme_with = (
                    _first[0],
                    self._slot_word(lines, m, groups[0][0], _first[0],
                                    endwords))
            # NO SYSTEM WORD LIST REACHES THE WRITER (2026-10-27, D6 on #519).
            # The candidate field (`joint_field` and its ranking, partition,
            # pool order and modal ban) was computed here and handed to the
            # writer as OFFERED and FORBIDDEN lists, and `verify()` rejected a
            # revision that moved onto a FORBIDDEN word. Both are gone: a
            # brief states the rule and the findings, never which words to
            # use or avoid. A user's own word requests and bans are part of
            # the declaration and are graded there, not here.
            briefs.append(b)
        return briefs, found

    # -- verification -----------------------------------------------------

    def verify(self, before, after, mandate=None, targeted=None,
               profile=None, blueprint=None, subdivision=None, assume=None):
        """Did the revision earn its acceptance? -> dict, never a score.

        `targeted` is the set of line numbers the caller claimed to revise.
        Lines outside it must be untouched: the loop revises flagged lines
        only, and a model that quietly rewrites the whole draft has replaced
        the work rather than revised it.

        RAISES `NoMandate` with no mandate. Accepting a revision on the
        strength of the slop floor alone, with no rhyme requirement declared,
        is the same vacuous pass `brief` used to print.

        `blueprint`/`subdivision`/`assume` pass through to `inspect()` on
        BOTH `before` and `after`, against the SAME placements (a line's bar
        and beat do not move when its words do) — so a revision that fixes
        the flagged rhyme and breaks the meter is caught by the diff below
        exactly the way one that fixes the rhyme and breaks another rhyme
        already is. No separate meter-specific rejection rule exists.

        `out["blueprint_declared"]` says whether meter/function were asked at
        all — see `inspect()`'s own key of the same name. `fixed`/`new` are
        unaffected either way: a finding that is absent because it was never
        asked is absent from BOTH `before` and `after` identically and
        cancels out of the diff, same as one that is absent because it is
        genuinely clean.
        """
        from quality.propose import verify_reason           # noqa: PLC0415
        import quality.propose as _reasons                  # noqa: PLC0415
        if self._pronunciation_origin is None:
            self = self.for_revision(before)
        out = {"accepted": False, "reasons": [],
               "blueprint_declared": blueprint is not None}
        m = self.mandate(before, mandate)
        if len(before) != len(after):
            out["reasons"].append(verify_reason(
                "line_count", before=len(before), after=len(after)))
            return out
        changed = {i + 1 for i in range(len(before))
                   if before[i].strip() != after[i].strip()}
        if targeted is not None:
            targeted = set(targeted)
            if not targeted or any(type(n) is not int or not 1 <= n <= len(before)
                                   for n in targeted):
                out["reasons"].append(verify_reason("bad_targets"))
                return out
            stray = changed - targeted
            if stray:
                # ~~lines=sorted(stray)~~ REPLACED 2026-11-23: that printed
                # a Python list to the writer ("lines [2] were changed").
                out["reasons"].append(verify_reason(
                    "untargeted", lines=", ".join(map(str, sorted(stray)))))
                _reasons.legacy_reason(
                    out["reasons"][-1], _reasons.reason_before_1123(
                        "untargeted", lines=sorted(stray)))
                return out
        f_before = self.inspect(before, m, profile=profile,
                                blueprint=blueprint, subdivision=subdivision,
                                assume=assume)
        f_after = self.inspect(after, m, profile=profile,
                               blueprint=blueprint, subdivision=subdivision,
                               assume=assume)

        def identities(found):
            # Compare obligations, not report prose or a (line, code) count.
            # Labels identify groups and their fixed slot declarations under
            # this SAME mandate. Severity remains a coordinate: promoting a
            # note to a flag is a new flagged finding.
            out_keys = []
            aggregates = set()

            def add(line, finding):
                groups = tuple(sorted(set(getattr(finding, "groups", ()))))
                subject = tuple(getattr(finding, "subject", ()))
                obligations = getattr(finding, "obligations", ())
                if obligations:
                    # The floor renders several independent pairs as ONE
                    # Finding and joins it to several report lines. Expand
                    # from the actual pairs once, never from that lossy list
                    # of first endpoints. Repairing one leaves its sibling
                    # obligation identical; swapping a pair does not.
                    for obligation in obligations:
                        locs = tuple(obligation)
                        aggregates.add((locs[0], finding.code,
                                        finding.severity, locs, groups, subject))
                    return
                out_keys.append((line, finding.code, finding.severity,
                                 tuple(sorted(set(finding.locations))), groups, subject))

            for ln, fs in found["per_line"].items():
                for finding in fs:
                    add(ln, finding)
            # A HELD PAIR COUNTS AS STANDING, ON BOTH SIDES (2026-11-18,
            # review B1). `inspect` holds a rhyme pair while a return class's
            # end words differ. Left out of this count, the repair that makes
            # the class agree was refused for the old fault it uncovered, and
            # a pair broken under a hold was no new flag.
            for ln, finding in found.get("held", ()):
                add(ln, finding)
            for finding in found["whole"]:
                if finding.code == "END_WORD_UNREADABLE":
                    # One aggregate function refusal, as before diagnostics
                    # acquired locations. Moving/removing diagnostic endpoints
                    # does not fix this still-standing whole-song obligation.
                    add(0, replace(finding, locations=()))
                else:
                    add(min(finding.locations) if finding.locations else 0, finding)
            return collections.Counter(out_keys + sorted(aggregates))

        cb, ca = identities(f_before), identities(f_after)
        gone, new = cb - ca, ca - cb
        broken = {k for k in gone if k[1] in SATISFACTION_FINDINGS}
        fixed = set(gone) - broken
        new_flags = {k for k in new if k[2] == "flag"}

        # CLEARED BY A WORD THE READER CANNOT READ (fix pass, 2026-12-07;
        # Boris's three routes of 5 Dec, R2's r01). A finding that is not a
        # mandate obligation (it names no group) and disappears either from
        # a line which NOW holds an unread interior word, or from the whole
        # draft (line 0) in the same answer, was not repaired: the reader
        # stopped judging the word that carried it (a numeral is no
        # function word, and no verb either). Such a finding is not counted
        # as fixed. A mandate obligation is judged at the end words, which
        # still read (the note fires only when the end word reads), so it
        # counts as before.
        # COMPARED WORD BY WORD, NOT LINE BY LINE (3PO's review of #1066): a
        # line that already held an unread word and gains another, or has
        # one replaced by a different one, is a line whose new wording holds
        # an unread word, though its line number was in both sets.
        def _unread_words(lines):
            return {i: collections.Counter(
                        t.lower() for t in
                        line_readability(self.lex, line)["interior_unreadable"])
                    for i, line in enumerate(lines, 1)}
        _ub, _ua = _unread_words(before), _unread_words(after)
        newly_unread = {i for i, words in _ua.items()
                        if words - _ub.get(i, collections.Counter())}
        unjudged = ({k for k in fixed if not k[4]
                     and (k[0] in newly_unread or k[0] == 0)}
                    if newly_unread else set())
        fixed -= unjudged

        # Keep the legacy (line, code) projection for existing renderers;
        # acceptance itself reads the full identities above. Detailed rows
        # retain both a repair and a regression when their projection agrees.
        def projection(keys):
            return sorted({(k[0], k[1]) for k in keys})

        def detail(keys, counts):
            return [{"line": k[0], "code": k[1], "severity": k[2],
                     "locations": list(k[3]), "groups": list(k[4]),
                     "subject": list(k[5]), "count": counts[k]} for k in sorted(keys)]

        out["fixed"] = projection(fixed)
        out["broken"] = projection(broken)
        out["new"] = projection(new)
        out["new_flags"] = projection(new_flags)
        out["new_notes"] = projection(set(new) - new_flags)
        out["cleared_by_unread"] = projection(unjudged)
        out["fixed_findings"] = detail(fixed, gone)
        out["new_findings"] = detail(new, new)
        # A refused obligation is unknown, never artistically wrong. But
        # making a previously judgeable requirement unknown cannot repair it.
        def coverage(found):
            g = found["grade"]
            return {k: g[k] for k in
                    ("pairs_mandated", "pairs_judged", "pairs_refused")}
        out["coverage_before"] = f_before.get("coverage", coverage(f_before))
        out["coverage_after"] = f_after.get("coverage", coverage(f_after))
        layer_regressions = sorted(set(out["coverage_after"].get("refused_obligations", ())) -
                                   set(out["coverage_before"].get("refused_obligations", ())))
        out["layer_coverage_regressions"] = layer_regressions
        before_refused = set(map(tuple, f_before["grade"].get(
            "refused_obligations", ())))
        after_refused = set(map(tuple, f_after["grade"].get(
            "refused_obligations", ())))
        out["coverage_regressions"] = sorted(after_refused - before_refused)
        out["mandate"] = m
        out["independent"] = m.independent()
        if layer_regressions:
            out["reasons"].append(verify_reason(
                "required_check_refused", checks=", ".join(layer_regressions)))
            return out
        if out["coverage_regressions"]:
            out["reasons"].append(verify_reason(
                "obligation_refused",
                pairs=", ".join(f"L{i}/L{j} in group {m.labels[k]}"
                                for i, j, k in out["coverage_regressions"])))
            return out
        out["mandate"] = m
        out["independent"] = m.independent()

        if self.writing and any(k[1] in WRITING_BAN_CODES for k in new_flags):
            out["reasons"].append(verify_reason(
                "writing_ban", pairs=_ban_pairs(new_flags)))
            return out

        if not fixed:
            # ~~{sorted(broken)}~~ REPLACED 2026-11-23, with ~~flags=
            # sorted(new_flags)~~ below: both printed the grader's records
            # as Python wrote them, and the next question quotes the reason.
            why = ((_reasons.NOTHING_FIXED_BUT_ENDED.format(
                        broken=_reasons.named_findings(broken))
                    if broken else "")
                   + (_reasons.NOTHING_FIXED_BUT_UNREAD.format(
                        lines=", ".join(map(str, sorted(newly_unread))),
                        cleared=_reasons.named_findings(unjudged))
                      if unjudged else ""))
            out["reasons"].append(verify_reason("nothing_fixed") + why)
            if broken:
                _reasons.legacy_reason(
                    out["reasons"][-1], _reasons.reason_before_1123(
                        "nothing_fixed", broken=sorted(broken)))
            return out
        if sum(new[k] for k in new_flags) > self.rdecl.allow_net_new:
            out["reasons"].append(verify_reason(
                "new_flags", n=len(new_flags),
                flags=_reasons.named_findings(new_flags), fixed=len(fixed)))
            _reasons.legacy_reason(
                out["reasons"][-1], _reasons.reason_before_1123(
                    "new_flags", n=len(new_flags), flags=sorted(new_flags),
                    fixed=len(fixed)))
            return out
        out["accepted"] = True
        note_disclosure = (f", disclosing {len(out['new_notes'])} new "
                            f"note(s) {out['new_notes']}"
                            if out["new_notes"] else "")
        # DISCLOSED, NOT REJECTED ON. These are convention-measured (doctrine
        # 6), and the declared half already has a flag of its own.
        note_disclosure += (
            f", and ENDING {len(broken)} holding requirement/licence "
            f"{sorted(broken)}" if broken else "")
        out["reasons"].append(
            f"fixed {len(fixed)}, introduced {len(new_flags)}{note_disclosure}, "
            f"changed only {sorted(changed)}")
        if not m.independent():
            out["reasons"].append(
                "the mandate was DERIVED from the rhyme graph, so this "
                "acceptance is not independent evidence about the rhyme "
                "structure (doctrine 14); it is evidence about the floor, the "
                "refusals and the untouched lines")
        return out

    # -- reporting --------------------------------------------------------

    def report(self, lines, mandate=None, stream=sys.stdout, profile=None,
               blueprint=None, subdivision=None, assume=None):
        briefs = self.brief(lines, mandate, profile=profile,
                            blueprint=blueprint, subdivision=subdivision,
                            assume=assume)
        found = self.inspect(lines, mandate, profile=profile,
                             blueprint=blueprint, subdivision=subdivision,
                             assume=assume)
        m, rep = found["mandate"], found["grade"]
        print("\n" + m.describe(), file=stream)
        # WHAT WAS GRADED, before one figure about it. This header's counts
        # get quoted into RESULTS documents and pinned; without this line
        # they name no input, and a same-length wrong draft produces a
        # plausible report nobody can tell apart from the right one — see
        # `draft_fingerprint`'s docstring for the day that happened.
        print(f"  draft: {len(lines)} line(s), md5 "
              f"{draft_fingerprint(lines)}", file=stream)
        # COLLISIONS ARE FOUR COUNTS TOO, AND THIS LINE PRINTED ONE — 2026-08-16.
        # Two lines of this same header keep `mandated`/`judged`/`refused`
        # apart for doctrine 79, and the paragraph forty lines down makes the
        # argument in full ("report the counts SEPARATELY rather than summing
        # things that ask different things of a writer") — and then the last
        # field on the same line summed a set whose members this class already
        # splits into three codes on purpose. `_collision_code` exists because
        # SCHEME_COLLISION, NEAR_COLLISION and REPEAT_ACROSS_GROUPS "are three
        # different reports": an unintended RHYME the mandate did not ask for,
        # a pair that IS NOT A RHYME under this harness's own band, and the
        # same word twice. A writer does something different about each, and
        # `collisions 4` said nothing about which.
        #
        # MEASURED on the four-line refrain fixture: `collisions 4` was two
        # REPEATs and two rhymes, reported as one integer. The breakdown is
        # built from the SAME call the per-line findings use, so the header
        # and the findings below it cannot disagree about a pair's kind.
        _ccounts = {}
        for _c in rep["collisions"]:
            _code = self._collision_code(_c["relations"], _c.get("undeclared"))
            _ccounts[_code] = _ccounts.get(_code, 0) + 1
        _cshort = {"SCHEME_COLLISION": "unasked-rhyme",
                   "NEAR_COLLISION": "not-a-rhyme",
                   "REPEAT_ACROSS_GROUPS": "same-word",
                   "COLLISION_UNDECLARED": "undeclared"}
        _cbits = "  ".join(
            f"{_cshort[k]} {_ccounts[k]}"
            for k in ("SCHEME_COLLISION", "NEAR_COLLISION",
                      "REPEAT_ACROSS_GROUPS", "COLLISION_UNDECLARED")
            if _ccounts.get(k))
        print(f"  mandated {rep['pairs_mandated']}   "
              f"judged {rep['pairs_judged']}   "
              f"refused {rep['pairs_refused']}   "
              f"violations {len(rep['violations'])}", file=stream)
        # ON ITS OWN LINE, and NOT summed with the mandate counts above: a
        # collision is a pair the mandate did NOT ask about, so it shares no
        # denominator with `mandated`/`judged`/`refused` and putting it at the
        # end of that row invited exactly that reading. The total is still
        # printed — it is the size of one set and that is a real quantity —
        # but never alone.
        print(f"  collisions {len(rep['collisions'])}"
              + (f" — {_cbits}" if _cbits else
                 " (none; the kinds are not listed because there is nothing "
                 "to attribute)"), file=stream)
        flagged = {b.line_no for b in briefs}
        piv = m.overlapping_lines()
        if piv:
            # A pivot that carries no finding is not a line with nothing to
            # say about it: it is a line ANSWERING TWO GROUPS AT ONCE and
            # succeeding, which is the only thing in this report that a letter
            # scheme could not have stated at all. `brief` stays flagged-lines-
            # only, so the fact is reported here rather than manufactured into
            # a finding.
            for ln in piv:
                labs = [m.labels[k] for k in m.groups_of(ln)]
                state = "FLAGGED" if ln in flagged else "answers all of them"
                print(f"  PIVOT L{ln} in groups {', '.join(labs)} — {state}",
                      file=stream)
        # A NOTE IS NOT A FLAG, and this header used to count them the same:
        # a draft could have every one of its flagged-looking lines carry
        # nothing but severity-"note" collisions and not one candidate
        # field, and still be printed as N problems when the true count of
        # things a writer must revise was zero. Doctrine 79's shape one
        # layer up: report the counts SEPARATELY rather than summing things
        # that ask different things of a writer.
        revise_me = sorted(b.line_no for b in briefs
                           if any(f.severity == "flag" for f in b.findings))
        noted = [b.line_no for b in briefs if b.line_no not in set(revise_me)]
        print(f"\nREVISION BRIEF — {len(revise_me)} line(s) TO REVISE, "
              f"{len(noted)} carrying notes only, of {len(lines)}",
              file=stream)
        if not revise_me and noted:
            print(f"  NO LINE REQUIRES REVISION. The draft satisfies every "
                  f"one of the {rep['pairs_mandated']} pair(s) its mandate "
                  f"declares. The {len(noted)} line(s) below carry NOTES — "
                  f"things the loop observed and does not ask you to change. "
                  f"None of them earns a candidate field and that is a "
                  f"decision, not a gap: see `brief`'s 'WHY A COLLISION "
                  f"EARNS NO FIELD'.", file=stream)
        print(f"  candidate field: {self.field_declaration()}; "
              f"modal_exclusion={self.rdecl.modal_exclusion}; "
              f"group_merge={self.rdecl.group_merge!r}; "
              f"frequency source eng-song conditional, falling back to "
              f"data/opensubtitles_en_50k.tsv (see `modal_field`)",
              file=stream)
        for f in found["whole"]:
            loc = (f" (lines {', '.join(map(str, f.locations))})"
                   if f.locations else "")
            print(f"  [whole draft] {f.code}: {f.message}{loc}", file=stream)
            if f.locations:
                print(f"      {f.evidence}", file=stream)
        for b in briefs:
            print(b, file=stream)
        if not briefs and not found["whole"]:
            print("  nothing flagged; the draft passes the floor and every "
                  f"one of the {rep['pairs_mandated']} pair(s) the declared "
                  f"mandate requires", file=stream)
        if revise_me:
            print(f"\n  The loop does not write. Revise lines {revise_me}, "
                  f"then call verify(before, after, mandate, targeted=...).",
                  file=stream)
        else:
            print("\n  The loop does not write, and here it is not asking "
                  "you to. Nothing above is a line to revise.", file=stream)
        return briefs
