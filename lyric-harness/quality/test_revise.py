#!/usr/bin/env python3
"""Regressions for the revision loop.

The load-bearing tests are the REJECTIONS. A loop that accepts everything is a
rubber stamp, and the three ways a revision goes wrong are all silent:

  - it fixes the flagged line and breaks another          (test 3)
  - it fixes the rhyme by taking the most obvious word    (test 4)
  - it rewrites lines nobody asked it to touch            (test 5)

Tests 10-17 are the MANDATE half, added when the loop was found to contradict
doctrine 2: it graded letter strings only, and letter strings are the lossy
projection that sometimes does not exist. The two that matter most there are
10 (a grader handed nothing REFUSES rather than reporting a clean draft) and
13 (the group-scoped grader reproduces `check_scheme` pair for pair, so the
generalisation did not quietly become a second comparator).

Tests 18-22 are the FIELD half, added 2026-08-11 after the loop was finally
run end to end on the song this repo wrote and the output was read rather
than counted (`quality/RESULTS_REVISION_LOOP.md`). Tests 1-17 were all
positive cases against a four-line fixture, and doctrine 94 says a
positive-case suite cannot find a rule that is too generous:

  - 18  the brief offered words `grade()` calls a non-rhyme, 17.3% of them,
        because `_field` used the scalar and the grader uses `admits()`
  - 19  `NO JOINT CANDIDATE -- the mandate, not the line, is what needs
        revising` was TRUE and WRONG on three of the song's lines, and the
        cause was a hard-coded `n=200`
  - 20  the four rejections, run against 41 real lines instead of 4 fixture
        ones, plus the accept that stops them being an always-reject
  - 21  what the loop says on the mandate the song was actually WRITTEN to,
        pinned because the answer is "nothing a writer could act on"
  - 22  what the words doctrine 9 forbids actually are, against a declared
        strict-identity reference

Tests 23-24 are the COLLISION half, added the same day after the same reading
was done on the mandate each song was actually WRITTEN to — where the loop
passes the draft outright and then emits nothing but collisions
(`quality/RESULTS_COLLISION_PARTITION.md`):

  - 23  the collision set is PARTITIONED and each part charged to a layer:
        a wholesale merge between two groups is one statement about the
        MANDATE, a near-relation is not an unintended RHYME, and the merge
        rule absorbs edges without ever inventing one
  - 24  the DECISION that a collision earns no candidate field, measured
        rather than asserted: the constraint is negative, so its satisfying
        set is 98-99% of the lexicon and doctrine 9's modal head over it is
        `you, i, the, to, a, 's`

Test 25 is the METER half, added 2026-08-11: `quality/fit.py`'s syllable-
fits-the-bar layer, folded into the SAME finding set as rhyme rather than
grafted on as a second veto. It adds NO new rejection rule of its own — the
existing "a revision may not trade one defect for another" diff (test 3)
already catches a fix that breaks the meter, the moment a meter finding is a
member of the same set that diff reads.

Test 26 is a BUG FIX, not a new feature: `grade()` decided doctrine 3's
REPEAT-is-a-violation question with one song-wide switch
(`rdecl.repeat_licence`) instead of asking the mandate's own per-pair
`repeat_is_violation(i, j)`. Consequence, verified on a real villanelle: a
CORRECT verbatim refrain was flagged as a violation under the default
setting, and `revise_loop` would have tried to "fix" a refrain that was
already right. Two changes, both required: `grade()` now asks the mandate
first and falls back to the switch only where the mandate does not decide
(a plain letter scheme or `Cover` with no `Return` objects, unaffected by
either half of this fix); `inspect()` now also emits
`Mandate.returns_check()` findings, so `verify()`'s existing net-negative
diff — the SAME mechanism test 25 reused for meter — can see a revision
that breaks a declared return, which it could not see at all before.

Tests 30-32 are THREE FINDING CODES NOTHING TESTED, added 2026-08-13 after a
repo-wide sweep found no test in any file reaching `RETURN_OUT_OF_RANGE`,
`MANDATE_EXCUSED_BY_OVERLAP` or `SCHEME_UNREADABLE`. All three fire, so none
is `grid.py`'s `SINGLE_USE_RECURRED` — a guard no input could satisfy. But an
untested code is doctrine 48's shape either way: a check nobody has ever seen
run is a principle living in prose, followed exactly as often as someone
remembers it. Two of the three were saying something other than what they
check, and that is what running them found:

  - 30  `RETURN_OUT_OF_RANGE`'s message names a LENGTH MISMATCH between
        mandate and draft — a condition `Reviser.mandate` refuses several
        frames earlier, so `inspect()` can never reach the code that way.
        What does reach it is a hand-built `Mandate` carrying a `Return`
        outside its own `1..n_lines`, the one input `_normalise_returns`
        exists to raise on. It also shipped with EMPTY evidence, because
        `OUT_OF_RANGE` is not a variation kind and `_KIND_GLOSS.get` returned
        `""` in silence.
  - 31  `MANDATE_EXCUSED_BY_OVERLAP` implemented a DIFFERENT condition from
        the one every statement of the disjunctive reading in this repo makes.
        The reading is per LINE ("answer at least one of YOUR groups"); the
        excusal fired when EITHER endpoint of the failing pair had another
        satisfied group, so a line in exactly ONE group — no other group to
        answer, no "rest" to be excused from — had its ONLY mandated
        obligation dropped because its PARTNER happened to be a pivot. That
        line then answered nothing at all and no flag said so, which is
        doctrine 20's vacuous pass at the line, inside the module written to
        close it. Second half of the same defect: `satisfied[k]`, one boolean
        per GROUP, cannot state a per-line fact — a pivot that answers every
        member of a group has answered it even when two OTHER members of that
        group fail each other.
  - 32  `SCHEME_UNREADABLE` was correct and simply untested: an unreadable end
        word makes a mandated rhyme UNKNOWN rather than absent, the pair is
        refused rather than violated, and the three counts stay three.

Test 33 is a FOURTH declared-and-unread coordinate, found the same way and
fixed 2026-08-13. `Mandate.scope` says which lines a mandate SPEAKS ABOUT, and
`Mandate.requirement` answers `UNDECLARED` — "cannot tell" — for a pair
touching a line outside it, which doctrine 28 keeps strictly apart from
`FREE`'s "nothing required here". `grade()`'s COLLISION LOOP never asked.
MEASURED on this file's own 41-line fixture scoped to its chorus: a full
`inspect()` was BYTE-IDENTICAL to the unscoped run — same 73 collisions, same
97 per-line findings, same messages — and 49 of those 73 touch a line the
mandate says it does not speak about, rendered to the writer as
`L1 (free) and L3 (free) RHYME and share no mandated group`, printing the one
word doctrine 28 exists to keep separate.

REPORTED, NOT SUPPRESSED, and that is the decision the test pins. Dropping the
49 would trade a mislabel for a silence: a scoped run emitting 24 collisions
would be indistinguishable from one where all 73 pairs were checked and 49 came
back clean — doctrine 20's collapse pointed the other way — and doctrine 24
says a rule that would delete a category must RELABEL instead. So the SET is
unchanged and the 49 come back under a fourth code, `COLLISION_UNDECLARED`
(a note, in `COLLISION_FINDINGS`, in no candidate field), plus one whole-draft
`MANDATE_SCOPE_DECLARED` stating the coordinate and the two counts separately.
Every production mandate has an empty scope, so the default path is untouched.

Test 38 is the LINE-NUMBERING seam, and it is a refusal rather than a repair.
`Mandate.pairs0()` is 0-based against the RAW list a caller hands in;
`SlopFloor.check` and `QualityFeatures.extract` both open by dropping blank
lines, which is correct for a direct floor caller (`test_floor.py` test 2, and
this fix does not touch it). Handed a draft with a blank, the two halves of
`inspect()` therefore number lines differently and neither says so. Measured
on a 5-line draft with a blank at L2 and groups 1,3;4,5, reachable through a
plain letter string:

  - the mandated pair L4/L5 is (3, 4) in `pairs0()`, out of range against the
    floor's 4-element list, and DROPPED by the guard in
    `_relation_findings` — the finding it loses is a REPEAT_IN_VERSE FLAG
  - (0, 2) is graded in its place, as raw L1/L4, a pair the mandate never
    groups
  - every floor finding's `locations` is `enumerate()`d over the STRIPPED
    list and filed as RAW line numbers: `ANAPHORA_OVERLOAD` comes back at
    [1, 2, 3, 4] on a draft whose true raw lines are [2, 3, 4, 5], so
    `brief()` briefs the EMPTY line and skips a real one

`Reviser.mandate` REFUSES such a draft with `NoMandate`, the same instrument
`quality/schemes.py` already uses for the sibling defect one coordinate over.
Stripping would have silently RENUMBERED the writer's declaration, and would
have moved two coordinates that are not this module's to move —
`verify(targeted=...)` is the caller's numbering, and a pre-built `Mandate`
carries `n_lines` from the raw draft. NOT reachable from the CLI, where
`load_lyric_lines` and `parse_lyric_sections` drop blanks; fully reachable
from the Python API on every entry.

Run: python3 quality/test_revise.py
"""

import atexit
import collections
import functools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from lyric_harness import (Declaration, NEAR_RELATIONS,  # noqa: E402
                           RHYME_RELATIONS,
                           check_scheme, line_anchors, load_lyric_lines,
                           readability_records, rhyme_graph, spelled_rime)
from quality import corpus_lines as CL  # noqa: E402
from quality.fixtures import drawn_blueprints as DB  # noqa: E402
from quality import fit as FT  # noqa: E402
from quality import frequency as FREQ  # noqa: E402
from quality import readability as RD  # noqa: E402
from quality import revise as RV  # noqa: E402
from quality import schemes as SC  # noqa: E402
from quality import relations as RL  # noqa: E402
from quality import floor as FL  # noqa: E402
from quality.revise import (COLLISION_FINDINGS, SATISFACTION_FINDINGS,  # noqa: E402
                            THETA_COLLISION, Brief, NoMandate,
                            ReviseDeclaration, Reviser)

FAILURES = []
#: The cliché pair §39's fixture was written to trip is DECLARED here as the
#: test's own cliché list. The shipped stock list is not enforced since
#: 2026-10-27 (D6 on #519); a list the user declares still is, so the pair is
#: declared the way a user would declare it. The cliché draft the first
#: sections read declares its own pair, on its own reviser (`_cliche`).
#: Drawn since 2026-12-10 (`drawn_blueprints.declared_cliches`); until then
#: ~~`DB.DECLARED_CLICHES`, a typed pair~~.
DECLARED_CLICHES = DB.declared_cliches()
R = Reviser(floor=FL.SlopFloor(decl=FL.FloorDeclaration(
    cliche_pairs=DECLARED_CLICHES)))

#: `CAUSE` used to be appended to every check this file left RED ON PURPOSE
#: after `Declaration.coda_agreement` moved the song's graph out from under
#: it (2026-08-11). REMOVED 2026-08-11: every one of those checks is closed
#: now -- three repointed to the real song's own CURRENT structure (tests 15
#: and 19), one moved to a constructed fixture because its real witness was
#: gone entirely (test 14, doctrine 94) -- so a "this is red on purpose"
#: string with nothing red left to attach it to would itself become the
#: stale claim doctrine 58 warns about. History: quality/RESULTS_CODA_SHAPE.md
#: and quality/RESULTS_COLLISION_PARTITION.md §9.

#: THE CLICHÉ DRAFT, DRAWN (2026-12-07). Until this date `CLICHE` was four
#: typed lines whose L1/L3 closed on a pair `DECLARED_CLICHES` named, cut to
#: 36 tokens on 2026-09-14 because the section profile's measured range moved
#: to 28-36 with the tokenizer correction: at 37 the pair was only a NOTE and
#: no line opened. `_cliche()` draws the draft and declares its own pair.
#: How many pairs of drawn rhyme pairs `_cliche` tries before it fails by
#: name.
CLICHE_TRIES = 20


@functools.lru_cache(maxsize=1)
def _cliche():
    """-> (lines, rc): four drawn lines rhyming ABAB, and `rc`, a `Reviser`
    whose floor declares the draft's L1/L3 pair a cliché the way a user
    would declare one (`FloorDeclaration.cliche_pairs`). `rc` shares R's
    lexicon, declarations and engine; the declared pair is all it adds.

    `CL.draw_pairs` draws rhyme pairs of lines of six to nine words that end
    on a letter (`DB._where_ending_on_a_letter`), each end word read one way
    where it ends a line (`_read_one_way`); two pairs make L1/L3 and L2/L4.
    Every premise below is read on R, which declares no pair the draft ends
    on, and a candidate that fails one is passed over and printed:

    - its four end words are four different words;
    - L2's end word shares its last stressed vowel with neither L1's nor
      L3's (`DB.different_vowel`), so L1 moved onto L2's end word no longer
      rhymes with L3 (§3), and the pivot L3 of §12's overlapping cover fails
      its group with L2;
    - it has 29 to 35 tokens as the floor counts them (`qf._tokens`): a
      declared cliché pair is a FLAG only inside the section profile's 28 to
      36, that flag is what opens L1's brief, and the margin keeps a one-word
      edit inside the range;
    - under ABAB, by the default relation and by the declared `class:RHYME`
      alike, the grade judges both mandated pairs and holds them, and no
      unmandated pair collides;
    - with no pair declared it carries no flag (`_flags`), so the one flag
      `rc` adds is the declared cliché;
    - L4's end word, called as §4 calls it, has a predictable head
      (`rc.joint_field`) holding a word other than L2's own end word, so §4
      has a word to move L2 onto.

    The fourth and fifth are the CONTROL §1 states, and the sixth is §4's;
    the first three are read off the drawn words."""
    on_a_letter = DB._where_ending_on_a_letter("6-9")
    pairs = CL.draw_pairs(
        2 * CLICHE_TRIES, "revise/cliche", "rhyme",
        lambda line: on_a_letter(line)
        and _read_one_way(CL.words_of(line)[-1]))
    abab = SC.mandate("ABAB", n_lines=4)
    declared = SC.mandate(abab, default_relation="class:RHYME")
    for at in range(CLICHE_TRIES):
        (first, third), (second, fourth) = pairs[2 * at], pairs[2 * at + 1]
        lines = [first, second, third, fourth]
        ends = [CL.words_of(line)[-1] for line in lines]
        tokens = sum(len(R.floor.qf._tokens(line)) for line in lines)
        why = None
        if len(set(ends)) < 4:
            why = "two of its end words are one word"
        elif not (DB.different_vowel(first, second)
                  and DB.different_vowel(second, third)):
            why = "L2's end word shares a last stressed vowel with L1's or L3's"
        elif not 29 <= tokens <= 35:
            why = f"it has {tokens} tokens, outside 29 to 35"
        elif any((g["pairs_judged"], len(g["violations"]),
                  len(g["collisions"])) != (2, 0, 0)
                 for g in (R.grade(lines, abab), R.grade(lines, declared))):
            why = ("the grade does not judge and hold both mandated pairs "
                   "with no collision")
        elif _flags(R.inspect(lines, abab)):
            why = f"it carries the flag(s) {_flags(R.inspect(lines, abab))}"
        if why:
            print(f"  cliché draft {at + 1} passed over: {why}")
            continue
        rc = Reviser(lex=R.lex, decl=R.decl, rdecl=R.rdecl,
                     floor=FL.SlopFloor(decl=FL.FloorDeclaration(
                         cliche_pairs=frozenset({frozenset(
                             (ends[0], ends[2]))}))))
        # `Reviser` takes no engine argument; `rc` has R's lexicon and
        # declaration, so it shares R's engine rather than build a second.
        rc._engine = R.engine
        incumbent = ends[1]
        _off, head = rc.joint_field((rc.floor.qf._endword(fourth),),
                                    exclude=(incumbent,))
        if not [w for w in head if w != incumbent]:
            print(f"  cliché draft {at + 1} passed over: L4's call has no "
                  f"head word but L2's end word")
            continue
        return lines, rc
    raise RuntimeError(f"cliché draft: none of {CLICHE_TRIES} drawn drafts "
                       f"meets its premises "
                       f"(LYRIC_DRAW_SEED={CL.seed()})")

#: The mandate song's DECLARED mandate (doctrine 94). The song's 41 lines have
#: maximal cliques that overlap, so no letter scheme represents its graph --
#: while the mandate declared here is a letter string over the two choruses.
#: The song itself is drawn (`drawn_mandate()`).
SONG_SCHEME = "XXXXXXXXXXXXABCBADCDXXXXXXXXXXXXEFGFEHGHX"
#: the same chorus return `quality/test_mandate_language.py` declares, in the
#: same notation -- L33-40 ARE L13-20. Used by test 33, whose subject is the
#: OTHER coordinate on that mandate (`scope`), so the return half is held
#: fixed and spelled the way the sibling suite spells it.
SONG_RETURN = "chorus:33-40<=13-20"

#: A drawn song whose blueprint DECLARES section function and a hook -- the
#: mandate song's blueprint declares neither, which is exactly right for a
#: pure-meter test and useless for this file's function-report tests. Its seven sections place one line to a 4/4 bar on beat 1, the two-line chorus three times
#: word for word, and the hook the chorus's first line.
HOOK_SECTIONS = (("verse1", "verse", 4), ("chorus1", "chorus", 2),
                 ("verse2", "verse", 4), ("chorus2", "chorus", 2),
                 ("bridge", "bridge", 2), ("verse3", "verse", 4),
                 ("chorus3", "chorus", 2))


def _holds(line, words):
    """True when `words` stand in `line` one after another."""
    have, k = CL.words_of(line), len(words)
    return any(have[i:i + k] == words for i in range(len(have) - k + 1))


def hook_song():
    """-> (lines, blueprint, spare): the drawn song, its blueprint as a dict,
    and the line a test puts where the hook was. Each caller gets its own
    copy of the blueprint."""
    lines, blueprint, spare = _hook_song()
    return lines, json.loads(blueprint), spare


@functools.lru_cache(maxsize=1)
def _hook_song():
    """The draw behind `hook_song`, once.

    Lines of six to twelve plain words the dictionary reads. The hook and
    the spare are a drawn rhyme pair (`CL.draw_pairs`, the partner's word
    drawn evenly and spelled differently), so a line whose end word rhymes
    with the hook's still rhymes with what replaces it. A pair is passed
    over, and printed, when the spare holds the hook's words in order. A
    drawn line is passed over, and printed, when it is the spare or one
    already kept, or holds the hook's words in order: the hook stands only
    where the chorus does. The title is two drawn end words the hook does
    not hold, as the written fixture's title was not in its hook."""
    where = CL.filter_from("6-12", is_readable=True, plain=True)
    for at, (hook, spare) in enumerate(CL.draw_pairs(
            3, "revise/hook-song/hook", relation="rhyme", where=where,
            spread=True, unlike_spelling=True), 1):
        need = CL.words_of(hook)
        if not _holds(spare, need):
            break
        print(f"  hook song: drawn pair {at} passed over, its second line "
              "holds the first's words")
    else:
        raise RuntimeError("hook song: every drawn pair's second line holds "
                           "the first's words")
    kept = [hook]
    for at, line in enumerate(CL.lines(24, "revise/hook-song", where=where),
                              1):
        if line in kept or line == spare:
            print(f"  hook song: drawn line {at} passed over, a line "
                  "already in the song or the spare")
        elif _holds(line, need):
            print(f"  hook song: drawn line {at} passed over, it holds the "
                  "hook's words")
        else:
            kept.append(line)
    chorus, rest = kept[:2], iter(kept[2:])
    lines, sections, placed, bar = [], [], [], 1
    for name, function, bars in HOOK_SECTIONS:
        texts = chorus if function == "chorus" else [next(rest)
                                                     for _ in range(bars)]
        sections.append({"name": name, "bars": bars, "start_bar": bar,
                         "function": function,
                         "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}})
        placed += [{"text": text, "bar": bar + k, "beat": 1, "duration": 4,
                    "section": name} for k, text in enumerate(texts)]
        lines += texts
        bar += bars
    title = " ".join(w["word"] for w in CL.draw_words(
        2, "revise/hook-song/title", where=lambda w: w not in need))
    blueprint = {"title": title, "hooks": [hook], "sections": sections,
                 "lines": placed}
    return tuple(lines), json.dumps(blueprint), spare

#: THE VILLANELLE, DRAWN (2026-12-07). Until this date `VILLANELLE` was
#: nineteen typed lines written for test 26. `_villanelle()` draws them in
#: the same form, `SC.REFRAIN_FORMS["villanelle"]`.
#: How many drawn villanelles `_villanelle()` tries before it fails by name.
VILLANELLE_TRIES = 8


def _drifted_inside(lines, index):
    """-> a copy of `lines` whose line `index` (from 0) has one INTERIOR
    word, the middle one of its words that is neither first nor last,
    written as the first word of the other lines, read in order, that
    differs from it under `normalise_line`: a return that no longer holds
    word for word, its first and last words unchanged. The line has at least three words
    (`_villanelle()` passes over an A1 with fewer)."""
    from quality.grid import normalise_line
    words = lines[index].split()
    if len(words) < 3:
        raise ValueError("an interior drift needs a line of three words")
    at = len(words) // 2
    donor = next(w for k, line in enumerate(lines) if k != index
                 for w in line.split()
                 if normalise_line(w) and normalise_line(w)
                 != normalise_line(words[at]))
    out = list(lines)
    out[index] = " ".join(words[:at] + [donor] + words[at + 1:])
    return out


def _drifted_first(lines, index):
    """-> a copy of `lines` whose line `index` (from 0) has its FIRST word
    written as the first word of the first other line whose first word
    differs from it under `normalise_line`: a return that no longer holds
    word for word, every later word unchanged."""
    from quality.grid import normalise_line
    words = lines[index].split()
    donor = next(line.split()[0] for k, line in enumerate(lines)
                 if k != index and line.split()
                 and normalise_line(line.split()[0])
                 != normalise_line(words[0]))
    out = list(lines)
    out[index] = " ".join([donor] + words[1:])
    return out


def _villanelle_sets_hold(a, b):
    """True when the a-lines and the b-lines each rhyme within their set:
    graded as two groups of distinct lines with no return declared, every
    pair is judged and none is violated."""
    n_a, n_b = len(a), len(b)
    sets = SC.mandate([list(range(1, n_a + 1)),
                       list(range(n_a + 1, n_a + n_b + 1))],
                      n_lines=n_a + n_b)
    g = R.grade(list(a) + list(b), sets)
    want = n_a * (n_a - 1) // 2 + n_b * (n_b - 1) // 2
    return (g["pairs_judged"], len(g["violations"])) == (want, 0)


@functools.lru_cache(maxsize=1)
def _villanelle():
    """-> (lines, a, b): nineteen drawn lines in the villanelle's form
    ('A1bA2 abA1 abA2 abA1 abA2 abA1A2'), and the seven a-lines and six
    b-lines they are made of. A1 (a[0]) stands word for word at every place
    its return names, and A2 (a[1]) the same; the other five a-lines and the
    six b-lines take one place each.

    The a-lines are seven lines on seven different end words that share
    one rhyme key (`CL.end_key`); the b-lines are six on six different
    words that share another key. The first line of each set is drawn among
    the lines whose key ends lines on enough different words, and each
    further line among the lines with that key on a word not yet used.
    Every line passes `_judged_end`.

    An attempt is passed over, and printed, when A1 has fewer than three
    words (§17b and §26 drift one of its interior words), or when the two
    sets do not rhyme
    within themselves: graded as two groups of thirteen distinct lines, with
    no return declared, all 36 pairs judged and none violated. That reads no
    return, so it does not choose by what §17b and §26 test; §26 states it
    as its CONTROL (`_villanelle_sets_hold`)."""
    judged = _judged_lines()
    end = lambda line: CL.words_of(line)[-1]  # noqa: E731
    key = lambda line: CL.end_key(line, "rhyme")  # noqa: E731
    words_of_key = collections.defaultdict(set)
    for line in judged:
        words_of_key[key(line)].add(end(line))
    m = SC.mandate(SC.REFRAIN_FORMS["villanelle"])
    a_group = next(g for g in m.groups if 1 in g)
    returns = {}
    for _i, _j, r in m.return_pairs():
        returns.setdefault(r.label, set(r.lines))

    def rhyme_set(tag, size, avoid):
        got = CL.lines(1, f"{tag}/0", where=lambda line: (
            line in judged and key(line) != avoid
            and len(words_of_key[key(line)]) >= size))
        for k in range(1, size):
            used = {end(line) for line in got}
            got += CL.lines(1, f"{tag}/{k}", min_files=1, where=lambda line: (
                line in judged and key(line) == key(got[0])
                and end(line) not in used))
        return got

    for at in range(VILLANELLE_TRIES):
        tag = f"revise/villanelle/{at}"
        a = rhyme_set(f"{tag}/a", 7, None)
        b = rhyme_set(f"{tag}/b", 6, key(a[0]))
        refrain = dict(zip(sorted(returns), a[:2]))
        rest_a, rest_b = iter(a[2:]), iter(b)
        lines = []
        for ln in range(1, m.n_lines + 1):
            label = next((lab for lab, at_lines in returns.items()
                          if ln in at_lines), None)
            lines.append(refrain[label] if label else
                         next(rest_a) if ln in a_group else next(rest_b))
        if len(a[0].split()) < 3:
            print(f"  villanelle {at + 1} passed over: A1 has fewer than "
                  f"three words")
            continue
        if not _villanelle_sets_hold(a, b):
            print(f"  villanelle {at + 1} passed over: its a-lines and "
                  f"b-lines do not each rhyme within their set")
            continue
        return tuple(lines), tuple(a), tuple(b)
    raise RuntimeError(f"villanelle: none of {VILLANELLE_TRIES} drawn "
                       f"villanelles meets its premise "
                       f"(LYRIC_DRAW_SEED={CL.seed()})")


@functools.lru_cache(maxsize=1)
def _drawn_mandate():
    bp = DB.mandate_song()
    scratch = tempfile.mkdtemp(prefix="test-revise-drawn-")
    atexit.register(shutil.rmtree, scratch, ignore_errors=True)
    path, _draft = DB.write(bp, scratch, "mandate_song")
    return tuple(line["text"] for line in bp["lines"]), path


def drawn_mandate():
    """-> (lines, blueprint path): the mandate song DRAWN
    (`quality/fixtures/drawn_blueprints.py`, `mandate_song`), with the
    written fixture's 41 places, `SONG_SCHEME`'s chorus pairs and the rest of
    its end-word web held by the dictionary, every line a seeded draw. The
    lines are a fresh list for each caller; the blueprint is written once to
    a scratch file, because the readers here take a path."""
    lines, path = _drawn_mandate()
    return list(lines), path


#: How many drawn lines `near_supplied()` tries before it fails by name.
NEAR_SUPPLY_TRIES = 12
_PLAIN = CL.filter_from(plain=True)
#: A drawn line for a draft whose words no check reads: plain, read by the
#: dictionary word for word, and ending on a word with a rhyme key, so the
#: grade judges its pair rather than refusing it.
_FILLER = CL.filter_from(plain=True, is_readable=True, keyed=True)


def _bare(line):
    """-> the line's words, lower case, joined by single spaces."""
    return " ".join(CL.words_of(line))


def _judged_end(line):
    """A `_FILLER` line whose end word the engine reads one way
    (`_read_one_way`, below), so a pair on it is JUDGED: a word whose
    readings disagree on what a relation compares leaves the pair undecided,
    and the grade refuses it rather than judging it."""
    return _FILLER(line) and _read_one_way(CL.words_of(line)[-1])


def _metered(syllables):
    """-> a draw filter: a line of exactly `syllables` syllables, every word
    read one way by the dictionary (`DB._where`), that the meter reader also
    counts at `syllables` with no word refused and none read more than one
    way. The meter reader holds readings the dictionary file does not, so
    the dictionary alone cannot promise what a bar is asked to hold."""
    by_dictionary = DB._where(syllables)

    def keep(line):
        if not by_dictionary(line):
            return False
        units = FT.read_line(_bare(line))
        return (not units.disputed and not units.refused
                and units.syllables == syllables)
    return keep


@functools.lru_cache(maxsize=1)
def _monosyllables():
    """-> {word: (stressed vowel, final coda)}: the corpus end words of one
    syllable the engine reads one way (`_read_one_way`), with their vowel and
    coda read off the dictionary."""
    out = {}
    for w in sorted({w for ws in CL._end_words().values() for w in ws}):
        if CL.syllables(w) == 1 and _read_one_way(w):
            vowel = [p[:-1] for p in CL.cmudict()[w] if p[-1].isdigit()][-1]
            out[w] = (vowel, CL.final_coda(w))
    return out


def _family_split(tag):
    """-> (call, kept, refused): a drawn call word, two drawn perfect rhymes
    of it, and two drawn words on its stressed vowel whose final consonant
    has another manner in the partition family rhyme declares
    (`quotients.MANNER`). Every word is one syllable, read one way
    (`_monosyllables`), and ends on exactly one consonant other than R: the
    engine respells a vowel before a coda R, so the dictionary's vowel would
    not be the engine's."""
    from quality.quotients import MANNER
    words = _monosyllables()
    single = {w: vc for w, vc in words.items()
              if len(vc[1]) == 1 and vc[1][0] != "R" and vc[1][0] in MANNER}
    by_rime, by_vowel = {}, {}
    for w, (vowel, coda) in single.items():
        by_rime.setdefault((vowel, coda), set()).add(w)
        by_vowel.setdefault(vowel, set()).add(w)

    def kept_of(w):
        return by_rime[single[w]] - {w}

    def refused_of(w):
        vowel, (c,) = single[w]
        return {x for x in by_vowel[vowel] if MANNER[single[x][1][0]] != MANNER[c]}

    call = CL.draw_words(1, f"{tag}/call", where=lambda w: w in single and len(
        kept_of(w)) >= 2 and len(refused_of(w)) >= 2)[0]["word"]
    kept = [d["word"] for d in CL.draw_words(
        2, f"{tag}/kept", where=kept_of(call).__contains__, min_files=1)]
    refused = [d["word"] for d in CL.draw_words(
        2, f"{tag}/refused", where=refused_of(call).__contains__, min_files=1)]
    return call, kept, refused


#: Consonants of one manner of articulation (ARPAbet). Two end words on one
#: stressed vowel whose final codas are single consonants of one class, but
#: not the same consonant, are a near rhyme by the dictionary alone.
CODA_CLASSES = (("M", "N", "NG"), ("P", "T", "K"), ("B", "D", "G"),
                ("F", "TH", "S", "SH"), ("V", "DH", "Z", "ZH"), ("CH", "JH"))


def _coda_class(word):
    coda = CL.final_coda(word)
    if not coda or len(coda) != 1:
        return None
    return next((c for c in CODA_CLASSES if coda[0] in c), None)


def _monosyllable_at(line, at):
    """True when the word at index `at` of `line` (`CL.words_of`) is a word
    of one syllable that is no small word (`WEAK_ALWAYS_V2`,
    `WEAK_NONFINAL_V2`) and that the engine reads one way
    (`_read_one_way`): a word a span holds whole."""
    import lyric_harness as _LH
    ws = CL.words_of(line)
    if not ws or not -len(ws) <= at < len(ws):
        return False
    w = ws[at]
    return (w.isalpha() and CL.syllables(w) == 1
            and w not in _LH.WEAK_ALWAYS_V2 | _LH.WEAK_NONFINAL_V2
            and _read_one_way(w))


@functools.lru_cache(maxsize=1)
def _raw_cmudict():
    """-> {word: set of readings} read straight from the staged cmudict.dict
    with no loader in between (`test_readings_seam._raw_cmudict`'s read), so
    a population this file derives rests on the file."""
    out = {}
    with open(os.path.join(HERE, "..", "cmudict.dict"), encoding="utf-8") as f:
        for line in f:
            parts = line.split("#")[0].split()
            if len(parts) < 2 or line.startswith(";;;"):
                continue
            w = parts[0].split("(")[0].lower()
            out.setdefault(w, set()).add(tuple(parts[1:]))
    return out


@functools.lru_cache(maxsize=1)
def _twin_pairs():
    """-> (homophone pairs, same-spelled rhyme pairs), each sorted, DERIVED
    from the raw cmudict.dict over the words that end a corpus line
    (`CL._end_words`), are spelled in letters alone, are no blocked word
    (`phonological_twin.BLOCKED`), have exactly ONE raw reading of ONE
    syllable, and are read one way where they end a line (`_read_one_way`).

    - a HOMOPHONE pair: two such words spelled differently whose readings
      are identical, phone for phone;
    - a SAME-SPELLED RHYME pair: two such words whose readings share the
      stressed vowel and everything after it, begin on two different
      non-empty onsets (so they are not identical rhyme), and whose spellings
      agree from their first vowel letter (a, e, i, o, u) on.

    Measured 2026-12-11: about 2,900 homophone readings and 66,500
    same-spelled rhyme pairs over the whole raw dictionary, before the
    corpus and engine filters; each pair costs a brief and a grade, so the
    section draws one of each by seed rather than running them all."""
    from quality.fixtures.phonological_twin import BLOCKED
    raw = _raw_cmudict()
    ends = {w for ws in CL._end_words().values() for w in ws}
    one = {}
    for w in sorted(ends):
        rs = raw.get(w, ())
        if (w.isascii() and w.isalpha() and w not in BLOCKED
                and len(rs) == 1):
            r = next(iter(rs))
            if sum(p[-1].isdigit() for p in r) == 1 and _read_one_way(w):
                one[w] = r
    by_reading, by_rime = {}, {}
    for w, r in one.items():
        by_reading.setdefault(r, []).append(w)
        at = next(i for i, p in enumerate(r) if p[-1].isdigit())
        first = next((i for i, c in enumerate(w) if c in "aeiou"), None)
        if at and first is not None:
            by_rime.setdefault((tuple(p.rstrip("012") for p in r[at:]),
                                w[first:]), []).append((r[:at], w))
    homophones = sorted((a, b) for ws in by_reading.values()
                        for i, a in enumerate(ws) for b in ws[i + 1:])
    rimes = sorted((a, b) for ws in by_rime.values()
                   for i, (oa, a) in enumerate(ws) for ob, b in ws[i + 1:]
                   if oa != ob)
    if not homophones or not rimes:
        raise AssertionError(f"PREMISE: {len(homophones)} homophone pairs, "
                             f"{len(rimes)} same-spelled rhyme pairs")
    return homophones, rimes


@functools.lru_cache(maxsize=None)
def _read_one_way(word):
    """True when the engine reads `word` ONE way where it ends a line: one
    reading (`end_word_readings`), not a small word that may be sung weak,
    and not an unstressed entry that has two hearings there. These are the
    words `Reviser._collides_however_sung` does not ask again: a pair of
    them collides exactly when its score reaches the cut, and a pair with a
    word read several ways collides only when every reading does."""
    from lyric_harness import (end_word_readings, weak_token,
                               sung_stressed_at_line_end)
    return (len(end_word_readings(R.lex, word)) == 1
            and not weak_token(R.lex, word, phrase_final=True)
            and not sung_stressed_at_line_end(R.lex, word))


def _engine_keys(word):
    """-> the rhyme keys of every reading the ENGINE holds for `word` where it
    ends a line (`end_word_readings`): each reading's phones from its last
    stressed vowel to the end, stress marks dropped. The engine respells a
    vowel before a coda R in every reading, and can hold readings the
    dictionary file does not, so these are read off its own lexicon."""
    from lyric_harness import end_word_readings
    keys = set()
    for phones in end_word_readings(R.lex, word):
        at = max((i for i, ph in enumerate(phones) if ph[-1:] in "12"),
                 default=None)
        if at is not None:
            keys.add(tuple(ph.rstrip("012") for ph in phones[at:]))
    return keys


@functools.lru_cache(maxsize=1)
def _near_supplied():
    lines = list(_drawn_mandate()[0])
    chorus = set(range(13, 21)) | set(range(33, 41))
    # The outro's line has a vowel run of its own and is free under
    # SONG_SCHEME, outside the chorus scope; it is the one replaced. Its
    # partners, in line order, are the other lines outside the chorus whose
    # end word ends on a single consonant of a known class and is read one
    # way (`_read_one_way`): with a word read several ways, a near rhyme the
    # dictionary sees is charged only if every reading reaches the cut.
    at = next(n for n, g in DB.MANDATE_LONE.items() if g is None)
    partners = [n for n in range(1, len(lines) + 1)
                if n not in chorus and n != at
                and _coda_class(CL.words_of(lines[n - 1])[-1])
                and _read_one_way(CL.words_of(lines[n - 1])[-1])]
    rhymes = {CL.end_key(l, "rhyme") for l in lines}
    bare = set(lines)
    passed, tries = [], 0
    for partner in partners:
        pword = CL.words_of(lines[partner - 1])[-1]
        vowels = CL.end_key(lines[partner - 1], "assonance")
        pclass, pcoda = _coda_class(pword), CL.final_coda(pword)

        # Drawn by the dictionary: a plain line whose end word has the
        # partner's vowel run and a single final consonant of the partner's
        # class but not the partner's own, that rhymes with no end word of
        # the song, and whose end word the engine reads one way, as the
        # partner's is. Its length and its other words are not held to the
        # builder's (`DB._mandate_fits` asks one dictionary reading of every
        # word): no check here reads them, and with that filter no line was
        # left at seeds 8 and 25. It is drawn from what the partner's drawn
        # word leaves, a partner draw, so the floor of files is not asked of
        # it again.
        def near_by_dictionary(l, vowels=vowels, pclass=pclass, pcoda=pcoda):
            ws = CL.words_of(l)
            return (bool(ws) and CL.end_key(l, "assonance") == vowels
                    and _coda_class(ws[-1]) == pclass
                    and CL.final_coda(ws[-1]) != pcoda
                    and CL.end_key(l, "rhyme") not in rhymes
                    and " ".join(ws) not in bare
                    and _PLAIN(l) and _read_one_way(ws[-1]))
        seen = set()
        for k in range(NEAR_SUPPLY_TRIES):
            if tries >= NEAR_SUPPLY_TRIES:
                return None, at, partner, tuple(passed)
            try:
                line = CL.lines(1, f"revise/near-supply/L{partner}/{k}",
                                min_files=1, where=near_by_dictionary)[0]
            except CL.PoolTooSmall:
                passed.append(f"L{partner}: the dictionary offers no line")
                break
            if line in seen:
                continue
            seen.add(line)
            tries += 1
            trial = list(lines)
            trial[at - 1] = " ".join(CL.words_of(line))
            rep = R.grade(trial, SONG_SCHEME)
            c = next((c for c in rep["collisions"]
                      if tuple(c["lines"]) == (partner, at)), None)
            rel = set(c["relations"]) if c else set()
            if rel & NEAR_RELATIONS and not rel & (RHYME_RELATIONS
                                                    | {"REPEAT"}):
                return tuple(trial), at, partner, tuple(passed)
            passed.append(f"L{partner}~L{at} candidate {k}: "
                          + (f"relations {sorted(rel)}" if c
                             else "no collision"))
    return None, at, None, tuple(passed)


def near_supplied():
    """-> (lines or None, place, partner, passed-over): the drawn mandate song
    with its outro line replaced so that it carries a NEAR-RELATION collision
    outside the chorus, on the outro and the first line outside the chorus,
    in line order, that a drawn candidate pairs with.

    SUPPLIED, NOT HOPED FOR. On a drawn song such a collision is the engine's
    to class, and at seeds 2, 3, 5, 14, 22, 24 and 25 of 1 to 25 there was
    none outside the chorus. The candidates are drawn by the dictionary; the
    first one the unscoped run classes as a near-relation collision is kept,
    and that choice is the CONTROL the callers name. Every candidate passed
    over is returned for printing. With none kept, `lines` is None and the
    callers fail by name, so a classifier that stops classing anything as
    near fails here rather than passing."""
    lines, at, partner, passed = _near_supplied()
    return (list(lines) if lines else None), at, partner, list(passed)


#: How many drawn L2/L4 pairs `schema_only_supplied()` tries before it fails
#: by name. About two trials in three draw a partner the grade admits on a
#: coarse relation as well; at the default seed and seeds 1 to 25 the most
#: passed over was 10.
SCHEMA_SUPPLY_TRIES = 24
#: The cover §45c grades the four-line draft under, as it graded the written
#: song: L2 with L4, L1 with L3.
FIELD_DOOR_COVER = [[2, 4], [1, 3]]


def schema_only_supplied(A):
    """-> (lines or None, passed-over): a drawn four-line draft whose L2/L4
    pair the grade accepts ONLY through a registry schema -- not on an
    admitted coarse relation -- with L4's end word in the engine's pool for
    L2's. §45c's check judges exactly such pairs, and the written song it
    read gave none (0 of 0 pooled), so the pair is supplied.

    L1 and L3 are two plain drawn lines. Each attempt draws a plain call
    line for L2 and a partner line for L4 whose end word is in the engine's
    pool for the call's and stands in a schema with it at two line ends
    (`Reviser._end_pair_schemas`). That is the only pre-screen: never the
    field (`_field_one`, `_member`), which is what the check asks about. The
    partner is drawn from what the call's word leaves, a partner draw, so the
    floor of files is not asked of it again. The first trial whose grade
    accepts L2/L4 with no admitted coarse relation and a schema named is
    kept; that choice is the CONTROL the section names. Each trial passed
    over is returned for printing."""
    fill = CL.lines(2, "revise/field-door/filler", where=_PLAIN)
    passed = []
    for k in range(SCHEMA_SUPPLY_TRIES):
        call = CL.lines(1, f"revise/field-door/call/{k}", where=lambda l: (
            _PLAIN(l) and bool(CL.words_of(l)) and l not in fill))[0]
        word = CL.words_of(call)[-1]
        pool = {c["word"] for c in A.engine.candidates(
            word, n=len(A.engine.index) + 1)["candidates"]}

        def partner(l, word=word, pool=pool, call=call):
            ws = CL.words_of(l)
            return (bool(ws) and ws[-1] in pool and l != call
                    and l not in fill and _PLAIN(l)
                    and bool(A._end_pair_schemas(word, ws[-1])))
        try:
            other = CL.lines(1, f"revise/field-door/partner/{k}",
                             min_files=1, where=partner)[0]
        except CL.PoolTooSmall:
            passed.append(f"trial {k}: no line ends on a pooled word that "
                          f"stands in a schema with the call")
            continue
        trial = [fill[0], call, fill[1], other]
        v = next(v for v in A.grade(trial, FIELD_DOOR_COVER)["verdicts"]
                 if tuple(v["lines"]) == (2, 4))
        if v["why"] is None and not v["admitted"] and v.get("schemas"):
            return trial, passed
        passed.append(f"trial {k}: the grade "
                      + ("refused L2/L4" if v["why"] is not None else
                         "admitted L2/L4 on a coarse relation"
                         if v["admitted"] else "named no schema for L2/L4"))
    return None, passed


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def _oracle_propose(rev):
    """A TEST-SIDE proposer: the words come from the test's own oracle
    (`joint_field` over the brief's calls, the incumbent excluded), because
    a brief carries no offer since 2026-10-27 (D6 on #519). It plays the
    part the mechanical stub played when it walked `brief.candidates`."""
    from quality.loop import swap_at_slot

    def propose(brief, lines, attempt, reasons=None, whole=()):
        here = set(brief.slot_groups or ()) or {
            lab for lab, _m, _c in brief.must_answer}
        calls = tuple(dict.fromkeys(
            w for lab, _, cl in brief.must_answer if lab in here
            for _, w in cl if w))
        if not calls:
            return None
        cur = rev._incumbent(list(lines), brief.line_no, brief.slot)
        offered, _head = rev.joint_field(calls, exclude=(cur,) if cur else ())
        if attempt >= len(offered):
            return None
        return swap_at_slot(brief.text, brief.slot or brief.line_no,
                            offered[attempt], lex=rev.lex)
    return propose


def test_the_loop_does_not_write():
    print("\n1. the loop grades, it never generates")
    for bad in ("generate", "write", "compose", "rewrite", "draft_line"):
        check(f"Reviser has no {bad!r} method", not hasattr(R, bad))
    lines, rc = _cliche()
    abab = SC.mandate("ABAB", n_lines=4)
    graded = [R.grade(lines, m) for m in
              (abab, SC.mandate(abab, default_relation="class:RHYME"))]
    flagged = _flags(R.inspect(lines, abab))
    check("CONTROL: with no pair declared the cliché draft carries no flag, "
          "and under ABAB, by the default relation and by the declared "
          "class:RHYME alike, both mandated pairs are judged and held with "
          "no collision",
          not flagged and all(
              (g["pairs_judged"], len(g["violations"]), len(g["collisions"]))
              == (2, 0, 0) for g in graded),
          f"flags {flagged}; " + "; ".join(
              f"{g['pairs_judged']} judged, {len(g['violations'])} violated, "
              f"{len(g['collisions'])} colliding" for g in graded))
    briefs = rc.brief(lines, "ABAB")
    check("brief() returns instructions, not text",
          all(isinstance(b, Brief) for b in briefs) and briefs)
    check("every brief is line-scoped",
          all(b.line_no >= 1 for b in briefs),
          "the loop revises flagged lines only, never the whole draft")


def test_the_brief_excludes_the_modal_region():
    print("\n2. no system word list reaches the writer (D6, 2026-10-27)")
    lines, rc = _cliche()
    b = next((x for x in rc.brief(lines, "ABAB") if x.line_no == 1), None)
    check("CONTROL: L1 is briefed, on the cliché pair its reviser declares, "
          "or the checks below read nothing",
          b is not None and any(f.code == "CLICHE_PAIR" for f in b.findings),
          sorted(f.code for f in b.findings) if b else "L1 not briefed")
    # Until 2026-10-27 this line's brief carried a ranked offer, a FORBIDDEN
    # modal head and the incumbent; the brief states the rule and the
    # findings now, never which words to use or avoid.
    check("a rhyme finding earns NO candidate field: no offer, no FORBIDDEN "
          "head, no incumbent rule, no field computed",
          b is not None and not b.candidates and not b.forbidden_modal
          and not b.forbidden_incumbent and not b.field_computed,
          f"{len(b.candidates)} offered, {len(b.forbidden_modal)} forbidden"
          if b else "L1 not briefed")
    check("...and the rule it must satisfy is still stated",
          b is not None and bool(b.must_answer) and bool(b.violated_groups),
          f"must_answer={b.must_answer}" if b else "L1 not briefed")


def test_a_revision_may_not_trade_one_defect_for_another():
    print("\n3. REJECT — fixing the flagged line by breaking another")
    before, rc = _cliche()
    # L1 moved onto L2's end word: that fixes the declared cliché on L1/L3
    # and breaks L1/L3, because L2's end word shares its last stressed vowel
    # with neither L1's nor L3's (`_cliche`'s premise).
    #
    # THE MANDATE DECLARES ITS RELATION SINCE 2026-08-25 (M-116). Under the
    # whole-vocabulary default the typed draft's broken pair STOOD IN a
    # schema ('internal rhyme' answers on a searched schwa span), so the
    # bare letter scheme stopped charging it and the rejection this section
    # exists to prove went unreachable. Declaring `class:RHYME` — the
    # narrowing route M-59 built — restores the comparator this section
    # always meant: the subject here is verify()'s trade rejection, not the
    # width of the undeclared door.
    m = SC.mandate(SC.mandate("ABAB", n_lines=len(before)),
                   default_relation="class:RHYME")
    after = list(before)
    after[0] = _swap_last(before[0], CL.words_of(before[1])[-1])
    res = rc.verify(before, after, m, targeted={1})
    check("the revision is rejected", not res["accepted"],
          "; ".join(res["reasons"])[:110])
    check("...for the TRADE: it fixes the declared cliché pair, and the "
          "L1/L3 pair it breaks is a new flag",
          any(code == "CLICHE_PAIR" for _, code in res.get("fixed", ()))
          and any(code == "SCHEME_VIOLATION"
                  for _, code in res.get("new_flags", ())),
          f"fixed {res.get('fixed')}, new flags {res.get('new_flags')}")


def test_reject_taking_the_modal_candidate():
    print("\n4. a predictable word is NOT rejected for being predictable")
    from quality.propose import verify_reason
    lines, rc = _cliche()
    # L2's call is L4's end word under ABAB, read off the draft: L2 holds,
    # so no flag opens a brief for it, and the test's own oracle ranks the
    # head.
    incumbent = CL.words_of(lines[1])[-1]
    calls = (rc.floor.qf._endword(lines[3]),)
    _off, head = rc.joint_field(calls, exclude=(incumbent,))
    modal = [w for w in head if w != incumbent]
    check("CONTROL: the internal ranking still names a most-predictable word",
          bool(modal), f"{len(head)} in the head")
    after = list(lines)
    after[1] = _swap_last(lines[1], modal[0] if modal else incumbent)
    res = rc.verify(lines, after, "ABAB", targeted={2})
    # Until 2026-10-27 RULE 3 rejected this revision before anything else
    # was asked of it (D6 on #519 removed it).
    check("moving to the most predictable word is not a rejection reason",
          "modal" not in " ".join(res["reasons"])
          and "modal_violations" not in res,
          "; ".join(res["reasons"])[:130])
    # The verdict is about the WORD whatever a rule calls it: L2 was held
    # before and is held after, so the revision may fail only for fixing
    # nothing, and it adds no flag.
    check("...and nothing else stands against it: it adds no flag, and it "
          "is accepted or refused only because nothing was fixed",
          not res.get("new_flags") and (res["accepted"] or all(
              r.startswith(verify_reason("nothing_fixed"))
              for r in res["reasons"])),
          f"new flags {res.get('new_flags')}; "
          + "; ".join(res["reasons"])[:110])


def test_reject_rewriting_untargeted_lines():
    print("\n5. REJECT — revising more than was asked")
    # The two replacements are drawn lines that are not lines of the draft;
    # no check reads their words, only that L4 changed without a target.
    lines, rc = _cliche()
    draft = {_bare(l) for l in lines}
    after = list(lines)
    after[0], after[3] = (_bare(l) for l in CL.lines(
        2, "revise/untargeted/stray",
        where=lambda l: _FILLER(l) and _bare(l) not in draft))
    res = rc.verify(lines, after, "ABAB", targeted={1})
    check("touching an untargeted line is rejected",
          not res["accepted"] and "not targeted" in " ".join(res["reasons"]),
          "; ".join(res["reasons"])[:110])


def test_reject_restructuring():
    print("\n6. REJECT — changing the shape of the draft")
    lines, rc = _cliche()
    res = rc.verify(lines, lines[:3], "ABAB", targeted={1})
    check("dropping a line is rejected", not res["accepted"],
          "; ".join(res["reasons"])[:100])


def test_reject_a_no_op():
    print("\n7. REJECT — a revision that fixes nothing")
    from quality.propose import verify_reason
    lines, rc = _cliche()
    # TARGETED SINCE 2026-12-07. With `targeted=set()` verify() refused the
    # call before it compared anything (`bad_targets`), so this check read
    # that refusal and never the no-op. L1 carries the declared cliché, so
    # a revision that targets it is one verify() answers in full.
    res = rc.verify(lines, list(lines), "ABAB", targeted={1})
    check("an unchanged draft is not accepted, and the reason is that "
          "nothing was fixed",
          not res["accepted"] and bool(res["reasons"])
          and res["reasons"][0].startswith(verify_reason("nothing_fixed")),
          "; ".join(res["reasons"])[:80])
    # The gate §7 and §9 used to reach without asserting: an empty target
    # set is refused before anything is compared, by that reason alone.
    empty = rc.verify(lines, list(lines), "ABAB", targeted=set())
    check("an empty target set is refused, and the one reason is that the "
          "targets name no line",
          not empty["accepted"]
          and empty["reasons"] == [verify_reason("bad_targets")],
          "; ".join(empty["reasons"])[:80])


def test_accept_a_real_fix():
    print("\n8. ACCEPT — a revision that fixes and breaks nothing")
    # replace the cliche rhyme with an answering word. The brief offers none
    # since 2026-10-27 (D6), so the test's own oracle supplies them:
    # `joint_field` over the brief's calls, which the system no longer shows.
    lines, rc = _cliche()
    b = next((x for x in rc.brief(lines, "ABAB") if x.line_no == 1), None)
    calls = tuple(dict.fromkeys(
        w for _, _, cl in b.must_answer for _, w in cl if w)) if b else ()
    oracle, _head = (rc.joint_field(
        calls, exclude=(CL.words_of(lines[0])[-1],)) if calls else ([], []))
    picked = None
    for w in oracle:
        trial = list(lines)
        trial[0] = _swap_last(lines[0], w)
        res = rc.verify(lines, trial, "ABAB", targeted={1})
        if res["accepted"]:
            picked = (w, res)
            break
    check("some answering word yields an accepted revision",
          picked is not None,
          f"tried {len(oracle)} oracle words" if picked is None
          else f"{picked[0]!r}: {picked[1]['reasons'][0]}")
    # Membership, not equality: the answering word can fix a note on L1 too.
    check("acceptance reports what it fixed: the declared cliché pair",
          picked is not None and (1, "CLICHE_PAIR") in picked[1]["fixed"],
          str(picked[1]["fixed"])[:80] if picked else "nothing accepted")


def test_verify_never_returns_a_score():
    print("\n9. doctrine 6 — verification is a verdict, not a number")
    lines, rc = _cliche()
    # TARGETED SINCE 2026-12-07, as §7: an empty target set was refused
    # before a verdict was built, so these keys were looked for in a
    # three-key refusal.
    res = rc.verify(lines, list(lines), "ABAB", targeted={1})
    check("CONTROL: verify() answered in full -- it compared the two drafts",
          "fixed" in res and "new_flags" in res, sorted(res))
    for k in ("score", "quality", "rating", "grade", "total"):
        check(f"no {k!r} key", k not in res)
    check("it reports reasons a caller can act on",
          isinstance(res.get("reasons"), list) and res["reasons"])


# ---------------------------------------------------------------------------
# THE MANDATE HALF
# ---------------------------------------------------------------------------


def test_no_mandate_is_a_refusal_not_a_pass():
    print("\n10. doctrine 20 — handed nothing, the loop REFUSES")
    lines, rc = _cliche()
    for fn, args in (("brief", (lines,)),
                     ("inspect", (lines,)),
                     ("grade", (lines,)),
                     ("verify", (lines, list(lines)))):
        try:
            getattr(rc, fn)(*args)
            check(f"{fn}() with no mandate refuses", False,
                  "it returned instead of refusing — a vacuous pass")
        except NoMandate as e:
            check(f"{fn}() with no mandate refuses", True, str(e)[:72])
    try:
        SC.mandate("XXXX")
        check("an all-free scheme refuses too", False)
    except NoMandate as e:
        check("an all-free scheme refuses too", True,
              "'XXXX' mandates no pair, so grading against it passes "
              "vacuously; " + str(e)[:40])
    try:
        rc.brief(lines, "ABABAB")
        check("a length mismatch refuses instead of being ignored", False,
              "the old loop dropped a wrong-length scheme in silence")
    except NoMandate:
        check("a length mismatch refuses instead of being ignored", True)


def test_every_way_of_declaring_the_same_mandate_agrees():
    print("\n11. four spellings of one requirement, one object")
    forms = {"letter string": "ABAB",
             "line groups": [[1, 3], [2, 4]],
             "RGS code": (0, 1, 0, 1),
             "Cover": SC.Cover(n_lines=4, groups=[[1, 3], [2, 4]])}
    base = None
    for name, spec in forms.items():
        m = SC.mandate(spec, n_lines=4)
        got = (m.n_lines, m.groups, m.free)
        if base is None:
            base = got
        check(f"{name} gives the same mandate", got == base, str(got))
    check("and it round-trips to the letter string it came from",
          SC.mandate("ABAB").to_letters() == "ABAB")
    m = SC.mandate(SONG_SCHEME)
    check("the song's declared 41-char scheme survives the round trip",
          m.to_letters() == SONG_SCHEME,
          f"{len(m.groups)} groups, {len(m.pairs())} mandated pairs, "
          f"{len(m.free)} free lines")
    check("X is a FREE SINGLETON and mandates nothing",
          len(m.pairs()) == 8 and len(m.free) == 25,
          "24 X lines plus L41; declaring them a rhyme class would mandate "
          "300 pairs and demand that 'mailboxes' rhyme with 'does'")


def test_an_overlapping_cover_is_gradeable():
    print("\n12. doctrine 2 — a cover with NO letter scheme, graded")
    # Every mandate in this section DECLARES `class:RHYME` since 2026-08-25
    # (M-116): the subject is the COVER SHAPE — overlap, pivots, excusal —
    # and under the whole-vocabulary default the typed draft's failing pivot
    # pair stood in a searched schema, so there was no failure left to
    # report against a named group. The declared relation restores the
    # comparator the section was written against; the shape claims are
    # untouched by which judge grades the pairs. The drawn cliché draft
    # (`_cliche`) holds L1/L3 and L2/L4 under it (the CONTROL §1 states),
    # and its L2 and L3 end words share no last stressed vowel.
    lines, rc = _cliche()
    cov = SC.Cover(n_lines=4, groups=[[1, 3], [2, 3]])
    m = SC.mandate(SC.mandate(cov, n_lines=4),
                   default_relation="class:RHYME")
    check("the cover has no letter representation",
          m.to_letters() is None and m.overlapping_lines() == [3],
          "L3 is in two groups; a letter is a property of a LINE")
    rep = rc.grade(lines, m)
    check("it is graded anyway", rep["pairs_mandated"] == 2,
          f"{rep['pairs_mandated']} mandated, "
          f"{len(rep['violations'])} violation(s)")
    check("the pivot's failure is reported AGAINST A NAMED GROUP",
          any(v["lines"] == (2, 3) and v["label"] == "B"
              for v in rep["violations"]),
          str([(v["lines"], v["label"], v["why"])
               for v in rep["violations"]]))
    b = next((x for x in rc.brief(lines, m) if x.line_no == 3), None)
    check("the brief tells the pivot it must answer EVERY group",
          b is not None and len(b.must_answer) == 2,
          "; ".join(f"{lab} {mem}" for lab, mem, _ in b.must_answer)
          if b else "L3 not briefed")
    # ~~"and says so when the conjunction is unsatisfiable" / `b.joint_conflict`
    # / "no word in the lexicon rhymes with both" of the typed pivot's two
    # calls~~ — STRUCK 2026-08-26 (`MISSING.md` M-139), and the strike is the
    # finding.
    #
    # THAT PREMISE WAS NEVER A FACT ABOUT THE LEXICON. It was a fact about the
    # pre-M-59 two-name door, which `_field_one` was still spelling four days
    # after the verdict stopped using it. MEASURED once the field asks
    # `decl.admit`: `joint_field` over the typed pivot's two calls returned
    # **14 offered, 6 forbidden** where it returned 0 and 0, and every one of
    # the twenty answered the second call at **CONSONANCE 0.850** — a tenth
    # of a point ABOVE `theta_rhyme` — while answering the first at RHYME
    # 0.910 or RIME_RICHE 1.000. So the loop had been telling writers to
    # revise their MANDATE over a conjunction the grader would have accepted.
    #
    # THE FIELD IS WIDER, NOT UNIFORMLY BETTER, and saying so is the honest
    # half: some of the twenty were words a writer can use, and some were
    # proper nouns and loanwords riding the same CONSONANCE cut. That is a
    # question about what the near relations should COST (`MISSING.md`
    # M-138's open ruling), not a reason to keep a door the verdict
    # abandoned.
    #
    # The claim is repointed rather than deleted: what this section is about
    # is that the brief can SAY the conjunction is unsatisfiable, and the
    # honest pin today is that on this fixture it is SATISFIABLE and the
    # brief offers the answer. `joint_conflict`'s own mechanism is pinned
    # where it can still fire — §19, on a constructed pair.
    # REPOINTED 2026-10-27 (D6): the brief advertises no offers at all now,
    # so the pivot is told its groups and nothing else.
    check("the pivot's brief advertises no offers and no joint search result",
          b is not None and not b.joint_conflict and not b.candidates
          and not b.forbidden_modal,
          f"{len(b.candidates)} offered, {len(b.forbidden_modal)} forbidden "
          f"for a pivot answering two groups" if b else "L3 not briefed")
    # verify() has to take the same object brief() took, or the loop is only
    # half converted and a caller has to keep a letter string around anyway.
    # The revision is §3's: L1 moved onto L2's end word.
    ok = SC.mandate(SC.mandate(SC.Cover(n_lines=4, groups=[[1, 3], [2, 4]]),
                               n_lines=4), default_relation="class:RHYME")
    after = list(lines)
    after[0] = _swap_last(lines[0], CL.words_of(lines[1])[-1])
    res = rc.verify(lines, after, ok, targeted={1})
    check("verify() accepts a Cover and reaches a verdict",
          isinstance(res.get("accepted"), bool) and res["reasons"],
          f"{'ACCEPTED' if res['accepted'] else 'REJECTED'}: "
          + "; ".join(res["reasons"])[:80])
    check("and it agrees with the letter string that means the same thing",
          res["accepted"] == rc.verify(
              lines, after,
              SC.mandate(SC.mandate("ABAB", n_lines=4),
                         default_relation="class:RHYME"),
              targeted={1})["accepted"])
    dis = Reviser(lex=R.lex, decl=R.decl, floor=rc.floor,
                  rdecl=ReviseDeclaration(overlap_rule="disjunctive"))
    dis._engine = R.engine
    # REPOINTED 2026-08-13 with the excusal fix in test 31: this check's claim
    # ("reachable, and weaker") is unchanged, but the cover it was made on —
    # [[1,3],[2,3]] — no longer excuses anything, and correctly so. L2 is in
    # exactly ONE group there, so under "answering one of your groups excuses
    # the rest" it has no other group to answer and no rest to be excused
    # from; the old rule excused the pair anyway, on the strength of L3's
    # success. The cover below adds C={2,4} so BOTH endpoints of the failing
    # pair are pivots that answer another of their own groups, which is the
    # shape the disjunctive reading actually names.
    dm = SC.mandate(
        SC.mandate(SC.Cover(n_lines=4, groups=[[1, 3], [2, 3], [2, 4]]),
                   n_lines=4), default_relation="class:RHYME")
    # DRAWN SINCE 2026-12-07: four typed end words stood here, chosen so no
    # word had two readings. The cliché draft's end words are each read one
    # way (`_read_one_way`), so the overlap rule is the one thing the two
    # graders below differ on.
    rep1 = rc.grade(lines, dm)
    rep2 = dis.grade(lines, dm)
    check("CONTROL: read conjunctively, the three-group cover's one violation "
          "is the pivot's pair with L2",
          [tuple(v["lines"]) for v in rep1["violations"]] == [(2, 3)],
          str([v["lines"] for v in rep1["violations"]]))
    check("the disjunctive reading is REACHABLE and is weaker",
          len(rep2["violations"]) < len(rep1["violations"])
          and len(rep2["excused"]) > 0,
          f"conjunctive {len(rep1['violations'])} violation(s), disjunctive "
          f"{len(rep2['violations'])} + {len(rep2['excused'])} excused — a "
          f"mandate that gets weaker the more structure you declare, which "
          f"is why it is not the default")


#: How many runs of eight lines §13 compares the two graders over.
TWO_GRADER_RUNS = 30


def test_the_group_grader_reproduces_check_scheme():
    print("\n13. the generalisation did not become a second comparator")
    # DRAWN SINCE 2026-12-07. This compared the two graders over every poem
    # of one file of one artist's text and pinned that file's own numbers;
    # the owner ruled that day that no check reads one artist's or one
    # work's text. The comparison now runs over runs of eight neighbouring
    # lines of one song, drawn by seed from the whole English collection
    # (`CL.runs`), each read as ABABCDCD. The check of that one file's
    # pinned numbers is deleted with it: its point was the file.
    lex, decl = R.lex, R.decl
    runs = CL.runs(TWO_GRADER_RUNS, 8, "test_revise/two-graders",
                   across_stanzas=True)
    a = [0, 0, 0, 0]
    b = [0, 0, 0, 0]
    differing = 0
    for run in runs:
        lines = list(run["lines"])
        cs = check_scheme(lex, lines, "ABABCDCD", decl)
        g = R.grade(lines, "ABABCDCD")
        for k, key in enumerate(("pairs_mandated", "pairs_judged",
                                 "pairs_refused")):
            a[k] += cs[key]
            b[k] += g[key]
        a[3] += len(cs["violations"])
        b[3] += len(g["violations"])
        if {(i, j) for i, j, _, _ in cs["violations"]} != \
                {v["lines"] for v in g["violations"]}:
            differing += 1
    check("CONTROL: the drawn runs were judged, some pair holds and some "
          "pair is violated, so the comparison below has both answers to "
          "compare",
          b[1] > 0 and 0 < b[3] < b[1],
          f"mandated / judged / refused / violations {b} over "
          f"{len(runs)} drawn runs")
    check("mandated / judged / refused / violations are identical", a == b,
          f"check_scheme {a}  grade {b}")
    check("not one drawn run's violation SET differs", differing == 0,
          f"{len(runs)} runs compared pair for pair")


def test_the_song_the_loop_could_not_grade():
    print("\n14. the song with no letter scheme — both paths")
    lines, _bp = drawn_mandate()
    check("41 lines", len(lines) == 41, str(len(lines)))

    # -- the LETTER path, unchanged: unaffected by the graph's overlap state
    cs = check_scheme(R.lex, lines, SONG_SCHEME, R.decl)
    check("the declared letter mandate still passes 8/8, 0 violations",
          (cs["pairs_mandated"], cs["pairs_judged"], cs["pairs_refused"],
           len(cs["violations"])) == (8, 8, 0, 0),
          f"{cs['pairs_mandated']}/{cs['pairs_judged']} judged, "
          f"{len(cs['violations'])} violations, "
          f"{len(cs['collisions'])} collisions")

    # -- the PARTITION path, reproducing it
    m = SC.mandate(SONG_SCHEME)
    rep = R.grade(lines, m)
    from quality.rhyme_types import coarse_relation_consensus
    confirmed = {tuple(c["lines"]) for c in rep["collisions"]
                 if coarse_relation_consensus(
                     R.lex, lines[c["lines"][0] - 1], lines[c["lines"][1] - 1],
                     R.decl, promote=R.decl.final_promotion,
                     relation=set(c["relations"]) or None,
                     min_score=THETA_COLLISION) is True}
    check("the partition reproduces mandated verdicts and confirmed collisions",
          (rep["pairs_mandated"], rep["pairs_judged"], rep["pairs_refused"],
           len(rep["violations"])) == (8, 8, 0, 0)
          and confirmed == {(a, b) for a, b, *_ in cs["collisions"]},
          (rep["pairs_judged"], len(confirmed), len(cs["collisions"])))

    # -- the GRAPH's own structure, WAS the real song, NOT ANY MORE.
    #
    # REPOINTED 2026-08-11. This function's own name is "the song the loop
    # could not grade" and that premise is now false: cell BA's
    # coda-identity fix (RESULTS_CODA_SHAPE.md) makes THIS song's graph
    # fully DISJOINT. `rhyme_graph(R.lex, lines, R.decl)` now reports
    # `letter_representable=True`, 6 maximal cliques, ZERO overlapping
    # nodes -- L27 ("ones") no longer clears theta=0.75 with either of its
    # former clique partners at all, so it is not in the graph, not merely
    # un-pivoted (see BACKLOG.md 1.4's own amendment). Real exemplars are
    # preferred (house style), but the exemplar is gone, so the overlap half
    # of this test moves to a constructed fixture (doctrine 94) that
    # reproduces every property the real song used to supply: an
    # overlapping graph, a non-letter-representable cover, and REPEAT edges
    # a partition-style mandate would reject. The LETTER and PARTITION
    # checks above stay on the real song -- they were never about overlap.
    # REPOINTED 2026-10-30 (M-322): ~~"tiny lights"~~. The raising reading
    # (L UI1 T S) lets lights clear with bits AND gates, so the graph became
    # one clique (AAAA). `boots` restores an overlap, now pivoting at L3.
    # Keep the three different stressed vowels over the same final cluster.
    # The fourth line is a verbatim repeat of the second.
    overlap_lines = []
    for vowel in ("UW", "EY", "IH"):
        row = CL.lines(1, "revise/overlap/" + vowel, where=lambda line:
            CL.end_key(line, "rhyme") == (vowel, "T", "S") and
            _judged_end(line), min_files=1)[0]
        overlap_lines.append(_bare(row))
    overlap_lines.append(overlap_lines[1])
    g = rhyme_graph(R.lex, overlap_lines, R.decl)
    check("its maximal cliques OVERLAP, so no letter scheme exists "
          "(constructed fixture)",
          not g["letter_representable"],
          f"{len(g['cliques'])} cliques, overlapping node(s) "
          f"{sorted(v + 1 for v in g['overlapping_nodes'])}")
    dm = R.mandate_from_graph(overlap_lines)
    check("the fixture's own clique cover is a mandate with no letter "
          "scheme",
          dm.to_letters() is None and len(dm.overlapping_lines()) >= 1,
          f"{len(dm.groups)} groups, pivots {dm.overlapping_lines()}")
    check("and it declares itself NOT INDEPENDENT of the grader",
          not dm.independent(),
          "doctrine 14 — every clique band-passes by construction, so a "
          "clean rhyme result against it is an identity, not a verdict")
    drep = R.grade(overlap_lines, dm)
    # REPOINTED 2026-10-27 (end-of-day plan, #519 6448819660): ~~the graph
    # admits REPEAT edges that a mandate rejects~~ — identical words that
    # satisfy a type (`repetition`) are not charged, so the REPEAT edges
    # are still RECORDED (`repeats`) and no longer violate.
    check("grading it is not vacuous: the REPEAT edges are recorded, and "
          "identical words that satisfy a type are not charged",
          len(drep["repeats"]) > 0 and not drep["violations"],
          f"{len(drep['violations'])} violation(s), all REPEAT: "
          + ", ".join(f"L{v['lines'][0]}/L{v['lines'][1]} "
                      f"{v['endwords'][0]!r}" for v in drep["violations"][:4]))
    ins = R.inspect(overlap_lines, dm)
    check("the brief carries the non-independence as a whole-draft finding",
          any(f.code == "MANDATE_NOT_INDEPENDENT" for f in ins["whole"]))


def test_a_derived_cover_is_independent_at_another_theta():
    print("\n15. doctrine 58 — a cover is a coordinate of the band that "
          "made it")
    lines, _bp = drawn_mandate()
    # `coda_agreement="scalar"` declared EXPLICITLY, 2026-08-11: the default
    # became `identity` (cell BA), which does not consult `theta_coda` at
    # all, so `theta_coda=0.60` alone no longer builds a different graph from
    # the shipped one -- both readings produced the literally identical 7
    # groups, which silently defeated the whole point of this test (a cover
    # that is supposed to be a coordinate of a band that no longer moves).
    loose = Reviser(lex=R.lex,
                    decl=Declaration(theta_coda=0.60, coda_agreement="scalar"),
                    floor=R.floor)
    loose._engine = R.engine
    old = loose.mandate_from_graph(lines, origin="cliques at theta_coda=0.60")
    strict = R.grade(lines, SC.mandate(old.to_cover(), n_lines=len(lines),
                                       source="declared",
                                       origin="the theta_coda=0.60 cover, "
                                              "graded at the shipped 0.80"))
    check("the structure the song had under the OLD band does not hold "
          "under the shipped one",
          len(strict["violations"]) > 0,
          f"{len(old.groups)} groups derived at theta_coda=0.60, "
          f"{strict['pairs_mandated']} mandated pairs, "
          f"{len(strict['violations'])} violation(s) at theta_coda="
          f"{R.decl.theta_coda}")
    # THE COVERS ARE COMPARED, NOT THEIR SIZES. The written song's two covers
    # differed in their number of groups; a drawn song's can hold the same
    # number of different groups (11 and 11 at seed 1, 10 and 10 at seed 6),
    # and a count that matches is not a cover that matches.
    shipped = R.mandate_from_graph(lines)
    loose_set = {frozenset(g) for g in old.groups}
    shipped_set = {frozenset(g) for g in shipped.groups}
    check("so a derived cover IS independent evidence once the band moves",
          loose_set != shipped_set,
          f"{len(old.groups)} groups (loose, scalar) vs "
          f"{len(shipped.groups)} (shipped, identity), "
          f"{len(loose_set ^ shipped_set)} group(s) in one cover only — "
          f"the cover is a coordinate of theta_coda UNDER THE SCALAR "
          f"READING, not a property of the song. `coda_agreement=identity` "
          f"(the shipped default since 2026-08-11) makes theta_coda inert, "
          f"which is why `coda_agreement` has to be declared explicitly "
          f"above for this comparison to mean anything.")


def test_findings_are_not_printed_six_times():
    """BACKLOG 1.5. A floor `Finding` carries one entry in `locations` per
    PAIR it was found on, and `inspect()` fans it out per entry -- so a line
    standing in six shared-suffix pairs got the identical SHARED_SUFFIX
    paragraph six times. That does not hide a finding; it hides the OTHER
    findings underneath it.

    THIS TEST USED TO PROVE NOTHING, and the repair is the population rather
    than the assertion. It ran over the written mandate song and asked
    whether any brief repeated a finding. Measured 2026-08-21: no floor
    finding on that song repeats a line at ALL, and SHARED_SUFFIX is not
    emitted there -- so the answer was "no" for want of anything that could
    have said "yes" (doctrine 20). `SUFFIX_PILEUP` is a draft where the
    defect reproduces, and check 1 REFUSES if it ever stops reproducing.

    WHAT THIS CAN AND CANNOT CATCH, measured rather than assumed. There are
    TWO guards and they are REDUNDANT -- `dict.fromkeys(f.locations)` in the
    fan-out loop, and the `seen` bucket inside `add()`. Disabling either one
    alone changes NOTHING on this witness (1 block per line either way);
    disabling BOTH gives 5/4/3/2/1 blocks, the original defect exactly. So no
    test can kill a single-guard mutation here, this one included, and that
    is a property of the code and not a gap in the test. It is written down
    because the reverse inference is the dangerous one: a green suite after
    deleting one guard is NOT evidence the other is unnecessary, and the pair
    must not both go.
    """
    print("\n16. BACKLOG 1.5 — one finding, once")

    # 1. THE WITNESS IS REAL. Named first, so this section fails loudly if the
    #    floor stops producing a repeated-location finding instead of quietly
    #    going green over an empty set.
    m_p = SC.mandate(SUFFIX_PILEUP_SCHEME)
    fl_p, pseudo_p = R._floor_for(m_p)
    fits = DB._where_ending_on_a_letter()
    candidates = CL.lines(120, "revise/suffix-pileup",
                          lambda line: line.lower().endswith("ing") and fits(line)
                          and CL.spelled_end(CL.words_of(line)[-1]) == "ing")
    rejected = []
    for start in range(0, len(candidates) - 4, 5):
        five = candidates[start:start + 5]
        end = CL.words_of(five[1])[-1]
        for other in candidates:
            if other not in five and CL.words_of(other)[-1] == end:
                break
        else:
            continue
        SUFFIX_PILEUP = five + [other]
        raw = fl_p.check(SUFFIX_PILEUP, pseudo_p)
        fan = {f.code: list(f.locations) for f in raw}
        locations = fan.get("SHARED_SUFFIX", [])
        multiplicity = max(map(locations.count, locations), default=0)
        codes_at = {}
        for finding in raw:
            for n in finding.locations:
                codes_at.setdefault(n, set()).add(finding.code)
        if multiplicity >= 4 and any(len(cs) >= 2 for cs in codes_at.values()):
            break
        rejected.append((multiplicity, codes_at))
    else:
        raise AssertionError(f"PREMISE: suffix fan-out and two codes: {rejected}")
    ss = fan.get("SHARED_SUFFIX", [])
    worst = max((ss.count(x) for x in set(ss)), default=0)
    check("the witness still reproduces the fan-out: one SHARED_SUFFIX "
          "finding whose locations name a single line many times",
          worst >= 4,
          f"SHARED_SUFFIX.locations={ss} — line {max(set(ss), key=ss.count) if ss else None} "
          f"appears {worst}x over {len(m_p.pairs0())} mandated pairs")

    # 2. ...and a writer is handed it ONCE.
    per_line = {}
    for b in R.brief(SUFFIX_PILEUP, SUFFIX_PILEUP_SCHEME):
        per_line[b.line_no] = sum(1 for f in b.findings
                                  if f.code == "SHARED_SUFFIX")
    over = {ln: n for ln, n in per_line.items() if n > 1}
    check("...but every brief prints it exactly once — with both guards "
          "disabled this line reads 5, 4, 3, 2, 1",
          not over, f"blocks per line: {per_line}")

    # 3. The dedupe must not be a silencer. Two DIFFERENT findings on one
    #    line both survive, or the fix has become its own information loss --
    #    the same control `test_spans.py` holds the print-layer guard to.
    codes = {ln: {f.code for f in b.findings}
             for b in R.brief(SUFFIX_PILEUP, SUFFIX_PILEUP_SCHEME)
             for ln in [b.line_no]}
    multi = [ln for ln, cs in codes.items() if len(cs) > 1]
    check("CONTROL: a line carrying findings of DIFFERENT codes keeps all of "
          "them — this collapses duplicates, not findings",
          bool(multi),
          f"line(s) with >1 distinct code: {multi or 'none'} "
          f"({ {ln: sorted(cs) for ln, cs in codes.items()} })")

    # 4. The original global invariant, kept: nothing anywhere in the shipped
    #    song repeats either. This one CAN go vacuous, so it says so.
    lines, _bp = drawn_mandate()
    briefs = R.brief(lines, SONG_SCHEME)
    dupes = []
    for b in briefs:
        keys = [(f.code, f.message, f.evidence, tuple(f.locations))
                for f in b.findings]
        if len(keys) != len(set(keys)):
            dupes.append(b.line_no)
    check("and no brief on the shipped song repeats an identical finding "
          "(a WEAK check by construction — no finding on that draft repeats "
          "a line, so it is a smoke test, not the proof; checks 1-2 are)",
          not dupes,
          f"lines with duplicates: {dupes}" if dupes else
          f"{sum(len(b.findings) for b in briefs)} findings over "
          f"{len(briefs)} flagged line(s)")


def test_x_is_not_a_rhyme_class_in_the_floor_either():
    print("\n17. the fourth site of the X-is-a-class defect")
    lines, _bp = drawn_mandate()
    m = SC.mandate(SONG_SCHEME)
    fl, pseudo = R._floor_for(m)
    check("the floor is handed the MANDATE's pairs, not the letters",
          fl._pairs(lines, pseudo) == m.pairs0() and len(m.pairs0()) == 8,
          f"{len(m.pairs0())} pairs — the 8 the mandate declares")
    from quality.features import QualityFeatures
    raw = QualityFeatures.pairs_from_scheme(SONG_SCHEME)
    check("the unowned site still has the defect, and is named not hidden",
          len(raw) == 308,
          f"features.pairs_from_scheme groups by CHARACTER, so it reads the "
          f"24 X lines as one class and returns {len(raw)} pairs for a "
          f"mandate of 8. Not fixed here (quality/features.py is not this "
          f"cell's file); routed around, and reported.")
    b = [x for x in R.brief(lines, SONG_SCHEME) if x.line_no == 5]
    check("so nothing is briefed to rhyme L5, a line the mandate leaves free",
          not b or not any(mem for _, mem, calls in b[0].must_answer
                           if 1 in mem),
          "L5 is declared free; it answers nothing")


def test_a_declared_return_is_not_slop():
    """17b. the floor charged the writer for obeying the mandate.

    NOTHING PINNED THIS, WHICH IS WHY IT SHIPPED. `_floor_for` handed the
    slop floor `m.pairs0()`, and on every path a writer actually uses the
    declared return pairs are IN pairs0 -- an A-1 mark carries a rhyme letter
    so `to_mandate` builds groups from `blocks(self.code)`, and `--returns=`
    passes one group list as both `groups` and `returns`. So the floor read a
    correct refrain as a word rhyming with itself.
    """
    print("\n17b. a declared RETURN is the requirement, not the slop")
    lines = list(_villanelle()[0])
    m = SC.mandate(SC.REFRAIN_FORMS["villanelle"])
    fl, pseudo = R._floor_for(m)

    rp = list(m.return_pairs())
    check("the villanelle's refrain pairs are IN pairs0 — this is the leak",
          len(rp) == 12 and len(m.pairs0()) == 93,
          f"{len(m.pairs0())} rhyme pairs, {len(rp)} of them declared returns")
    check("and the floor is handed pairs0 MINUS them",
          len(fl._pairs(lines, pseudo)) == 81,
          f"93 - 12 = {len(fl._pairs(lines, pseudo))}. Both the numerator and "
          f"the denominator: the returns were also inflating `npairs`, which "
          f"is what every real radif is licensed against.")

    found = fl.check(lines, pseudo)
    rep = [f for f in found if f.code == "REPEAT_IN_VERSE"]
    check("a formally PERFECT villanelle draws no REPEAT_IN_VERSE",
          not rep,
          f"{[(f.severity, f.evidence[:60]) for f in rep]} — before this was "
          f"subtracted the shipped code produced 1 ('carried by 6 of 93 "
          f"pairs, under the declared 50% needed to read it as a refrain'), "
          f"and before the 2026-08-14 severity split it was a FLAG."
          if rep else "0 — it was 1, reading the refrain as slop")

    check("the layer that DOES understand identity agreed all along",
          list(m.returns_check(lines)) == [],
          "returns_check() is empty on this draft: the returns are perfect. "
          "Two layers, one draft, opposite verdicts — and the one that was "
          "wrong is the one that does not know what a refrain is.")

    # THE OTHER HALF, WITHOUT WHICH THIS IS JUST A MUTED CHECK. Removing a
    # false charge is only correct if the true one survives.
    # L6, an A1 return, with one interior word changed, its first and last
    # words kept.
    broken = _drifted_inside(lines, 5)
    m2 = SC.mandate(SC.REFRAIN_FORMS["villanelle"])
    kinds = [k for _, _, _, k, _ in m2.returns_check(broken)]
    check("a DRIFTED return is still caught, by the layer that owns it",
          bool(kinds),
          f"{sorted(set(kinds))} — one interior word changed and the refrain "
          f"requirement fails, so the subtraction removed a false charge "
          f"without removing a true one.")
    # The same return with its FIRST word changed and every later word kept:
    # a comparison that skips a line's first word passes the drift above
    # only if it also reads the interior, so the two are separate cases.
    first = m2.returns_check(_drifted_first(lines, 5))
    check("...and a return whose first word drifted is caught too, on that "
          "line",
          any(6 in (i, j) for _label, i, j, _kind, _msg in first),
          str([(i, j, kind) for _label, i, j, kind, _msg in first][:3]))


def test_the_field_is_the_graders_own_field():
    print("\n18. doctrine 94 — the brief and the verdict ask the same question")
    from lyric_harness import admits, admit_is_default, best_score
    lines, _bp = drawn_mandate()
    m = R.mandate_from_graph(lines)
    bad, by_schema, tot = [], [], 0
    for b in R.brief(lines, m):
        calls = [w for _, _, cl in b.must_answer for _, w in cl]
        calls = [c for c in dict.fromkeys(calls) if c]
        # The brief carries no offer since 2026-10-27 (D6); the internal
        # field it was built from is held to the grader's door instead.
        for w in (R.joint_field(tuple(calls))[0] if calls else ()):
            tot += 1
            for c in calls:
                ax, wa = R._word_anchors(c)
                ay, wb = R._word_anchors(w)
                # `R.decl.admit`, NOT the omitted default — REPAIRED
                # 2026-08-26 (`MISSING.md` M-139). This section is NAMED
                # "the brief and the verdict ask the same question" and it
                # asked the verdict's question at the PRE-M-59 door, so it
                # was ASSERTING THE DEFECT: the field was correct only while
                # it stayed two-name, and a repair that widened it to the
                # grader's own door turned this check RED. Fourth instance
                # of the shape M-59 recorded in `test_homeoteleuton.py` §5.
                if admits(best_score(ax, ay, R.decl, wa, wb),
                          R.decl.theta_rhyme,
                          relations=frozenset(R.decl.admit)):
                    continue
                # AND THE SCHEMA HALF OF THE SAME DOOR — REPAIRED 2026-09-28.
                # Since M-116 a default group is also satisfied by any schema
                # the two line ends stand in, and the menu offers those words
                # (`_offerable`). This check passed only while the screen's
                # scan limit stopped before the menu reached them; with the
                # limit removed the menu offered `frame`/`uranium`, which
                # `grade()` accepts by `assonance` and `subtractive rhyme`.
                # They are counted apart from the rhyme-door words (doctrine
                # 79) and a sample is re-graded below through `grade()`.
                if admit_is_default(R.decl) and R._end_pair_schemas(c, w):
                    by_schema.append((b.line_no, c, w))
                    continue
                bad.append((b.line_no, c, w))
                break
    check("no word in the internal field is one the grader would reject",
          tot > 0 and not bad,
          f"{tot} words offered across the song's flagged lines, "
          f"{len(bad)} that `grade()` calls a non-rhyme, "
          f"{len(by_schema)} (call, word) pair(s) held by a schema alone"
          + (f" -- e.g. {bad[:4]}" if bad else ""))
    # THE SCHEMA HALF, ASKED OF `grade()` ITSELF: the predicate above is the
    # menu's own, so a word it passes by schema is put on a real two-line
    # draft under a plain `AA` mandate and must draw no violation.
    regraded = []
    for c, w in list(dict.fromkeys((c, w) for _l, c, w in by_schema))[:3]:
        g = R.grade([f"the line that ends on {c}", f"the line that ends on {w}"],
                    SC.mandate("AA", n_lines=2))
        regraded.append((c, w, len(g["violations"])))
    check("every schema-held word re-graded through `grade()` draws no violation",
          all(n == 0 for _c, _w, n in regraded),
          f"{regraded}" if regraded else
          "no word on this song's menus was held by a schema alone")
    # THE FAILING CASE, constructed. A positive-case suite cannot find a rule
    # that is too generous, so the pre-fix predicate is run here on purpose.
    # UNDER THE DOOR THAT HAD THE DEFECT — 2026-08-22. This ran on `R.decl`,
    # whose `admit` widened to all four relations on the owner's ruling, and
    # the leak went to ZERO: not because the pre-fix predicate stopped
    # leaking, but because the words it leaks are ASSONANCE and CONSONANCE
    # partners and the grader now ACCEPTS those. A demonstration of a
    # historical defect has to run in the world that had it, and narrowing
    # `admit` is a declared move — the useful direction, and exactly the one
    # a cell wanting perfect rhyme only would take. `RHYME_RELATIONS` is
    # imported rather than spelled, so this cannot drift from the constant it
    # names (doctrine 1).
    import dataclasses as _dc
    scal = Reviser(lex=R.lex,
                   decl=_dc.replace(R.decl,
                                            admit=tuple(sorted(
                                                RHYME_RELATIONS))),
                   floor=R.floor,
                   rdecl=ReviseDeclaration(field_band="scalar",
                                           field_depth=200))
    scal._engine = R.engine
    # THE DEMONSTRATION MANDATE DECLARES `class:RHYME` SINCE 2026-08-25
    # (M-116): under the whole-vocabulary default the derived cover's
    # failing pairs are satisfied by searched schemas, so no brief carried
    # a candidate field and the leak count was 0 VACUOUSLY — a
    # demonstration examining nothing (doctrine 48). The declared relation
    # keeps the flagged lines flagged; the leak is then measured on a
    # field that exists (23 words on this fixture, > 0 being the pin).
    # The production arm above still checks every offered word on the full
    # song. The historical scalar arm isolates one failing pair: rescoring
    # the complete song with that retired generator exhausted CI's 20m wall.
    # Both raw rejected hints and nonempty filtered offers are required.
    # Use the historical scalar call's phonemes and a different stressed
    # vowel in the other line. The scalar and filtered lists below are
    # measured on the same word this pair actually asks about.
    control = []
    for phones in (("L", "AY1", "T"), ("D", "AO1", "R")):
        control.append(_bare(CL.lines(1, "revise/scalar/" + "-".join(phones),
            where=lambda line: _FILLER(line) and
            tuple(CL.cmudict().get(CL.words_of(line)[-1], ())) == phones,
            min_files=1)[0]))
    call = CL.words_of(control[0])[-1]
    m_scal = SC.mandate("AA", n_lines=2, default_relation="RHYME")
    raw_rejected = []
    for w in scal._field_one(call):
        ax, wa = scal._word_anchors(call)
        ay, wb = scal._word_anchors(w)
        # `relations=` the DECLARED door: omitted, `admits` now means every
        # admittable relation, which is not the door this arm narrows to.
        if not admits(best_score(ax, ay, scal.decl, wa, wb),
                      scal.decl.theta_rhyme,
                      relations=frozenset(scal.decl.admit)):
            raw_rejected.append(w)
    check("the legacy scalar generator still produces hints outside the declared rhyme door",
          bool(raw_rejected), raw_rejected[:8])
    offered_count = 0
    leak = 0
    for b in scal.brief(control, m_scal):
        offered_count += len(b.candidates)
        calls = [w for _, _, cl in b.must_answer for _, w in cl]
        calls = [c for c in dict.fromkeys(calls) if c]
        for w in b.candidates:
            for c in calls:
                ax, wa = scal._word_anchors(c)
                ay, wb = scal._word_anchors(w)
                if not admits(best_score(ax, ay, scal.decl, wa, wb),
                              scal.decl.theta_rhyme):
                    leak += 1
                    break
    # REPOINTED 2026-10-27 (D6 on #519): no band offers through the brief
    # now, so the scalar hints above cannot reach a writer at all.
    check("the brief offers nothing even on the legacy scalar band, so no "
          "rejected hint can leak",
          leak == 0 and offered_count == 0,
          f"field_band='scalar', field_depth=200 offers {offered_count} words, {leak} of which the "
          f"grader rejects after the final declared-relation filter. Legacy "
          f"scalar hints no longer bypass that filter when explicitly requested.")


def test_no_joint_candidate_was_a_coordinate_of_a_literal():
    print("\n19. doctrine 58 — 'the mandate needs revising' was a constant")
    from lyric_harness import admits, best_score
    lines, _bp = drawn_mandate()
    m = R.mandate_from_graph(lines)
    # REPOINTED 2026-08-11 after cell BA's coda-identity fix changed which
    # words band-pass: `does` was a FIFTH call word answering a cross-group
    # PIVOT at L14 that no longer exists (the song's graph is fully disjoint
    # now — see test 14's own note). L14's own group did not change, though
    # — it is still lines (14,16,26,34,36), end words five/drive/of/alive —
    # so the four words IT ACTUALLY MANDATES still reproduce the same shape
    # this test exists to show, and remain a real exemplar rather than a
    # constructed one.
    calls = ["five", "drive", "of", "alive"]              # L14's own group
    old = Reviser(lex=R.lex, decl=R.decl, floor=R.floor,
                  rdecl=ReviseDeclaration(field_band="scalar",
                                          field_depth=200))
    old._engine = R.engine
    o_old, f_old = old.joint_field(calls)
    check("at the old undeclared depth the conjunction looked unsatisfiable",
          not o_old and not f_old,
          "joint_field(['five','drive','of','alive']) was empty, and "
          "the brief printed NO JOINT CANDIDATE -- 'the mandate, not the "
          "line, is what needs revising'")
    o_new, f_new = R.joint_field(calls)
    joint = sorted(set(o_new) | set(f_new))
    check("over the complete pool it is satisfiable, and by real words",
          len(joint) >= 6,
          f"{len(joint)} words answer all four calls: {joint[:8]}")
    for w in joint:
        for c in calls:
            ax, wa = R._word_anchors(c)
            ay, wb = R._word_anchors(w)
            # `R.decl.admit` — THIRD INSTANCE OF THE SAME DEFECT IN THIS FILE
            # (`MISSING.md` M-139), after §12's premise and §18's invariant.
            # A check that verifies the field against a door the verdict
            # abandoned on 2026-08-22 passes exactly while the field is
            # broken, which is what all three were doing.
            # THE GRADER'S DEFAULT PREDICATE IS EVERY RELATION: an admitted
            # coarse relation at its cut, or a registry schema at the two
            # line ends (`Reviser._offerable`, the field's own predicate).
            if not R._offerable(c, w, best_score(ax, ay, R.decl, wa, wb)):
                FAILURES.append("joint field member fails the grader")
                break
    check("every one of them passes the grader against every call",
          "joint field member fails the grader" not in FAILURES,
          "so the emptiness was a property of `n=200`, not of the lexicon")
    # The written song's L14 and L16 ended on a pair this file declares a
    # cliche (`DECLARED_CLICHES`), and that declaration was L14's one brief.
    # The drawn song's L14 and L16 rhyme by the dictionary; their end words
    # are declared the same way here, or the check below reads no brief.
    declared = DECLARED_CLICHES | {frozenset(
        CL.words_of(lines[n - 1])[-1] for n in (14, 16))}
    rc = Reviser(lex=R.lex, decl=R.decl, floor=FL.SlopFloor(
        decl=FL.FloorDeclaration(cliche_pairs=declared)))
    # `Reviser` takes no engine argument. `rc` has R's lexicon and
    # declaration, so it shares R's engine rather than build a second one.
    rc._engine = R.engine
    b = [x for x in rc.brief(lines, m) if x.line_no == 14]
    check("CONTROL: L14 is briefed, on the cliche pair it ends on, or the "
          "check below reads nothing",
          b and any(f.code == "CLICHE_PAIR" for f in b[0].findings),
          sorted(f.code for f in b[0].findings) if b else "L14 not flagged")
    # REPOINTED 2026-10-27 (D6): the brief names no field at all now, and
    # still never blames the mandate.
    check("and the brief at L14 neither blames the mandate nor names a field",
          not b or (not b[0].joint_conflict and not b[0].candidates
                    and not b[0].forbidden_modal),
          f"L14 offered {b[0].candidates}, forbidden "
          f"{b[0].forbidden_modal}" if b else "L14 not flagged")
    check("every brief prints the coordinates its counts are relative to",
          all("field_depth=" in x.field_declaration
              and "field_band=" in x.field_declaration
              for x in R.brief(lines, m)),
          R.field_declaration())


def test_the_four_rejections_on_the_songs_own_shape():
    print("\n20. doctrine 47/94 — the four rejections, on 41 real lines")
    # REPINNED 2026-11-20 (owner's ruling: a word may rhyme with itself).
    # This section's fault is the L13/L33 REPEAT, which no setting charges as
    # identity any more. The four rejections are verify()'s control flow, so
    # the induced subdraft below declares `schema:perfect rhyme`, a named
    # type whose own rule needs different onsets: the same word fails it.
    lines, _bp = drawn_mandate()
    # DECLARES `class:RHYME` SINCE 2026-08-25 (M-116): the NET-NEGATIVE
    # case rewrites L33 to end on a word that rhymes with nothing in its
    # group (on the written song, a typed one), and under the whole-vocabulary
    # default that broken pair stands in a searched schema, so the trade
    # this section exists to reject was ACCEPTED. The four rejections are
    # verify()'s control flow, not the width of the undeclared door; the
    # declared relation restores the comparator they were proven against.
    m = SC.mandate(R.mandate_from_graph(lines),
                   default_relation="class:RHYME")

    def sub(idx, text):
        a = list(lines)
        a[idx - 1] = text
        return a

    res = R.verify(lines, [l for i, l in enumerate(lines) if i != 40],
                   m, targeted=[33])
    check("RESTRUCTURE — 41 lines in, 40 out, rejected",
          not res["accepted"] and "line count changed" in res["reasons"][0],
          res["reasons"][0][:100])

    # Two drawn lines, none of the song's own, set in place of L33 and L41.
    plain = CL.filter_from(plain=True)
    new33, new41 = CL.lines(2, "revise/four-rejections/stray", where=lambda l: (
        plain(l) and " ".join(CL.words_of(l)) not in lines))
    stray = sub(33, new33)
    stray[40] = new41
    res = R.verify(lines, stray, m, targeted=[33])
    check("STRAY — L41 rewritten while only L33 was targeted, rejected",
          not res["accepted"] and "not targeted" in " ".join(res["reasons"]),
          res["reasons"][0][:100])

    # (The full-song edit was refused here at the candidate-work admission
    # limit until the owner deleted that limit 2026-09-28; the induced
    # subdraft below is what these rejections are proven on.)

    # Keep the real target's entire rhyme group, repeat partner and stray-line
    # control, with the original texts and relation. This admitted induced
    # subdraft reaches the modal/net-negative/acceptance rules themselves.
    #
    # THE GROUP IS THE BUILDER'S, NOT THE GRAPH'S. On the written song the
    # graph's group holding L33 was L13, L17, L33 and L37: one rhyme family
    # and its two returns. The drawn song keeps that family by dictionary
    # key, but the graph joins on its own graded band, so it also joins
    # drawn end words of other families that are near rhymes or share a
    # vowel run, into groups of 4 to 12 lines that differ by seed. Here the
    # group is read off the builder's tables: the family L33 returns, with
    # its returns. The graph is still held to it: the derived group that
    # holds L33 must contain it.
    fam = next(f for f in DB.MANDATE_FAMILIES.values()
               if any(DB.MANDATE_RETURNS[33] in member for member in f))
    own = {n for member in fam for n in member}
    group = sorted(own | {r for r, src in DB.MANDATE_RETURNS.items()
                          if src in own})
    derived = [set(g) for g in m.groups if 33 in g]
    check("the engine's derived group that holds L33 contains the builder's "
          "family and its returns",
          any(set(group) <= g for g in derived),
          f"builder {group}; derived {[sorted(g) for g in derived]}")
    groups = [group]
    source_lines = sorted({13, 33, 41} | set(group))
    remap = {ln: i + 1 for i, ln in enumerate(source_lines)}
    lines = [lines[ln - 1] for ln in source_lines]
    m = SC.mandate([[remap[ln] for ln in g] for g in groups],
                   n_lines=len(lines),
                   default_relation="schema:perfect rhyme")
    target = remap[33]
    b33 = next(x for x in R.brief(lines, m) if x.line_no == target)
    prefix = lines[target - 1].rsplit(" ", 1)[0]

    # The brief carries no field since 2026-10-27 (D6); the test's own
    # oracle reads the internal ranking over the brief's calls.
    # The repeat stands as a SCHEME_VIOLATION on the L13/L33 pair: under
    # perfect rhyme the same word is not a rhyme of itself. verify() accepts
    # and rejects on FLAGS, so the control holds the flags; a note the drawn
    # words carry (a stock cliche pair at seed 22, a shared spelled suffix at
    # seed 38) is printed and judged nothing.
    stand = {(f.code, tuple(sorted(f.locations))) for f in b33.findings
             if f.severity == "flag"}
    notes = sorted({f.code for f in b33.findings if f.severity != "flag"})
    check("CONTROL: on the subdraft, L33's one flagged fault is its repeat "
          "of L13, so each edit below is judged against that one fault",
          stand == {("SCHEME_VIOLATION", (remap[13], target))},
          f"flags {sorted(stand)}; notes {notes}")
    calls33 = tuple(dict.fromkeys(
        w for _, _, cl in b33.must_answer for _, w in cl if w))
    incumbent = R.floor.qf._endword(lines[target - 1])
    oracle33, head33 = R.joint_field(calls33, exclude=(incumbent,))
    modal = [w for w in head33 if w != incumbent]
    check("L33's internal ranking still names a most-predictable word",
          bool(modal), str(head33))
    res = R.verify(lines, sub(target, f"{prefix} {modal[0]}"),
                   m, targeted=[target])
    # Was "MODAL — ... rejected" until RULE 3 was removed (D6).
    check("MODAL — L33 takes the first word of that head, and it is NOT "
          "rejected for being predictable",
          "modal_violations" not in res
          and not any("modal" in r for r in res["reasons"]),
          res["reasons"][0][:120])

    # A drawn word that answers none of L33's partners, chosen by the
    # dictionary alone: one reading, and neither its rhyme nor its vowel run
    # is the group's (on the written song this word was typed).
    key = CL.end_key(lines[target - 1], "rhyme")
    vowels = CL.end_key(lines[target - 1], "assonance")
    ends = {CL.words_of(l)[-1] for l in lines}
    stranger = CL.draw_words(1, "revise/four-rejections/net-negative",
                             where=lambda w: (
                                 w not in ends and DB.one_reading(w)
                                 and CL.end_key(w, "rhyme") not in (None, key)
                                 and CL.end_key(w, "assonance") != vowels)
                             )[0]["word"]
    res = R.verify(lines, sub(target, f"{prefix} {stranger}"),
                   m, targeted=[target])
    # The drawn word answers none of L33's mandated partners, so this is a
    # genuine NET-NEGATIVE: fixing the L13/L33 REPEAT this way breaks
    # SCHEME_VIOLATION on TWO separate mandated pairs at once (L33 answers
    # more than one call word) -- a real flag, not the unmandated
    # SCHEME_COLLISION note the gate no longer blocks on (doctrine 7).
    check("NET-NEGATIVE — L33 fixes its REPEAT and breaks its own rhyme "
          "group, rejected",
          not res["accepted"]
          and "new flagged finding" in " ".join(res["reasons"])
          and res.get("new_flags"),
          f"fixed {len(res.get('fixed', []))}, new_flags "
          f"{res.get('new_flags')}: " + res["reasons"][0][:110])

    # and the ACCEPT, so none of the above is an always-reject.
    # THE ANSWERING WORDS ARE DRAWN BY THE DICTIONARY. On the written song
    # the internal field's own words included perfect rhymes of the group;
    # on a drawn song its words can all be near rhymes, which the declared
    # perfect rhyme refuses (all 24 at seeds 11, 19 and 23 of 1 to 25). So
    # the answer is a drawn word on the group's own rhyme, with an onset of
    # its own and none of the subdraft's end words. It is drawn from what
    # the group's drawn rhyme leaves, a partner draw, so the floor of files
    # is not asked of it again; at seed 23 that leaves one word.
    partners = {CL.words_of(lines[remap[n] - 1])[-1] for n in (13, 17)}
    try:
        answer = CL.draw_words(
            1, "revise/four-rejections/accept", min_files=1,
            where=lambda w: (w not in ends and DB.one_reading(w)
                             and CL.end_key(w, "rhyme") == key
                             and CL.onset(w) not in {CL.onset(p)
                                                     for p in partners})
        )[0]["word"]
    except CL.PoolTooSmall as empty:
        # A drawn rhyme with no other word to offer fails here, by name,
        # rather than ending the section without a check.
        answer, why = None, f"no drawn word to try: {empty}"
    if answer is not None:
        r2 = R.verify(lines, sub(target, f"{prefix} {answer}"),
                      m, targeted=[target])
        why = f"{answer!r}: {r2['reasons'][0]}"
    check("ACCEPT — an answering word is accepted, so the loop is not "
          "an always-reject",
          answer is not None and r2["accepted"], why)


def test_what_the_loop_can_say_on_the_declared_mandate():
    print("\n21. the mandate the song was WRITTEN to — what comes out")
    import json
    lines, song_bp = drawn_mandate()
    rep = R.grade(lines, SONG_SCHEME)
    check("the song passes its declared mandate outright",
          rep["pairs_mandated"] == 8 and rep["pairs_judged"] == 8
          and not rep["violations"],
          f"mandated {rep['pairs_mandated']}, judged {rep['pairs_judged']}, "
          f"refused {rep['pairs_refused']}, "
          f"{len(rep['violations'])} violation(s)")
    briefs = R.brief(lines, SONG_SCHEME)
    coll = {f.code for b in briefs for f in b.findings} & COLLISION_FINDINGS
    check("every RHYME-layer finding it emits is a collision, not a defect",
          coll and not any(f.code == "SCHEME_VIOLATION"
                           for b in briefs for f in b.findings),
          f"{len(briefs)} line(s) carry findings; collision codes "
          f"{sorted(coll)}. The length-sensitive floor findings are a "
          f"separate layer and are NOT this cell's (quality/floor.py)")
    check("and NOT ONE collision earns a candidate field",
          not any(b.candidates or b.forbidden_modal or b.forbidden_incumbent
                  for b in briefs
                  if all(f.code in COLLISION_FINDINGS for f in b.findings)),
          "no collision code is in RHYME_FINDINGS, and that is a DECISION "
          "with a measurement behind it, not a gap -- see test 24")
    with open(song_bp, encoding="utf-8") as fh:
        sec = {i + 1: s["section"]
               for i, s in enumerate(json.load(fh)["lines"])}
    ret = [c for c in rep["collisions"]
           if sec[c["lines"][0]].startswith("chorus")
           and sec[c["lines"][1]].startswith("chorus")
           and sec[c["lines"][0]] != sec[c["lines"][1]]]
    # NOTE THE SHAPE OF THIS ASSERTION. Both the fraction and the exact set
    # are coordinates of the COMPARATOR (doctrine 58/91), which is why
    # neither is pinned to a specific number: a fixture with more filler
    # text around its chorus, or a comparator that moves, changes both
    # without the chorus's own return relationship changing at all.
    #
    # HELD BY CONTAINMENT, FROM BOTH SIDES, NOT BY A COUNT (drawn song,
    # 2026-12-06). The written song pinned `>= 10`. On a drawn song the
    # engine charges a collision only when EVERY reading of both end words
    # reaches the cut, and its lexicon holds readings the dictionary file
    # does not, so how many of the chorus-crossing pairs the dictionary
    # rhymes it charges moves with the words (8 of 12 at seed 1). That holds
    # for one word against itself as well: a word the engine reads several
    # ways is not charged against its own return when one way of singing it
    # misses another (L18 and L38 at seeds 13, 15 and 20). What holds at
    # every seed is this. FROM BELOW: a pair on one end word, and a pair the
    # dictionary rhymes, on end words the engine reads ONE way
    # (`_read_one_way`), is charged. A drawn chorus can hold no such pair
    # (seeds 10 and 20 of 1 to 40), so that half may judge nothing and its
    # count is printed; the check still fails when no chorus-crossing pair
    # is charged at all. FROM ABOVE: a pair charged as a rhyme or a repeat
    # shares a rhyme key, read off the ENGINE's own readings, on at least
    # one pair of readings; an engine that over-reports breaks that side.
    end = {n: CL.words_of(lines[n - 1])[-1] for n in range(1, len(lines) + 1)}
    retset = {tuple(c["lines"]) for c in ret}
    cross = [(i, j) for i in sec for j in sec
             if sec[i] == "chorus" and sec[j] == "chorus2"]
    below = {(i, j) for i, j in cross
             if _read_one_way(end[i]) and _read_one_way(end[j])
             and (end[i] == end[j]
                  or (CL.end_key(lines[i - 1], "rhyme") is not None
                      and CL.end_key(lines[i - 1], "rhyme")
                      == CL.end_key(lines[j - 1], "rhyme")))}
    check("the chorus coming back is in the collision set: chorus-crossing "
          "pairs collide, and every one on one word, or rhymed by the "
          "dictionary, on words the engine reads one way, is a collision",
          ret and below <= retset,
          f"{len(below & retset)} of {len(below)} such pairs charged; "
          f"{len(ret)}/{len(rep['collisions'])} collisions join chorus to "
          f"chorus2. A letter scheme cannot say 'these two groups are the "
          f"same words', so it gives them different letters -- and the "
          f"collision detector then reports the identity the projection was "
          f"forced to hide (doctrine 2)")
    rhymed = [tuple(c["lines"]) for c in ret
              if set(c["relations"]) & (RHYME_RELATIONS | {"REPEAT"})]
    unkeyed = [p for p in rhymed
               if not _engine_keys(end[p[0]]) & _engine_keys(end[p[1]])]
    check("...and every chorus-crossing pair charged as a rhyme or a repeat "
          "shares a rhyme key on the engine's own readings",
          rhymed and not unkeyed,
          f"{len(rhymed)} charged as rhyme or repeat; "
          f"{len(unkeyed)} share no key: {unkeyed}")
    gm_edges = {(i, j) for mg in R.group_merges(lines, SONG_SCHEME)
               for i, j, *_ in mg["edges"]}
    # NON-EMPTY, AND THE DETAIL LINE ALREADY SAID SO — 2026-08-15. This was
    # `gm_edges <= {...}` alone, and `set() <= anything` is True: a detector
    # that recovers NOTHING satisfies the containment perfectly. Measured
    # with `group_merges` returning `[]`, this check passed while three
    # sibling assertions failed -- so the suite was not blind, but the one
    # assertion naming the detector's RECALL was the one that could not see
    # it. The count is in the message below; it belongs in the condition.
    # CONTAINMENT REPOINTED FROM THE CHORUS SUBSET TO THE WHOLE COLLISION
    # SET — 2026-08-22, when the default admit set widened to all four
    # relations. `group_merges` builds its candidate edges FROM
    # `rep["collisions"]`, so `merges <= collisions` is true BY CONSTRUCTION
    # and is the invariant worth asserting. `merges <= CHORUS-CROSSING
    # collisions` was never an invariant — it held only while the door was
    # strictly stricter than the 0.9 collision cut, so every mergeable pair
    # happened to be a full rhyme and every full-rhyme cross-group pair on
    # this fixture happened to be the chorus coming back. MEASURED after the
    # widening: 20 merge edges, all 20 inside the 69 collisions, 16 of them
    # chorus-crossing and 4 — (34,35), (34,39), (35,36), (36,39) — inside the
    # second chorus, where the wider door now lets near-relation pairs at
    # 0.9+ scalar merge two groups that a two-name door kept apart. That is
    # the widening working, not leaking: those pairs WOULD pass as one group
    # under the declaration this run made.
    check("and every edge the merge detector recovers, from the GRAPH alone "
          "with no blueprint and no section name, is genuinely among the "
          "collisions it was built from",
          gm_edges and gm_edges <= {tuple(c["lines"]) for c in
                                    rep["collisions"]},
          f"{len(gm_edges)} merge edges, all present in the "
          f"{len(rep['collisions'])} collisions; {len(gm_edges & {tuple(c['lines']) for c in ret})} of them are among the {len(ret)} "
          f"chorus-crossing collisions. The section labels above come from "
          f"the blueprint; `group_merges` never reads it -- it asks whether "
          f"two mandated groups would pass as ONE. (The reverse containment "
          f"does not hold here: a few OTHER end-word pairs across the two "
          f"choruses also happen to collide without belonging to the same "
          f"merged group -- a property of this fixture's incidental word "
          f"choices, not of the merge detector.)")
    # At least one of the builder's word-for-word returns
    # (`DB.MANDATE_RETURNS`) is charged as a REPEAT, and so is every
    # chorus-crossing pair on one word the engine reads one way. A return on
    # a word read several ways can go uncharged (see above), so the count of
    # returns is not pinned: at the default seed and seeds 1 to 40 all four
    # are charged, but for three at seeds 13, 15 and 20.
    returns = sorted((a, b) for b, a in DB.MANDATE_RETURNS.items())
    same = sorted(p for p in below if end[p[0]] == end[p[1]])
    rel_of = {tuple(c["lines"]): set(c["relations"]) for c in ret}
    charged = [p for p in returns if "REPEAT" in rel_of.get(p, ())]
    check("some of them are outright REPEAT, the refrain itself",
          charged and all("REPEAT" in rel_of.get(p, ()) for p in same),
          f"{len(charged)} of the builder's {len(returns)} returns, and "
          f"{sum(1 for c in ret if 'REPEAT' in c['relations'])} of the "
          f"chorus's crossing pairs in all, are charged as an IDENTICAL end "
          f"word; {len(same)} pair(s) on one word the engine reads one way. "
          f"Doctrine 3 calls "
          f"REPEAT the REQUIREMENT across chorus instances. (Until "
          f"2026-11-20 the default 'unlicensed' made the derived-cover run "
          f"report them as SCHEME_VIOLATIONs -- see RESULTS_REVISION_LOOP.md "
          f"§5; that setting is gone with the owner's self-rhyme ruling.)")


def test_the_collision_set_is_partitioned_not_silenced():
    print("\n23. the collision set, partitioned — layer, not line")
    import dataclasses
    # DRAWN (the owner's rule of 1 Dec 2026), WITH ONE NEAR-RELATION PAIR
    # SUPPLIED: the near-relation check below needs a near collision to
    # judge, and a drawn song does not always carry one (`near_supplied`).
    lines, at, partner, passed = near_supplied()
    for p in passed:
        print(f"          passed over: {p}")
    check("CONTROL: the song carries a near-relation collision, supplied on "
          "the outro line, or the near-relation check below judges nothing",
          lines is not None,
          f"L{partner}~L{at}, after {len(passed)} candidate(s) passed over")
    if lines is None:
        return
    m = SC.mandate(SONG_SCHEME)
    rep = R.grade(lines, m)
    ins = R.inspect(lines, m)
    edges = {tuple(c["lines"]) for c in rep["collisions"]}

    # (1) ABSORBS AND NEVER ADDS. The guard that keeps the rule from
    # volunteering an opinion about a rhyme the writer did not make.
    merged = {(i, j) for mg in ins["merges"] for i, j, *_ in mg["edges"]}
    check("every edge a merge absorbs was ALREADY a collision",
          merged <= edges,
          f"{len(merged)} absorbed of {len(edges)} collisions; "
          f"{len(merged - edges)} invented")

    # (2) EXACT PARTITION. Nothing dropped, nothing double-counted.
    off = Reviser(rdecl=ReviseDeclaration(group_merge="off"))
    per_off = off.inspect(lines, m)["per_line"]
    kept = {tuple(f.locations) for fs in ins["per_line"].values() for f in fs
            if f.code in COLLISION_FINDINGS}
    allc = {tuple(f.locations) for fs in per_off.values() for f in fs
            if f.code in COLLISION_FINDINGS}
    check("merged + residual = the whole collision set, exactly",
          allc == edges and kept | merged == edges and not (kept & merged),
          f"{len(merged)} absorbed into {len(ins['merges'])} mandate "
          f"finding(s) + {len(kept)} left on lines = {len(edges)}")

    # (3) THE SET IS UNCHANGED. Typing a finding is not moving a threshold.
    cs = check_scheme(R.lex, lines, SONG_SCHEME, R.decl)
    # `check_scheme`'s own tuple carries `relation` as a 5th element since
    # 2026-08-11 (the report-layer fix cell BA's own patches file names),
    # so unpacking as 4 raises ValueError now -- unpack 5 and ignore the two
    # trailing fields, since this check is only about which PAIRS collide.
    from quality.rhyme_types import coarse_relation_consensus
    confirmed = {tuple(c["lines"]) for c in rep["collisions"]
                 if coarse_relation_consensus(
                     R.lex, lines[c["lines"][0] - 1], lines[c["lines"][1] - 1],
                     R.decl, promote=R.decl.final_promotion,
                     relation=set(c["relations"]) or None,
                     min_score=THETA_COLLISION) is True}
    check("the raw scheme's confirmed collisions equal the consensus-confirmed part of the note inventory",
          {(a, b) for a, b, _, _, _ in cs["collisions"]} == confirmed
          and confirmed <= edges,
          f"{len(edges)} pairs, THETA_COLLISION={THETA_COLLISION} on both "
          f"sides. What changed is what each member is CALLED, and "
          f"`group_merge='off'` reproduces the old one-code rendering")

    # (4) TYPED BY RELATION — doctrine 3, identity is not rhyme.
    by = {}
    for fs in per_off.values():
        for f in fs:
            if f.code in COLLISION_FINDINGS:
                by[f.code] = by.get(f.code, 0) + 1
    near = by.get("NEAR_COLLISION", 0)
    check("a near-relation is no longer reported as an unintended RHYME",
          near > 0 and all(
              R._collision_code(c["relations"]) == "NEAR_COLLISION"
              for c in rep["collisions"]
              if set(c["relations"]) & NEAR_RELATIONS
              and not set(c["relations"]) & (RHYME_RELATIONS | {"REPEAT"})),
          f"{by} -- {near} of {len(edges)} collisions are pairs `grade()` "
          f"would call a VIOLATION if they were mandated, because the "
          f"collision cut is the scalar alone and the mandate cut is "
          f"`admits()`. RESULTS_REVISION_LOOP.md §1's defect, second site")
    check("and the draft says so ONCE, not once per pair",
          sum(1 for f in ins["whole"]
              if f.code == "COLLISION_CUT_IS_SCALAR_ONLY") == 1)

    # (5) IT DOES NOT DECIDE THAT A RETURN HAPPENED. With no declared
    # returns the merge is DERIVED and names both readings; with them it is
    # DECLARED. Same graph, different sentence — because intent is not in it.
    check("with no declared return the merge is DERIVED and asks",
          all(not mg["declared"] for mg in ins["merges"])
          and any(f.code == "MANDATE_GROUPS_INDISTINGUISHABLE"
                  for f in ins["whole"]),
          f"{len(ins['merges'])} merges, none claiming to be a refrain")
    returns = ((13, 33), (17, 37), (15, 35), (18, 38), (19, 39))
    dm = dataclasses.replace(m, returns=tuple(
        SC.Return(lines=pair) for pair in returns))
    dins = R.inspect(lines, dm)
    got = [f.code for f in dins["whole"]
           if f.code.startswith(("GROUPS_DECLARED", "MANDATE_GROUPS"))]
    # THE CONTRACT IS THE CONVERSION, NOT THE TOTAL (2026-08-22): every merge
    # the returns list NAMES becomes the form, and it promises nothing about
    # merges it is silent on. On the written song the merges were pinned by
    # name (A/E and D/H). WHICH groups merge on a drawn song is the engine's
    # to say, since a merge needs every cross pair to collide under every
    # reading, so the expected findings are read off the UNDECLARED run
    # above: each of its merges whose two groups a declared return joins
    # becomes GROUPS_DECLARED_RETURN, and each of the others stays
    # MANDATE_GROUPS_INDISTINGUISHABLE.
    label_of = {ln: m.labels[k] for k, g in enumerate(m.groups) for ln in g}
    named = {frozenset((label_of[a], label_of[b])) for a, b in returns}

    def prefix(mg):
        (la, lb), (ma, mb) = mg["labels"], mg["members"]
        return f"groups {la} {ma} and {lb} {mb}"
    want = sorted(prefix(mg) for mg in ins["merges"]
                  if frozenset(mg["labels"]) in named)
    rest = [mg for mg in ins["merges"] if frozenset(mg["labels"]) not in named]
    said = sorted(f.message.split(" are the same")[0] for f in dins["whole"]
                  if f.code == "GROUPS_DECLARED_RETURN")
    check("and when `Mandate.returns` states it, the SAME edges become the "
          "FORM (the sibling contract in quality/schemes.py, read not "
          "duplicated)",
          want and said == want
          and got.count("MANDATE_GROUPS_INDISTINGUISHABLE") == len(rest),
          f"{got}; declared {said}; expected from the undeclared run "
          f"{want} and {len(rest)} merge(s) the returns list does not name")

    # (6) `verify` did not lose resolution when merges went to `whole`.
    # (The full-song check here pinned the candidate-work admission limit,
    # deleted by the owner 2026-09-28; the admitted small draft carries it.)
    _, family_a, family_b = _villanelle()
    small = [line for pair in zip(family_a[:4], family_b[:4]) for line in pair]
    small_m = SC.mandate("ABABCDCD")
    keys = {CL.end_key(line, "assonance") for line in small}
    pair = CL.draw_pairs(1, "revise/dissolve-merge", where=lambda line:
                         _judged_end(line) and CL.end_key(line, "assonance") not in keys)[0]
    changed = list(small)
    for idx, end_line in zip((4, 6), pair):
        changed[idx] = " ".join(CL.words_of(small[idx])[:-1] + [CL.words_of(end_line)[-1]])
    res = R.verify(small, changed, small_m, targeted={5, 7})
    check("dissolving one merge in an admitted draft is visible to verify()",
          any(x[1] == "MANDATE_GROUPS_INDISTINGUISHABLE"
              for x in res.get("fixed", [])),
          f"fixed {res.get('fixed')}. A whole finding used to key on "
          f"`(0, code)`, so four of a kind collapsed to one and a revision "
          f"that dissolved one would have been told 'nothing was fixed'")


def test_why_a_collision_earns_no_field():
    print("\n24. the decision: a collision earns no candidate field")
    n = len(R.engine.index)
    rows = []
    # Four drawn call words (the end words of sung lines, read by the
    # dictionary, longer than one letter). The claim holds of any word whose
    # rhyme field is smaller than the lexicon by a hundred offers, so the
    # words are filler; the check judges all four.
    calls = [d["word"] for d in CL.draw_words(
        4, "revise/no-field/calls",
        where=lambda w: len(w) > 1 and w in CL.cmudict())]
    for w in calls:
        f = R._field_one(w)
        rows.append((w, len(f), n - len(f)))
    # ~~`worst > 0.95`~~ -- STRUCK 2026-08-26 (`MISSING.md` M-139). 0.95 was
    # a SHARE, and a share of the lexicon is a coordinate of the door: the
    # repaired `_field_one` roughly tripled every rhyme field, so the
    # complement fell to 91.41% at its worst (one of the four calls it typed
    # then) and a threshold nobody had derived went red on a change that did
    # not touch this argument.
    #
    # THE ARGUMENT IS ABOUT RENDERABILITY, SO THE BOUND IS THE OFFER. This
    # section's claim is that the complement of a rhyme field cannot be
    # HANDED TO A WRITER -- and what a writer is handed is
    # `ReviseDeclaration.offered`, a declared coordinate. Stated as a
    # multiple of it the bound is derived rather than guessed, it cannot go
    # stale when the door moves again, and it says what it means: even the
    # smallest complement here is over a thousand menus deep.
    worst_n = min(r[2] for r in rows)
    menus = worst_n / R.rdecl.offered
    check("a collision's constraint is NEGATIVE, and its satisfying set is "
          "the dictionary -- orders of magnitude past anything offerable",
          menus >= 100,
          "; ".join(f"{w}: rhyme field {a}, NOT-rhyme {b} "
                    f"({100.0 * b / n:.2f}% of {n})" for w, a, b in rows)
          + f". The smallest complement is {worst_n} words = {menus:.0f}x "
            f"`offered`={R.rdecl.offered}, the size of a field a writer is "
            f"actually handed. `joint_field` intersects POSITIVE calls and "
            f"gets a set a writer can read; the complement of one is a copy "
            f"of the lexicon, so there is no field to hand over")
    top = sorted(R.lex.freq_rank, key=lambda w: R.lex.freq_rank[w])[:6]
    check("and doctrine 9's mechanism on top of it forbids the six commonest "
          "words in English",
          all(t in ("you", "i", "the", "to", "a", "'s") for t in top),
          f"the modal head of ~98% of the lexicon is {top} (WIRED "
          f"2026-08-11: lex.freq_rank now reads data/opensubtitles_en_50k."
          f"tsv, not the old web crawl). The modal exclusion exists to push "
          f"a writer off the predictable RHYME; over a negative constraint "
          f"it has no rhyme class to be modal IN, at ANY frequency "
          f"distribution -- and a collision has no call word, so the "
          f"call-conditional table `joint_field` now prefers has nothing to "
          f"be consulted on either. The defect is the POLARITY of the "
          f"constraint, not the ranking over it")
    lines, _bp = drawn_mandate()
    briefs = R.brief(lines, SONG_SCHEME)
    only = [b for b in briefs
            if b.findings and all(f.code in COLLISION_FINDINGS
                                  for f in b.findings)]
    check("so a line whose only findings are collisions is briefed with no "
          "words at all — and doctrine 7 is the second reason",
          only and not any(b.candidates or b.forbidden_modal
                            or b.forbidden_incumbent for b in only),
          f"{len(only)} such line(s). The loop is a FLOOR: rejection, not "
          f"selection. A collision on a draft with zero violations is not a "
          f"rejection, so offering replacements would be ordering the "
          f"permitted region -- and would make the harness decide that an "
          f"unmandated rhyme is a defect, which is often the best thing in "
          f"a song")


def test_the_modal_set_against_a_declared_reference():
    print("\n22. doctrine 94 — what the FORBIDDEN words actually are")
    from lyric_harness import line_anchors
    # DRAWN (the owner's rule of 1 Dec 2026). The figures in the comments
    # below were measured on the written mandate song, which this section
    # read until 2026-12-06; they record what was found then and are not
    # re-measured on the drawn song.
    lines, _bp = drawn_mandate()
    m = R.mandate_from_graph(lines)

    def tail(w):
        a, _, _ = line_anchors(R.lex, w, promote=R._promote())
        return (a[0][-1]["nucleus"], tuple(a[0][-1]["coda"])) if a and a[0] \
            else None

    # THE POPULATION IS RESTATED 2026-09-24 (`MISSING.md` M-310). The
    # restatement is candidate C's argument from the ban-repair panel of
    # that day, grafted onto the evidence-gated ban (candidate A) and
    # credited here: ~~AND THE RESTATEMENT IS STILL RED ON THE HEAD IT WAS
    # WRITTEN ON~~ -- it was red at `f58ecf59` for the ban's reason, and it
    # is GREEN under the evidence-gated head; both figures are below. Two
    # things change in the measurement and neither is the ban.
    #
    # (1) THE REFERENCE IS JUDGED ONLY WHERE IT IS DEFINED. A word counts as
    # identity when it agrees with EVERY call word on the tail-aligned
    # nucleus AND coda. When the calls do not share one tail, no word can
    # (a tail is one value; it cannot equal two), so on such a field both
    # numerators are zero BY CONSTRUCTION, whatever the ban does, and the
    # field contributes nothing but DENOMINATORS -- tier 1's unbounded
    # homoeoteleuton class to the ban, `offered` at most to the menu. The
    # pooled figure over them measured the SIZE of ban against menu, not
    # identity. Doctrine 20: inconclusive by construction is not null;
    # doctrine 28: "cannot tell" is not "none"; doctrine 94: the reference
    # line must need no judgement, and where no word could meet it there is
    # no reference line to hold the ban against. Those fields are REFUSED
    # and counted in the output, never dropped silently (doctrine 79). The
    # selector reads the CALLS only -- never the ban or the menu -- so it
    # cannot choose the population by the result it is about to measure
    # (doctrine 27's shape). Measured at f58ecf59: 24 of 29 distinct fields
    # refused, carrying 1,050 banned and 331 offered words and zero
    # identity on either side; under the gate (2026-09-24), 24 of 29,
    # carrying 1,023 banned and 349 offered.
    #
    # (2) "DISTINCT FIELDS" IS DEDUPED ON THE SET OF CALLS. It was keyed on
    # the ORDERED tuple, so a field whose calls came in another order was
    # counted again: 34 rows were 29 fields, and the five repeats
    # (way/day, cold/told/..., night/light/..., can/again/..., frame/name/
    # ...) are byte-identical bans and menus, as a conjunction must be.
    # This decided the verdict at f58ecf59, which is why it is recorded:
    # over the defined fields with way/day counted TWICE the contrast
    # PASSED, ~~FORBIDDEN 190/198 (96.0%) against OFFERED 90/96 (93.8%)~~;
    # counted once it FAILED, 127/135 (94.1%) against 68/72 (94.4%). That
    # pass was the double count, and this check does not ship on it.
    #
    # WHAT WAS RED, AND WHY IT WAS THE BAN AND NOT THE MEASUREMENT. The
    # per-field series at f58ecf59 (re-measured 2026-09-24 on `be0529b5`,
    # the same ban): way/day ban 63/63 against menu 22/24; `thing` 32/36
    # against 23/24 and `spring` 32/36 against 23/24, INVERTED. Tier 2
    # sorted on (-conditional count, `lex.freq_rank`, order) and took the
    # first `modal_exclusion` members; with little or no song-corpus
    # evidence for the call, the remaining head slots went to global rank,
    # and the top of a global rank is function words -- `it` (rank 6, no
    # coarse relation to `thing` at all), `is`, `in`, `this` for `thing`;
    # `is`, `in`, `with`, `get` for `spring` -- while `anything` (rank 142;
    # RHYME and RIME_RICHE to `thing`) was OFFERED. `modal_field`'s own
    # docstring names that as the failure the conditional was wired to
    # end. The fallback is OLD (candidate C measured `thing`'s head at
    # 1f9678e6 as plaything/everything/is/in/can/with); this section never
    # saw it because until the N-relation model (#380) the graph put
    # `thing` and `spring` only in groups of six to nine distinct tails,
    # all refused under (1). ~~Filed OPEN as M-310, to be fixed in the
    # BAN.~~ FIXED IN THE BAN 2026-09-24: tier 2 is EVIDENCE-GATED
    # (`Reviser._rank_field_compute`: a word enters the head only with a
    # realised count above zero), and M-310 is CLOSED by it.
    #
    # GREEN UNDER THE EVIDENCE-GATED HEAD, 2026-09-24: FORBIDDEN 127/127
    # (100.0%) against OFFERED 68/72 (94.4%); way/day 63/63 against 22/24,
    # `thing` 32/32 against 23/24, `spring` 32/32 against 23/24, ~~every
    # defined field "ban denser"~~ "ban denser" on the three non-empty
    # defined fields (the other two, `can` and `frame`/`name`/`flame`, are
    # 0/0 on both sides and print no per-field verdict; corrected
    # 2026-09-25), none inverted.
    #
    # WHAT THIS CHECK NOW IS, SAID PLAINLY -- the three things that are true
    # of that green and would be misread if left unsaid:
    #   (a) UNDER THE GATE, TIER 2 IS STRICT IDENTITY BY CONSTRUCTION. Every
    #       tier-2 word is a realised partner in `song_rhymepair_en.tsv`,
    #       whose key is identity from the last stressed vowel onward
    #       (`build_song_frequency.rime_key`), which is this reference's
    #       tail and more. So on a defined field the ban's tier-2 half
    #       cannot miss the reference (short of a pronunciation-variant
    #       disagreement between the table and `line_anchors`), and this
    #       section is no longer an independent measurement of tier 2: it
    #       is a REGRESSION PIN OF THE GATE. Deleting the gate condition
    #       re-inverts `thing` and `spring` to 32/36 -- `quality/mutate.py`
    #       QR8, killed here and by `test_homeoteleuton.py` §6.
    #   (b) THE POOLED MARGIN RESTS ON FOUR OFF-REFERENCE MENU WORDS, and
    #       all four are lexicon artifacts, not words a writer would use:
    #       `de` and `ne` on way/day, `ng` on `thing` and on `spring`
    #       (measured 2026-09-24; the per-field output names them on every
    #       run). Filter them and the menu reads 68/68, a TIE AT THE
    #       CEILING.
    #   (c) THE CEILING-TIE RULE, SETTLED HERE rather than left to a strict
    #       '>' to read a tie as red without saying so. Where BOTH the ban
    #       and the menu agree with the reference on every word, the
    #       contrast has no power: "denser than" cannot be shown by an
    #       instrument whose two readings are pinned at its maximum.
    #       Doctrine 20: inconclusive by construction is not a verdict, and
    #       the refusal names the INSTRUMENT, not the ban, as what needs
    #       fixing. So a ceiling tie is REFUSED -- this check reports it as
    #       CANNOT DISCRIMINATE, by name, and stays RED, because a green
    #       here is a claim that the ban is denser and a saturated
    #       instrument cannot make it. A tie BELOW the ceiling is an
    #       ordinary FAIL (the ban is not denser). The day the lexicon's
    #       two-letter artifacts leave the menu, this section goes red with
    #       that sentence, and the move is a new reference, not a looser
    #       comparison.
    #
    # THE WHOLE-POPULATION FIGURES, KEPT (doctrine 17): at f58ecf59
    # ~~FORBIDDEN 190/1505 (12.6%) against OFFERED 90/492 (18.3%)~~, FAIL;
    # at 1f9678e6 ~~126/629 (20.0%) against 6/270 (2.2%)~~, PASS -- and the
    # pass rested on the MENU, not the ban: way/day's ban was 63/63 in both,
    # and its menu went from 3/24 identity (scalar nucleus, near-vowel
    # offers) to 22/24 (licensed nucleus, perfect rhymes). Under the gate
    # the pooled reading is ~~FORBIDDEN 190/1470 (12.9%) against OFFERED
    # 90/523 (17.2%)~~ (candidate A's measurement), still FAIL on the pool,
    # which is (1)'s point: the pool measures size, not identity.
    seen, tot = set(), 0
    defined, refused = [], []
    for b in R.brief(lines, m):
        calls = tuple(dict.fromkeys(
            w for _, _, cl in b.must_answer for _, w in cl if w))
        if not calls or frozenset(calls) in seen:
            continue
        seen.add(frozenset(calls))
        # THE `w == cur` SKIP IS GONE — 2026-08-16. It was written when
        # `forbidden_modal` also carried the INCUMBENT, where it correctly
        # removed an entry that was on the list for the other rule. The two
        # rules are two fields now, so this list is the modal head alone and
        # the skip removed nothing but LEGITIMATE head members — understating
        # the very set this section exists to characterise. Measured: it
        # discarded 10 genuine head words from the sample.
        # The brief carries no field since 2026-10-27 (D6); this section
        # measures the internal ranking, so it asks `joint_field` directly.
        offered, head, _dropped = R.joint_field_screened(calls)
        tot += len(head)
        tails = {tail(c) for c in calls}
        if len(tails) != 1 or None in tails:
            refused.append((len(head), len(offered)))
            continue
        (t,) = tails
        # THE OFFERED HALF, ADDED 2026-08-26 (`MISSING.md` M-139) so the
        # claim below can be a CONTRAST rather than a share. See there.
        defined.append((calls, list(head),
                        [w for w in head if tail(w) == t],
                        list(offered),
                        [w for w in offered if tail(w) == t]))
    check("the modal set is real: it is the head of the grader's own field",
          tot >= 40, f"{tot} forbidden words over {len(seen)} distinct fields")
    # WIRED 2026-08-11: the ranking is now primarily the call-conditional
    # table, whose entries ARE realised rhyme pairs by construction (see
    # quality/build_song_frequency.py's rime_key). So the forbidden set
    # shifting from a MINORITY strict-identity share (under the old global
    # word-count ranking) to a much larger one is the fix working as
    # intended -- doctrine 9 wants the exclusion pointed at the rhyme a
    # writer actually reaches for, not merely a common word. ~~A residual
    # share below 100% is still expected and correct (doctrine 94: the band
    # exists to admit slant rhyme, and the conditional's own backoff to
    # freq_rank for unobserved candidates keeps some non-identity words in
    # the forbidden set)~~ -- STRUCK 2026-09-24 (`MISSING.md` M-310), a
    # premise falsified twice over (doctrine 17). "Keeps SOME non-identity
    # words" under-read the backoff: where the conditional was thin it
    # filled most of the head, and on `thing`/`spring` it made the ban LESS
    # dense in identity than the menu. And the backoff no longer reaches the
    # head at all (the gate), so on the fields where the reference is
    # defined the ban now reads 127/127 -- 100%, which "below 100% is
    # expected" said it would not. The bar was, and stays, the OLD
    # threshold's mirror image rather than a claim of near-total identity:
    # a CONTRAST against the menu, not a share.
    # ~~"and now AT LEAST A QUARTER of it is a strict-identity rhyme" /
    # `ident * 4 >= tot`~~ -- STRUCK 2026-08-26 (`MISSING.md` M-139), and it
    # is REPLACED BY A CONTRAST rather than retuned, because the quarter was
    # a coordinate of the DOOR and nobody had written that down.
    #
    # WHAT MOVED AND WHY, measured: repairing `_field_one` to ask
    # `decl.admit` took this share from over a quarter to **9.5%**
    # (126/1323), and the mechanism is not a regression. A wider door admits
    # more phonetically-SLANT words that share a call's spelled ending --
    # exactly the homoeoteleuton class tier 1 bans at any rank -- so the
    # forbidden set grows by material that is same-SPELLING and
    # different-SOUND, which is non-identity by construction. The ban got
    # better at its own target and the identity share fell for that reason.
    #
    # SO AN ABSOLUTE SHARE WAS NEVER THE CLAIM. What this section exists to
    # prove is that doctrine 9's exclusion points at the RHYME a writer
    # reaches for rather than merely at common words, and that is a
    # statement ABOUT THE BAN RELATIVE TO THE MENU: the words it FORBIDS
    # must be denser in strict identity than the words it still OFFERS. That
    # is checkable with no number in it (the owner's standing rule -- "we do
    # not want hard numbers anywhere"), it cannot go stale when the door
    # moves again, and it is strictly harder to satisfy by accident than a
    # one-sided fraction.
    #
    # ~~"What the residual non-identity share prices, unchanged from before:
    # on group H six forbidden words include will/their/there/here/year/
    # email against 'ear' ... cluster_sim(['R'],['L']) = 0.9875"~~ -- STRUCK
    # 2026-09-24 from the printed detail (candidate C's finding), and the
    # CAUSE is the fixture, not the ban: it was measured on
    # `examples/never_been_to_a_scene.txt`, which `11aa19bd` deleted on
    # 2026-08-12, and `793afe67` repointed this section the same day at
    # `quality/fixtures/mandate_song.txt`, which has no 'ear' anywhere
    # (verified 2026-09-24: 0 occurrences). So the sentence had printed on
    # every run for six weeks about a group that no longer exists (doctrine
    # 17). The evidence-gated head did not remove will/their/there/email
    # from anything this section reads -- they were not there to remove --
    # and no claim is made here about what `ear`'s head holds today. The
    # inversion the detail names now is DERIVED from the run, not typed.
    # THE BAN-DENSITY CHECK IS DELETED (2026-10-27, D6 on #519): it pinned a
    # property of the FORBIDDEN list writers were shown, and that list is
    # gone. The internal head is still measured above.


def test_meter_folds_into_the_same_finding_set():
    print("\n25. the METER layer joins rhyme in ONE finding set, no new veto")
    lines, song_bp = drawn_mandate()
    m = R.mandate_from_graph(lines)

    found_no_sub = R.inspect(lines, m, blueprint=song_bp)
    whole_codes = {w.code for w in found_no_sub["whole"]}
    check("a blueprint with NO declared subdivision reports ONCE, not "
          "per line",
          {"NO_SUBDIVISION", "NO_SETTING"} <= whole_codes,
          f"whole-draft codes: {sorted(whole_codes)}")
    settings_notes = [w for w in found_no_sub["whole"]
                      if w.code in ("NO_SUBDIVISION", "NO_SETTING")]
    check("...covering all 41 lines each, exactly once",
          all(len(w.locations) == 41 for w in settings_notes),
          [(w.code, len(w.locations)) for w in settings_notes])

    sub = FT.Subdivision(slots_per_pulse=2,
                         source="test_revise.py test 25, a declared choice "
                                "for this fixture only")
    found = R.inspect(lines, m, blueprint=song_bp, subdivision=sub)

    # METER IS OPT-IN. With no blueprint, `inspect` never calls the meter
    # layer. The codes that layer files on this draft are read from
    # `_meter_findings` itself, and the CONTROL holds that set non-empty, so
    # the first check below compares against codes that exist.
    m_per, m_whole = R._meter_findings(lines, song_bp, sub)
    meter_codes = ({f.code for fs in m_per.values() for f in fs}
                   | {w.code for w in m_whole})

    def _filed(res):
        return ({(ln, f.code, f.severity)
                 for ln, fs in res["per_line"].items() for f in fs},
                {(w.code, w.severity) for w in res["whole"]})

    plain_per, plain_whole = _filed(R.inspect(lines, m))
    bp_per, bp_whole = _filed(found)
    check("CONTROL: the meter layer files findings on this draft",
          bool(meter_codes), sorted(meter_codes))
    check("with no blueprint, inspect files none of the meter layer's codes",
          not ({c for _ln, c, _s in plain_per} | {c for c, _s in plain_whole})
          & meter_codes,
          sorted(meter_codes))
    check("...and the blueprint takes no finding away: every finding filed "
          "with no blueprint is filed with one, on the same line at the same "
          "severity",
          plain_per <= bp_per and plain_whole <= bp_whole,
          (sorted(plain_per - bp_per), sorted(plain_whole - bp_whole)))

    unsat = sorted(ln for ln, fs in found["per_line"].items()
                   for f in fs if f.code == "SLOTS_EXCEEDED")
    fitted = FT.fit_song(song_bp, subdivision=sub)
    expected_unsat = [i for i, line in enumerate(fitted.lines, 1)
                      if any(f.code == "SLOTS_EXCEEDED" for f in line.findings)]
    check("inspect reports exactly the fit engine's proven slot overflows, "
          "without promoting uncertain readings into failures",
          unsat == expected_unsat and bool(unsat), (unsat, expected_unsat))
    check("every SLOTS_EXCEEDED lands as severity=flag, never note",
          all(f.severity == "flag" for ln, fs in found["per_line"].items()
              for f in fs if f.code == "SLOTS_EXCEEDED"),
          "fit.py's OWN satisfiable=False is what decides this -- this "
          "module keeps no second opinion about which findings are hard")
    check("the softer prominence findings land as notes, not flags",
          all(f.severity == "note" for ln, fs in found["per_line"].items()
              for f in fs if f.code in ("PROMINENCE_EXCEEDS_HEADS",
                                        "PROMINENCE_CANNOT_ALIGN",
                                        "HEADS_EXCEED_UNITS")),
          "not mathematically impossible -- a style call the loop reports "
          "and does not force")

    # doctrine 47, arriving at meter with NO new code: fix line 1's SLOTS
    # finding is absent before the edit (verified above it is not in
    # `unsat`), so lengthen it past its bar's capacity while targeting a
    # real flagged rhyme line, and the EXISTING net-negative diff must catch
    # it -- this is the whole of what "wire meter into the loop" means.
    # (A full-song variant pinned the work-admission limit here until the
    # owner deleted it 2026-09-28; the two-line blueprint below is the check.)
    # Two drawn lines of exactly eight syllables, read so by the dictionary
    # and by the meter reader (`_metered(8)`), so each fills its bar at two
    # slots a pulse and no more. The edit splices four drawn words of two
    # syllables or more, each read one way, before L1's last word: more than
    # the bar holds.
    small = [_bare(l) for l in CL.lines(2, "revise/meter/small",
                                        where=_metered(8))]
    bp = {"sections": [{"name": "V1", "bars": 2, "start_bar": 1,
                         "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
          "lines": [{"text": text, "bar": i + 1, "beat": 1, "duration": 4,
                     "section": "V1"} for i, text in enumerate(small)]}
    extra = [d["word"] for d in CL.draw_words(
        4, "revise/meter/overflow",
        where=lambda w: DB.one_reading(w) and CL.syllables(w) >= 2)]
    first = small[0].split()
    after = list(small)
    after[0] = " ".join(first[:-1] + extra + first[-1:])
    res = R.verify(small, after, SC.mandate("AA", default_relation="ASSONANCE"),
                   targeted={1}, blueprint=bp, subdivision=sub)
    check("an admitted edit that overflows a bar is rejected by the shared finding diff",
          not res["accepted"] and (1, "SLOTS_EXCEEDED") in res.get("new", []),
          res["reasons"])

    try:
        R._meter_findings(lines[:-1], song_bp, sub)
        ok = False
    except ValueError:
        ok = True
    check("a blueprint/draft line-count mismatch REFUSES rather than "
          "silently misaligning",
          ok, "position-based correlation with no length check would "
              "attribute every finding after the first difference to the "
              "wrong line")


def test_grade_asks_the_mandate_before_the_switch():
    print("\n26. BUG FIX — a declared verbatim return is not a REPEAT "
         "violation, and grade() now asks the mandate to find that out")
    m = SC.mandate(SC.REFRAIN_FORMS["villanelle"])
    vil, a_set, b_set = _villanelle()
    check("CONTROL: the drawn villanelle's seven a-lines and six b-lines "
          "each rhyme within their set, graded with no return declared",
          _villanelle_sets_hold(a_set, b_set))
    rep = R.grade(vil, m)
    check("the correct villanelle has ZERO violations",
          rep["violations"] == [],
          f"{len(rep['violations'])} violation(s); BEFORE this fix the "
          f"default repeat_licence='unlicensed' flagged all 12 refrain-pair "
          f"REPEATs (C(4,2)=6 pairs per 4-line return, A1 and A2) as "
          f"violations, because grade() applied one song-wide switch "
          f"instead of asking the mandate")
    check("mandated/judged agree — nothing was silently dropped, only "
          "reclassified",
          (rep["pairs_mandated"], rep["pairs_judged"]) == (93, 93))
    # QR5'S WITNESS SINCE 2026-11-20 (owner's ruling: a word may rhyme with
    # itself). No setting charges the identity now, so the mandate's
    # per-pair answer decides only where a declared return FAILS its
    # group's relation. A named type with its own onset rule makes it fail:
    # under `schema:perfect rhyme` every refrain pair is the same word, and
    # only the mandate's declared returns license them. Asking no one
    # charges all 12.
    _pm = SC.mandate(m, default_relation="schema:perfect rhyme")
    _ret = {tuple(sorted(p[:2])) for p in _pm.return_pairs()}
    _prep = R.grade(vil, _pm)
    check("...and under `schema:perfect rhyme`, which the same word fails, "
          "not one declared return pair is charged: the mandate licenses "
          "what it required",
          not any(tuple(v["lines"]) in _ret for v in _prep["violations"]),
          f"{sum(1 for v in _prep['violations'] if tuple(v['lines']) in _ret)}"
          f" of {len(_ret)} return pair(s) charged")
    # WHERE THE MANDATE'S ANSWER IS STILL THE DECIDING ONE (2026-10-28,
    # #519: mutation QR5 escaped its declared suites and timed out shard
    # 11/16). Since #626 an identical pair that satisfies a type
    # (`repetition`) is cleared before the REPEAT gate under the default
    # admit set, so the check above passes whether the gate asks the
    # mandate or the song-wide switch. Under an admit set the caller
    # NARROWED, a type does not satisfy a group, the refrain REPEATs reach
    # the gate, and only the mandate's per-pair answer licenses them:
    # asking the switch instead charges all 12.
    narrow = Reviser(lex=R.lex,
                     decl=Declaration(admit=frozenset(
                         (RHYME_RELATIONS | NEAR_RELATIONS) - {"RIME_RICHE"})),
                     rdecl=R.rdecl, floor=R.floor)
    nrep = narrow.grade(vil, m)
    check("...and under a NARROWED admit set (rime riche refused), where a "
          "type cannot license the refrain REPEATs, the correct villanelle "
          "still has ZERO violations: the mandate licenses all 12",
          nrep["violations"] == [] and len(nrep["repeats"]) == 12,
          (len(nrep["violations"]), len(nrep["repeats"])))

    found = R.inspect(vil, m)
    refrain_notes = [(ln, f) for ln, fs in found["per_line"].items()
                     for f in fs if f.code == "REFRAIN_REPEAT"]
    check("all 12 refrain-pair REPEATs (C(4,2)=6 pairs x 2 returns) are "
          "reported as licensed NOTES, sourced to the MANDATE, not to the "
          "(unset) rdecl switch",
          len(refrain_notes) == 12
          and all(f.severity == "note" and "MANDATE requires this" in
                  f.evidence for _, f in refrain_notes),
          [(ln, f.evidence[:50]) for ln, f in refrain_notes[:2]])

    # L18, an A1 return, with one interior word changed, its first and last
    # words kept.
    drifted = _drifted_inside(vil, 17)
    d_found = R.inspect(drifted, m)
    broken = [(ln, f) for ln, fs in d_found["per_line"].items()
             for f in fs if f.code == "RETURN_NOT_VERBATIM"]
    # REPOINTED 2026-11-18 (stage 5, owner's call D of 16 Nov 2026: one
    # changed line is one flag, pasted lyrics too): ~~one finding per pair
    # the drifted line was in (L18 vs its 3 A1 co-members), `len(broken) ==
    # 3`~~. The class is read whole: L18 is off the reading its three
    # co-members hold, so it carries the one flag, which names the first of
    # them and the next step.
    check("a BROKEN return is flagged — one finding, on the drifted line "
          "(L18, off the reading its 3 A1 co-members hold), naming the "
          "next step",
          len(broken) == 1 and all(f.severity == "flag" for _, f in broken)
          and all(ln == 18 for ln, _ in broken)
          and broken[0][1].message.endswith(
              f"make L18 the same as L{min(broken[0][1].locations)}"),
          [f.message[-110:] for _, f in broken])

    res = R.verify(vil, drifted, m, targeted={18})
    check("verify()'s EXISTING net-negative diff — the same one meter "
          "rides in test 25 — catches the broken return with NO new "
          "veto rule",
          not res["accepted"] and (18, "RETURN_NOT_VERBATIM") in res["new"],
          res["reasons"])

    # REPOINTED 2026-10-27 (end-of-day plan, #519 6448819660): ~~a plain
    # letter scheme's two identical-word pairs violate under the default
    # 'unlicensed' setting~~ — identical words that satisfy a type
    # (`repetition`) are not charged; the pairs are still recorded as
    # repeats.
    # Two drawn lines on different end words, each set down twice.
    once = CL.lines(1, "revise/villanelle/plain",
                    where=lambda line: line in _judged_lines())[0]
    twice = CL.lines(1, "revise/villanelle/plain/other", where=lambda line: (
        line in _judged_lines()
        and CL.words_of(line)[-1] != CL.words_of(once)[-1]))[0]
    _plain = R.grade([once, once, twice, twice], "AABB")
    check("a PLAIN letter scheme (no Return objects): its two identical-word "
          "pairs satisfy a type and are recorded as repeats, not charged",
          not _plain["violations"] and len(_plain["repeats"]) == 2,
          (_plain["violations"], len(_plain["repeats"])))


def test_song_function_folds_into_the_same_finding_set():
    print("\n27. `quality/grid.py`'s FUNCTION layer joins rhyme and meter in "
         "ONE finding set — a blueprint section's `function` and a "
         "blueprint's `hooks` have always been readable and nothing past "
         "`fit.py` ever read them")
    song, blueprint, spare = hook_song()
    lines = list(song)
    m = R.mandate_from_graph(lines)

    no_bp = {w.code for w in R.inspect(lines, m)["whole"]}
    check("with no blueprint, no song-function code appears at all",
          not (no_bp & {"HOOK_ABSENT", "HOOK_CONFINED", "HOOK_DOES_NOT_RECUR",
                       "TITLE_NOT_IN_HOOK", "RETURN_LOCKED",
                       "RETURNS_WITH_SAME_WORDS", "RETURN_LENGTH_DRIFT",
                       "BRIDGE_IS_A_VERSE", "FUNCTION_UNDECLARED"}),
          sorted(no_bp))

    found = R.inspect(lines, m, blueprint=blueprint)
    whole = {w.code: w for w in found["whole"]}
    check("the clean draft reports RETURN_LOCKED — three verbatim choruses "
          "in an identical slot — as a NOTE, not a flag",
          "RETURN_LOCKED" in whole and whole["RETURN_LOCKED"].severity
          == "note", sorted(whole))
    check("and HOOK_CONFINED — the hook never leaves the chorus — also a "
          "NOTE: a measurement against `POPULAR_SONG`, a labelled "
          "CONVENTION, not a mandate the writer declared (doctrine 96)",
          "HOOK_CONFINED" in whole
          and whole["HOOK_CONFINED"].severity == "note")
    check("no HOOK_ABSENT on the clean draft — the declared hook is right "
          "there, three times", "HOOK_ABSENT" not in whole)

    # Break the hook: all three occurrences rewritten, nothing else touched.
    hook_line = blueprint["hooks"][0]
    changed_lines = {i + 1 for i, l in enumerate(lines) if l == hook_line}
    check("the draft holds the hook 3 times, or this proves nothing",
          len(changed_lines) == 3, sorted(changed_lines))
    # The replacement is the hook's drawn rhyme partner. The derived mandate
    # can put the hook's line in one group with lines whose end words rhyme
    # with it (two bridge lines, at the default seed). A replacement that
    # rhymed with none of them would break those pairs, and `verify` would
    # turn the change away for them whether or not it counted the hook. The
    # partner rhymes where the hook did, by the dictionary.
    after = [spare if l == hook_line else l for l in lines]
    broken = R.inspect(after, m, blueprint=blueprint)
    b_whole = {w.code: w for w in broken["whole"]}
    check("HOOK_ABSENT now fires, as a FLAG — the writer supplied exact "
          "hook TEXT and it is a factual question with no convention in "
          "it, the same shape RETURN_NOT_VERBATIM already is",
          "HOOK_ABSENT" in b_whole
          and b_whole["HOOK_ABSENT"].severity == "flag", sorted(b_whole))

    # At some seeds the replacement still adds a flag of its own: the derived
    # mandate can group the hook's line with a line whose end word does not
    # rhyme with the hook's by the dictionary, and a whole-draft measure
    # reads every word. The change is then refused for that flag too, so the
    # check reads `new_flags`, the flags the diff counts, and not only that
    # the change was refused.
    res = R.verify(lines, after, m, targeted=changed_lines,
                   blueprint=blueprint)
    check("verify()'s EXISTING net-negative diff — the same one meter (test "
          "25) and RETURN_NOT_VERBATIM (test 26) both ride — rejects "
          "erasing the hook, with NO new veto rule",
          not res["accepted"] and (0, "HOOK_ABSENT") in res["new_flags"],
          res["reasons"])

    # REMOVED 2026-12-11: staleness proof (stored text held the hook, cannot fail; removal half repeats); covered by "HOOK_ABSENT now fires, as a FLAG".


def test_blueprint_declared_says_whether_meter_was_asked():
    print("\n28. `blueprint_declared` — a caller reading inspect()/verify()'s "
         "own returned dict, without the call site in view, can tell "
         "'meter is clean' from 'meter was never asked'")
    lines, song_bp = drawn_mandate()
    m = R.mandate_from_graph(lines)

    no_bp = R.inspect(lines, m)
    check("omitted blueprint: the key says so",
          no_bp["blueprint_declared"] is False)
    check("...and it is not smuggled into `whole` as a Finding — omitting "
          "an OPT-IN layer is the ordinary case, not a defect on the draft",
          not any("BLUEPRINT" in f.code for f in no_bp["whole"]))

    with_bp = R.inspect(lines, m, blueprint=song_bp)
    check("declared blueprint: the key says so",
          with_bp["blueprint_declared"] is True)
    check("...present ALONGSIDE the meter/function findings it now carries, "
          "not instead of them",
          len(with_bp["whole"]) > len(no_bp["whole"]),
          f"{len(no_bp['whole'])} -> {len(with_bp['whole'])}")

    v_no_bp = R.verify(lines, lines, m)
    check("verify() carries the same key when no blueprint is passed",
          v_no_bp["blueprint_declared"] is False)
    v_with_bp = R.verify(lines, lines, m, blueprint=song_bp)
    check("...and flips to True with one, on the SAME lines both sides",
          v_with_bp["blueprint_declared"] is True)

    # doctrine 47 in miniature: the key is metadata about the CALL, not a
    # Finding that could appear on one side of a diff and not the other, so
    # it cannot perturb `fixed`/`new` — verified directly against test 25's
    # own accepted revision rather than asserted in the abstract here.
    # A drawn line set IN FRONT of L1 (the written test typed a tail after
    # it): the line keeps its end word, so its rhymes stand, and outgrows its
    # two bars, nine to twelve syllables more against sixteen slots. Each of
    # its words has one dictionary reading, as L1's do: the fit judges a line
    # on any whole reading, and a shorter second reading could bring the two
    # lines back inside their slots.
    span = CL.filter_from(syllable_span="9-12", plain=True)
    after = list(lines)
    after[0] = " ".join(CL.lines(1, "revise/overflow", where=lambda l: (
        span(l) and DB.one_reading(l)))[0].split() + [lines[0]])
    sub = FT.Subdivision(slots_per_pulse=2,
                         source="test_revise.py test 28, reusing test 25's "
                                "own rejected revision")
    res = R.verify(lines, after, m, targeted={1}, blueprint=song_bp,
                   subdivision=sub)
    check("the same rejection test 25 exercises still rejects, with the "
          "new key just along for the ride",
          not res["accepted"] and res["blueprint_declared"] is True,
          res["reasons"][0][:120])

    # brief() does NOT surface the key — it is a per-line Brief list, and
    # whether meter was asked is a whole-draft fact. Call inspect() for it
    # (see brief()'s own docstring).
    briefs = R.brief(lines, m, blueprint=song_bp)
    check("brief()'s own objects carry no such attribute — by design, not "
          "by oversight",
          bool(briefs) and not hasattr(briefs[0], "blueprint_declared"))


def test_modal_rhyme_fires_on_a_passing_pair():
    print("\n29. a pair that passes is charged nothing for WHICH word met it "
          "(D6, 2026-10-27; until then it filed MODAL_RHYME here)")
    # DRAWN since 2026-12-11 (claim/name was typed). The call is a drawn
    # end word of one syllable read one way (`_monosyllables`) with at least
    # six other such words on its vowel and final consonant by the
    # dictionary; its partner is taken from the internal ranking itself
    # (`modal_head`): the FIRST head word that rhymes with the call by the
    # dictionary (`CL.end_key`). That the partner is modal is the PREMISE of
    # this section, not its answer; the answer is what the grade charges.
    words = _monosyllables()
    rime_of = collections.Counter(words.values())
    call = CL.draw_words(1, "revise/modal-pair/call", where=lambda w: (
        w in words and rime_of[words[w]] >= 7))[0]["word"]
    head = R.modal_head(call)
    partner = next((w for w in head if w != call and w.isalpha()
                    and CL.end_key(w, "rhyme") == CL.end_key(call, "rhyme")),
                   None)
    if partner is None:
        raise AssertionError(
            f"PREMISE: no word of {call!r}'s modal head rhymes with it by "
            f"the dictionary: {head[:12]} (LYRIC_DRAW_SEED={CL.seed()})")
    stems = [CL.words_of(l)[:-1] for l in CL.lines(
        2, "revise/modal-pair/lines",
        where=lambda l: _FILLER(l) and len(CL.words_of(l)) >= 4)]
    modal = [" ".join(stems[0] + [call]), " ".join(stems[1] + [partner])]
    print(f"    drawn: {modal}; head {head[:6]}")
    m = SC.mandate([[1, 2]], n_lines=2)
    res_modal = R.inspect(modal, m)
    hits = [f for fs in res_modal["per_line"].values()
            for f in fs if f.code in ("MODAL_RHYME", "HOMEOTELEUTON")]
    check("a drawn call and the first dictionary rhyme in its modal head "
          "file no MODAL_RHYME or HOMEOTELEUTON: the pair rhymes and the "
          "mandate is satisfied",
          not hits, [f.evidence for f in hits][:1])
    # REMOVED 2026-12-11: "...the internal ranking still knows it is the modal partner" is now the PREMISE above (partner taken from `modal_head`).
    on_l2 = next((b for b in R.brief(modal, m) if b.line_no == 2), None)
    check("...and no brief asks for that line to change",
          on_l2 is None or not on_l2.violated_groups,
          None if on_l2 is None else on_l2.violated_groups)


SUFFIX_PILEUP_SCHEME = "AAAAAA"

#: THE OVERLAP DRAFTS, DRAWN (2026-12-07). Until this date `OVERLAP` was
#: four typed lines and §31's `inner` seven. `_overlap()` and
#: `_inner_overlap()` draw them, and the covers below are the same.
#: A fails (L1/L2); L1 answers B, L2 answers C. BOTH endpoints excused.
OVERLAP_BOTH = [[1, 2], [1, 3], [2, 4]]
#: A fails; L1 answers B; L2 IS IN NO OTHER GROUP. Nothing may be excused.
OVERLAP_ONE = [[1, 2], [1, 3]]
#: The seven-line cover of §31's per-line check: A={1,2}, B={2,5,6},
#: D={1,7}. L3 and L4 are in no group.
OVERLAP_INNER = [[1, 2], [2, 5, 6], [1, 7]]
#: How many drawn drafts `_overlap()` and `_inner_overlap()` each try before
#: they fail by name.
OVERLAP_TRIES = 12


def _overlap_mandate(spec, n_lines, relation):
    """-> the mandate `spec` over `n_lines` lines, declaring `relation`."""
    return SC.mandate(SC.mandate(spec, n_lines=n_lines),
                      default_relation=relation)


def _violated(lines, mandate):
    """-> the sorted line pairs a conjunctive grade of `lines` under
    `mandate` finds violated."""
    return sorted(v["lines"] for v in R.grade(lines, mandate)["violations"])


@functools.lru_cache(maxsize=1)
def _judged_lines():
    """-> every line of the collection `_judged_end` keeps, once, so the
    draws below filter on membership rather than read the engine again."""
    return frozenset(line for kept in CL.pool(_judged_end).values()
                     for line in kept)


@functools.lru_cache(maxsize=1)
def _overlap():
    """-> four drawn lines for §30 and §31: L1/L3 and L2/L4 two drawn rhyme
    pairs (`CL.draw_pairs`, every end word read one way, `_judged_end`).

    A candidate is passed over, and printed, when its four end words are not
    four words, when L2's end word shares its last stressed vowel with L1's
    or L3's (`DB.different_vowel`), or when, read conjunctively under the
    declared `class:RHYME`, `OVERLAP_BOTH` does not judge three pairs and
    find exactly L1/L2 violated: B and C hold, A fails. §31 states that last
    premise as its CONTROL."""
    m_both = _overlap_mandate(OVERLAP_BOTH, 4, "class:RHYME")
    pairs = CL.draw_pairs(2 * OVERLAP_TRIES, "revise/overlap", "rhyme",
                          _judged_end)
    for at in range(OVERLAP_TRIES):
        (first, third), (second, fourth) = pairs[2 * at], pairs[2 * at + 1]
        lines = [first, second, third, fourth]
        why = None
        if len({CL.words_of(line)[-1] for line in lines}) < 4:
            why = "two of its end words are one word"
        elif not (DB.different_vowel(first, second)
                  and DB.different_vowel(second, third)):
            why = "L2's end word shares a last stressed vowel with L1's or L3's"
        elif (R.grade(lines, m_both)["pairs_judged"],
              _violated(lines, m_both)) != (3, [(1, 2)]):
            why = ("read conjunctively, its overlapping cover does not judge "
                   "three pairs with L1/L2 the one violation")
        if why:
            print(f"  overlap draft {at + 1} passed over: {why}")
            continue
        return lines
    raise RuntimeError(f"overlap draft: none of {OVERLAP_TRIES} drawn drafts "
                       f"meets its premises (LYRIC_DRAW_SEED={CL.seed()})")


@functools.lru_cache(maxsize=1)
def _inner_overlap():
    """-> seven drawn lines for §31's per-line check, under `OVERLAP_INNER`
    and the declared `schema:perfect rhyme`, whose onset rule one word
    fails against itself:

    - L5 and L6 are two lines that end on one word, so B holds an internal
      fault between two lines with no other group;
    - L2 ends on another word with their rhyme key (`CL.end_key`), so L2
      answers both members of B;
    - L1/L7 is a drawn rhyme pair, the first whose L1 end word shares its
      last stressed vowel with neither L2's nor L5's (`DB.different_vowel`),
      so D holds and A fails;
    - L3 and L4 are two drawn lines in no group.

    Every line passes `_judged_end`. An attempt is passed over, and printed,
    when no drawn pair suits L1 or when, read conjunctively, the cover's
    violations are not exactly L1/L2 and L5/L6; §31 states that last premise
    as its CONTROL."""
    judged = _judged_lines()
    end = lambda line: CL.words_of(line)[-1]  # noqa: E731
    repeats = collections.Counter(end(line) for line in judged)
    words_of_key = collections.defaultdict(set)
    for line in judged:
        words_of_key[CL.end_key(line, "rhyme")].add(end(line))
    m_inner = _overlap_mandate(OVERLAP_INNER, 7, "schema:perfect rhyme")
    outer = CL.draw_pairs(OVERLAP_TRIES, "revise/overlap/inner/outer",
                          "rhyme", _judged_end)
    for at in range(OVERLAP_TRIES):
        tag = f"revise/overlap/inner/{at}"
        five = CL.lines(1, f"{tag}/repeat", where=lambda line: (
            line in judged and repeats[end(line)] > 1
            and len(words_of_key[CL.end_key(line, "rhyme")]) > 1))[0]
        six = CL.lines(1, f"{tag}/again", min_files=1, where=lambda line: (
            line in judged and end(line) == end(five) and line != five))[0]
        two = CL.lines(1, f"{tag}/partner", min_files=1, where=lambda line: (
            line in judged and end(line) != end(five)
            and CL.end_key(line, "rhyme") == CL.end_key(five, "rhyme")))[0]
        pair = next(((one, seven) for one, seven in outer
                     if DB.different_vowel(one, two)
                     and DB.different_vowel(one, five)), None)
        why = None
        if pair is None:
            why = ("no drawn pair's first end word differs in its last "
                   "stressed vowel from L2's and L5's")
        else:
            three, four = CL.lines(2, f"{tag}/filler",
                                   where=lambda line: line in judged)
            lines = [pair[0], two, three, four, five, six, pair[1]]
            if _violated(lines, m_inner) != [(1, 2), (5, 6)]:
                why = ("read conjunctively, its cover's violations are not "
                       "exactly L1/L2 and L5/L6")
        if why:
            print(f"  inner overlap draft {at + 1} passed over: {why}")
            continue
        return lines
    raise RuntimeError(f"inner overlap draft: none of {OVERLAP_TRIES} drawn "
                       f"drafts meets its premises "
                       f"(LYRIC_DRAW_SEED={CL.seed()})")


def _find(res, code):
    """Every Finding of `code` in an inspect() result, per-line and whole."""
    return ([f for fs in res["per_line"].values() for f in fs
             if f.code == code]
            + [f for f in res["whole"] if f.code == code])


def test_return_out_of_range_names_a_case_it_cannot_be_given():
    print("\n30. `RETURN_OUT_OF_RANGE` — the code fires, and NOT on the case "
          "its message names: reached only by going around the constructor "
          "that exists to refuse it")
    import dataclasses
    from quality.schemes import Return
    base = SC.mandate([[1, 3], [2, 4]], n_lines=4)

    # THE CONSTRUCTOR REFUSES THE INPUT. `_normalise_returns` validates every
    # return line against 1..n_lines, so no mandate built the declared way can
    # carry the return this code reports on.
    try:
        SC.mandate([[1, 3], [2, 4]], n_lines=4, returns=[[1, 9]])
        refused_return = ""
    except NoMandate as e:
        refused_return = str(e)
    check("quality.schemes.mandate REFUSES an out-of-range return line "
          "rather than building a mandate that carries one",
          "outside" in refused_return, refused_return[:80])

    # AND THE CASE THE MESSAGE NAMES IS REFUSED SEVERAL FRAMES EARLIER.
    # `returns_check`'s own text is "the mandate declares N lines and M were
    # given" — a LENGTH MISMATCH between mandate and draft. `Reviser.mandate`
    # is `SC.mandate(spec, n_lines=len(lines))`, which raises on exactly that,
    # so no call to `inspect()` can ever reach this code by that route.
    five = SC.mandate([[1, 3], [2, 4]], n_lines=5)
    try:
        R.mandate(_overlap(), five)
        refused_len = ""
    except NoMandate as e:
        refused_len = str(e)
    check("a draft shorter than its mandate — the condition the message "
          "NAMES — is a refusal in Reviser.mandate(), so inspect() never "
          "reaches RETURN_OUT_OF_RANGE that way",
          "5 lines and the draft has 4" in refused_len, refused_len[:70])

    # Dataclass construction now enforces the same invariant as the public
    # normalizer; malformed hand-built returns cannot enter the grader.
    try:
        dataclasses.replace(base, returns=(Return(lines=(1, 9), label="R1",
                                                 verbatim=True),))
        refused_hand = ""
    except NoMandate as error:
        refused_hand = str(error)
    check("direct dataclass construction refuses an out-of-range return too",
          bool(refused_hand) and "9" in refused_hand, refused_hand)

    # NEGATIVE CONTROL, on the same call: a return whose lines are both in
    # range takes the OTHER branch of the same loop.
    ok = dataclasses.replace(base, returns=(Return(lines=(1, 3), label="R1",
                                                    verbatim=True),))
    res_ok = R.inspect(_overlap(), ok)
    check("an IN-RANGE verbatim return emits no RETURN_OUT_OF_RANGE at all",
          not _find(res_ok, "RETURN_OUT_OF_RANGE"))
    check("...and reaches the sibling branch instead, so the loop over "
          "returns_check() is exercised in both directions",
          bool(_find(res_ok, "RETURN_NOT_VERBATIM")))


def test_excused_by_overlap_is_a_per_line_condition():
    print("\n31. `MANDATE_EXCUSED_BY_OVERLAP` — the disjunctive reading is "
          "stated per LINE ('answer at least one of YOUR groups') and was "
          "implemented per PAIR, so a line in ONE group had its ONLY "
          "obligation dropped because its PARTNER was a pivot")
    dis = Reviser(lex=R.lex, decl=R.decl, floor=R.floor,
                  rdecl=ReviseDeclaration(overlap_rule="disjunctive"))
    dis._engine = R.engine
    # Every mandate here DECLARES `class:RHYME` since 2026-08-25 (M-116):
    # the section's subject is the EXCUSAL machinery, which only has work
    # when a pair fails — and under the whole-vocabulary default the
    # typed fixture's failing pair stood in a searched schema, so nothing
    # violated and nothing could be excused. The declared relation restores
    # the failing pair; the per-line excusal claims are untouched by which
    # judge grades it.
    draft = _overlap()
    m_both = _overlap_mandate(OVERLAP_BOTH, 4, "class:RHYME")
    m_one = _overlap_mandate(OVERLAP_ONE, 4, "class:RHYME")
    check("CONTROL: read conjunctively, the drawn draft's L1/L2 is the one "
          "violation under both covers, and B and C hold",
          _violated(draft, m_both) == [(1, 2)]
          and _violated(draft, m_one) == [(1, 2)],
          f"{_violated(draft, m_both)} / {_violated(draft, m_one)}")

    # THE DEFAULT IS UNTOUCHED. `excused` is populated only inside the
    # disjunctive branch, so a conjunctive run cannot emit this code at all.
    for name, mm in (("both-pivot", m_both), ("one-sided", m_one)):
        conj = R.inspect(draft, mm)
        check(f"conjunctive ({name}): L1/L2 is a SCHEME_VIOLATION flag and "
              f"nothing is excused",
              not _find(conj, "MANDATE_EXCUSED_BY_OVERLAP")
              and any(f.severity == "flag"
                      for f in _find(conj, "SCHEME_VIOLATION")))

    # REACHED: both endpoints answer another of their OWN groups.
    res = dis.inspect(draft, m_both)
    ex = _find(res, "MANDATE_EXCUSED_BY_OVERLAP")
    check("disjunctive, both endpoints pivots: the code fires",
          len(ex) == 1, ex[0].message if ex else "not emitted")
    check("it is a note — the mandate was relaxed by a declared coordinate, "
          "which is a disclosure and not a defect on the draft",
          bool(ex) and ex[0].severity == "note")
    check("and the flag it replaces is gone: this is the SAME pair, graded "
          "under the other reading",
          not _find(res, "SCHEME_VIOLATION"))
    check("the evidence names WHICH group excused WHICH line — the finding "
          "said neither until 2026-08-13, on the one reading where a line "
          "having more than one group is the whole subject (doctrine 2)",
          bool(ex) and "L1 answers B" in ex[0].evidence
          and "L2 answers C" in ex[0].evidence,
          ex[0].evidence[:80] if ex else "")
    rep = dis.grade(draft, m_both)
    check("grade() carries the same per-line reason in `excused_by`, so a "
          "caller reading the dict alone can see it too",
          rep["excused"] and rep["excused"][0].get("excused_by")
          == {1: ["B"], 2: ["C"]},
          str(rep["excused"][0].get("excused_by")) if rep["excused"] else "")

    # THE FIX, AND IT FAILS BEFORE IT. Drop C. L2 is now in exactly one
    # group; the pair still fails; the old rule excused it anyway because L1
    # (the pivot) answered B. L2 then answered NOTHING and no flag said so —
    # doctrine 20's vacuous pass, at the line, inside the module written to
    # close it.
    res1 = dis.inspect(draft, m_one)
    check("disjunctive, L2 in ONE group: NOTHING is excused — a line with no "
          "other group to answer has no 'rest' to be excused from",
          not _find(res1, "MANDATE_EXCUSED_BY_OVERLAP"))
    check("...and the violation stands as a FLAG, so the loop still asks for "
          "the revision L2 owes its only group",
          any(f.severity == "flag"
              for f in _find(res1, "SCHEME_VIOLATION")))
    rep1 = dis.grade(draft, m_one)
    check("grade() agrees: one violation, none excused",
          len(rep1["violations"]) == 1 and not rep1["excused"],
          f"{len(rep1['violations'])} violation(s), "
          f"{len(rep1['excused'])} excused")

    # A PARTITION HAS NO OVERLAP, so it can never reach this code however the
    # rule reads: `answers_another` searches the line's OTHER groups and a
    # line in a partition has none.
    part = SC.mandate(SC.mandate([[1, 2], [3, 4]], n_lines=4),
                      default_relation="class:RHYME")
    check("a mandate with no overlapping line excuses nothing under the "
          "disjunctive reading either — the code is named for the overlap "
          "and needs one",
          not dis.grade(draft, part)["excused"])

    # A LINE THAT FAILS ITS OTHER GROUP IS NOT EXCUSED BY IT. Under the
    # cover A={1,2}, B={2,3}, C={1,3} the drawn draft holds C and fails A and
    # B: L2 answers neither of its groups, so neither violation it is in may
    # be excused, though the other line of each pair answers C.
    chain = _overlap_mandate([[1, 2], [2, 3], [1, 3]], 4, "class:RHYME")
    check("CONTROL: read conjunctively, the drawn draft fails that cover's "
          "L1/L2 and L2/L3 and holds L1/L3",
          _violated(draft, chain) == [(1, 2), (2, 3)],
          str(_violated(draft, chain)))
    rep_c = dis.grade(draft, chain)
    check("disjunctive, a line that fails its other group as well: nothing "
          "is excused and both violations stand",
          not rep_c["excused"]
          and sorted(v["lines"] for v in rep_c["violations"])
          == [(1, 2), (2, 3)],
          f"excused {[v['lines'] for v in rep_c['excused']]}, violations "
          f"{sorted(v['lines'] for v in rep_c['violations'])}")

    # AN UNKNOWN ANSWER BUYS NO EXCUSAL. L4's end word written as a word no
    # dictionary reads (`CL.nonword`) leaves C={2,4} refused, so whether L2
    # answers C is unknown, and L1/L2 must stand.
    unread = list(draft)
    unread[3] = " ".join(CL.words_of(draft[3])[:-1]
                         + [CL.nonword("revise/overlap/unknown")])
    rep_u = dis.grade(unread, m_both)
    check("disjunctive, an endpoint whose other group cannot be read is not "
          "excused: two pairs judged, one refused, and L1/L2 stands",
          (rep_u["pairs_judged"], rep_u["pairs_refused"]) == (2, 1)
          and not rep_u["excused"]
          and [v["lines"] for v in rep_u["violations"]] == [(1, 2)],
          f"judged {rep_u['pairs_judged']}, refused "
          f"{rep_u['pairs_refused']}, excused "
          f"{[v['lines'] for v in rep_u['excused']]}, violations "
          f"{[v['lines'] for v in rep_u['violations']]}")

    # PER LINE, NOT PER GROUP. `satisfied[k]` — one boolean for a whole group
    # — was the other half of the same defect: a pivot that answers every
    # member of group B has ANSWERED B, and a failure between two OTHER
    # members of B is not its business.
    # The draft is `_inner_overlap()`: A={1,2}, B={2,5,6}, D={1,7}, and L5
    # and L6 end on one word.
    # REPINNED 2026-11-20 (owner's ruling: a word may rhyme with itself):
    # ~~class:RHYME~~ -- one word against itself passes that as identical
    # rhyme, so the groups declare `schema:perfect rhyme`, whose own onset
    # rule the same word fails, and B keeps a real internal fault.
    inner = _inner_overlap()
    m_inner = _overlap_mandate(OVERLAP_INNER, 7, "schema:perfect rhyme")
    check("CONTROL: L5 and L6 end on one word, and read conjunctively the "
          "seven-line cover's violations are exactly L1/L2 and L5/L6",
          CL.words_of(inner[4])[-1] == CL.words_of(inner[5])[-1]
          and _violated(inner, m_inner) == [(1, 2), (5, 6)],
          str(_violated(inner, m_inner)))
    rep_i = dis.grade(inner, m_inner)
    ex_i = [(v["lines"], v["label"]) for v in rep_i["excused"]]
    check("L2 answers every member of B in full, so its failure in A is "
          "excused even though B carries an internal REPEAT between two "
          "lines L2 is not part of",
          ex_i == [((1, 2), "A")], str(ex_i))
    check("...and B's own internal violation is NOT excused: neither L5 nor "
          "L6 has another group to answer",
          any(v["lines"] == (5, 6) for v in rep_i["violations"]),
          str([(v["lines"], v["label"]) for v in rep_i["violations"]]))


def test_scheme_unreadable_is_not_a_violation():
    print("\n32. `SCHEME_UNREADABLE` — a mandated pair the harness could not "
          "READ is UNKNOWN, not absent, and the three counts stay three "
          "(doctrine 79)")
    # Two drawn lines, and the same two with L1's last word replaced by a
    # word no dictionary reads (`CL.nonword`). The pair need not rhyme: the
    # readable draft is JUDGED either way, the other is refused.
    l1, l2 = (CL.words_of(l) for l in CL.lines(
        2, "revise/unreadable/pair", where=_judged_end))
    nonce = CL.nonword("revise/unreadable/end")
    readable = [" ".join(l1), " ".join(l2)]
    oov = [" ".join(l1[:-1] + [nonce]), readable[1]]
    m = SC.mandate([[1, 2]], n_lines=2)

    rep = R.grade(oov, m)
    check("mandated / judged / refused stay THREE counts, and the refusal "
          "is not charged to the comparator",
          (rep["pairs_mandated"], rep["pairs_judged"], rep["pairs_refused"])
          == (1, 0, 1),
          f"{rep['pairs_mandated']} / {rep['pairs_judged']} / "
          f"{rep['pairs_refused']}")
    check("a refusal is NOT a violation — the loop does not brief a writer "
          "to rewrite a line it could not read",
          not rep["violations"])

    res = R.inspect(oov, m)
    unread = _find(res, "SCHEME_UNREADABLE")
    check("the code fires, on BOTH lines of the pair: either end word being "
          "unreadable makes the RHYME unknown, and the writer needs to see "
          "that on the line they are looking at",
          len(unread) == 2 and sorted(res["per_line"])[:2] == [1, 2],
          unread[0].message if unread else "not emitted")
    check("it is a note, and it names the group the pair was mandated in",
          bool(unread) and unread[0].severity == "note"
          and "group(s) A" in unread[0].message)
    check("the evidence names the WORD that could not be read, not just the "
          "line — the refusal is a fact about the lexicon",
          bool(unread) and nonce in unread[0].evidence,
          unread[0].evidence[:90] if unread else "")

    briefs = R.brief(oov, m)
    b1 = next((b for b in briefs if b.line_no == 1), None)
    check("the line is briefed but gets NO candidate field: "
          "SCHEME_UNREADABLE is not in RHYME_FINDINGS, and 'the harness "
          "could not read this' is a different instruction to a writer than "
          "'this does not rhyme'",
          b1 is not None and not b1.candidates and not b1.forbidden_modal
          and not b1.forbidden_incumbent,
          f"candidates={len(b1.candidates) if b1 else '?'} "
          f"forbidden={len(b1.forbidden_modal) if b1 else '?'} "
          f"incumbent={(b1.forbidden_incumbent if b1 else '?')!r}")
    # THIS CHECK USED TO READ `not b1.must_answer` AS A SECOND PROOF OF THE
    # SENTENCE ABOVE, WHICH IS THE EXACT CONFLATION `brief()` WAS CARRYING —
    # repaired 2026-08-16 alongside it. The claim the check NAMES is about the
    # candidate FIELD; `must_answer` is the MANDATE, a different coordinate,
    # and the two were gated together. A line the mandate puts in a group is
    # in that group whether or not the harness could read its end word, so
    # the block is stated and the field is not, and BOTH halves are asserted
    # here rather than one standing in for the other.
    check("...and it IS told which group it is in, because the mandate "
          "declared one — the field is empty, the mandate is not",
          b1 is not None and len(b1.must_answer) == 1
          and b1.must_answer[0][0] == "A"
          and b1.must_rhyme_with == (2, l2[-1]),
          f"must_answer={b1.must_answer if b1 else '?'} "
          f"must_rhyme_with={b1.must_rhyme_with if b1 else '?'}")

    check("a readable draft under the same mandate emits none of it",
          not _find(R.inspect(readable, m), "SCHEME_UNREADABLE"))
    rep_ok = R.grade(readable, m)
    check("...and its pair is JUDGED rather than refused, so the counts "
          "move the way the two drafts differ",
          (rep_ok["pairs_judged"], rep_ok["pairs_refused"]) == (1, 0),
          f"{rep_ok['pairs_judged']} judged, {rep_ok['pairs_refused']} "
          f"refused")


def test_scope_reaches_the_collision_loop():
    print("\n33. `Mandate.scope` reaches the COLLISION LOOP — a pair the "
          "mandate does not speak about is UNDECLARED, not an unintended "
          "rhyme (doctrine 20/28), and not silence either (doctrine 24)")
    # DRAWN (the owner's rule of 1 Dec 2026), WITH ONE NEAR-RELATION PAIR
    # SUPPLIED OUTSIDE THE CHORUS (`near_supplied`): the all-three-kinds
    # check and the NEAR_COLLISION evidence below need one to judge.
    lines, at, partner, passed = near_supplied()
    for p in passed:
        print(f"          passed over: {p}")
    check("CONTROL: the song carries a near-relation collision outside the "
          "scope, supplied on the outro line, or the near-relation checks "
          "below judge nothing",
          lines is not None,
          f"L{partner}~L{at}, after {len(passed)} candidate(s) passed over")
    if lines is None:
        return
    groups = [[13, 17], [14, 16], [15, 19], [18, 20]]
    chorus = list(range(13, 21)) + list(range(33, 41))
    plain = SC.mandate(groups, n_lines=len(lines), returns=SONG_RETURN)
    scoped = SC.mandate(groups, n_lines=len(lines), returns=SONG_RETURN,
                        scope=chorus)

    rep_p, rep_s = R.grade(lines, plain), R.grade(lines, scoped)
    ins_p, ins_s = R.inspect(lines, plain), R.inspect(lines, scoped)

    # (1) THE MEASUREMENT THIS TEST EXISTS FOR. Before the fix these two runs
    # were BYTE-IDENTICAL: same 73 collisions, same 97 per-line findings, same
    # messages -- a declared coordinate changing nothing at all.
    # REPINNED 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5):
    # a collision is charged only when EVERY reading of both end words
    # reaches the collision cut (`Reviser._collides_however_sung`), and 12
    # of the 73 pairs end on a word with several readings, one of which does
    # not: L15 `again` (AH0 G EH1 N / AH0 G EY1 N) against frame, name, can,
    # flame, plain, name and rain; L7 `can` (K AE1 N / K AH0 N) against sum;
    # and L27 `fall` (F AO1 L / F AA1 L) against wall, wall, floor and
    # door. 8 of the 12 touched a line outside the
    # scope (L1/L15, L3/L15, L7/L15, L7/L41, L9/L27, L25/L27, L27/L29,
    # L27/L31) and 4 sat inside it (L15 against L34/L35/L36/L39). No pair
    # joined. superseded: 73 collisions, 49 UNDECLARED.
    # REPINNED 2026-10-18, A DECLARED RETURN IS NOT A COLLISION (song "Last
    # Run"; `test_a_declared_return_is_not_a_collision`): 61 -> 47. The 14
    # that left are ALL inside the scope and every one is a pair this
    # mandate requires, now in `required_echoes`: the five declared returns
    # 13~33, 17~37, 18~38, 19~39 and 20~40 (REQUIRE_RETURN; L40 `hold` is
    # not L20 `told`, which RETURN_NOT_VERBATIM still flags), and the rhymes
    # carried through them -- 13~37, 17~33, 18~40, 19~35, 20~38, 33~37,
    # 34~36, 35~39, 38~40 (REQUIRE_RHYME). No out-of-scope pair moved, so
    # the 41 UNDECLARED are exactly the 41 they were. superseded: 61.
    # REPINNED 2026-10-30, THE SOUND INVENTORY (M-322): 47 -> 30, 41 -> 30
    # UNDECLARED. 17 near-relations left and none joined: frame, name and
    # flame gained the pane-type reading (EE1) and no longer collide under
    # every reading with rain or plain (spelled ai, EY1 only); floor and
    # door gained non-rhotic and FORCE readings against wall; told gained
    # the toe-type reading against showed. 11 touched a line outside the
    # scope (L1/L19, L1/L35, L1/L39, L3/L19, L3/L35, L3/L39, L4/L11, L9/L29,
    # L9/L31, L25/L29, L25/L31) and 6 sat inside it (L19/L34, L19/L36,
    # L34/L35, L34/L39, L35/L36, L36/L39), so every collision left is
    # outside the scope. superseded: 47, 41 UNDECLARED.
    # THE COUNTS ARE IDENTITIES BETWEEN THE TWO RUNS (drawn song,
    # 2026-12-06). The written song pinned 30 of 30. On a drawn song how
    # many pairs collide is the engine's to say, since a collision needs
    # every reading of both end words, and its lexicon holds readings the
    # dictionary file does not. What the scope must do holds at every seed:
    # the UNDECLARED collisions are exactly the unscoped run's collisions
    # that touch a line outside the scope.
    inside = set(scoped.scope)
    outside = {tuple(c["lines"]) for c in rep_p["collisions"]
               if not set(c["lines"]) <= inside}
    und = [c for c in rep_s["collisions"] if c.get("undeclared")]
    check("the scoped run marks the collisions that touch a line the mandate "
          "does not speak about",
          outside and {tuple(c["lines"]) for c in und} == outside,
          f"{len(und)} of {len(rep_s['collisions'])} collisions are "
          f"UNDECLARED, and {len(outside)} of the unscoped run's touch a "
          f"line outside the scope; the mandate speaks about "
          f"{len(scoped.scope)} of {len(lines)} lines. Before 2026-08-13 "
          f"`grade()`'s collision loop never asked `Mandate.scope` at all "
          f"(on the written song, 0 of 73)")
    check("and the UNSCOPED mandate marks none of them — the default path is "
          "the one every production mandate takes",
          not any(c.get("undeclared") for c in rep_p["collisions"]))

    # (2) RELABEL, NEVER DELETE (doctrine 24). The SET is the same set.
    check("the collision SET is unchanged by the scope — the same pairs",
          {c["lines"] for c in rep_p["collisions"]}
          == {c["lines"] for c in rep_s["collisions"]},
          "suppressing them would make a scoped run indistinguishable from "
          "one where those pairs were checked and came back clean, which is "
          "doctrine 20's collapse pointed the other way -- and an unmandated "
          "rhyme is quite often the best thing in a song")
    by_p = collections.Counter(f.code for fs in ins_p["per_line"].values()
                               for f in fs if f.code in COLLISION_FINDINGS)
    by_s = collections.Counter(f.code for fs in ins_s["per_line"].values()
                               for f in fs if f.code in COLLISION_FINDINGS)
    # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): the 8
    # out-of-scope pairs that no longer collide under every reading (see
    # the first check of this section) leave the fourth code with them.
    # MEASURED: unscoped 32+21+8 = 61 -> scoped 41 UNDECLARED + 10 + 6 + 4.
    # superseded: COLLISION_UNDECLARED == 49.
    # 2026-10-30 (M-322): the 11 out-of-scope near-relations named in the
    # first check leave the fourth code. MEASURED: unscoped 22+4+4 = 30 ->
    # scoped 30 UNDECLARED. superseded: COLLISION_UNDECLARED == 41.
    kinds = ("SCHEME_COLLISION", "NEAR_COLLISION", "REPEAT_ACROSS_GROUPS")
    drop = {k: by_p[k] - by_s[k] for k in kinds}
    check("every collision finding the scoped run drops it RE-EMITS under the "
          "fourth code — the partition is exact, nothing is silenced",
          sum(by_p.values()) == sum(by_s.values())
          and by_s["COLLISION_UNDECLARED"] == sum(drop.values()) > 0
          and by_p["COLLISION_UNDECLARED"] == 0,
          f"unscoped {dict(by_p)}  ->  scoped {dict(by_s)}")
    # REPINNED 2026-09-24, #375's N-relation model: ~~(25, 20, 4)~~ ->
    # (24, 21, 4). ONE pair moved kind and none left the 49: L7/L15
    # 'can' ~ 'again' (0.936) was RHYME under `nucleus_agreement="scalar"`
    # (AE~EH rounded up) and is CONSONANCE alone under "licensed", so its
    # collision is a NEAR_COLLISION now. MEASURED on this tree and on #375's
    # parent 1f9678e6, the 49 pair for pair. Still all three kinds.
    # REPINNED 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5):
    # ~~(24, 21, 4)~~ -> (22, 15, 4). The 8 out-of-scope pairs that left the
    # set were 2 rhymes (L9/L27 and L25/L27, wall ~ fall: `fall` also reads
    # F AA1 L) and 6 near-relations (L1/L15, L3/L15, L7/L15, L7/L41,
    # L27/L29, L27/L31); no repeat moved, and no pair changed kind. Still
    # all three kinds.
    # REPINNED 2026-10-30 (M-322): ~~(22, 15, 4)~~ -> (22, 4, 4). The 11
    # out-of-scope pairs that left were all near-relations; no rhyme or
    # repeat moved. Still all three kinds.
    check("...and it is drawn from ALL THREE relation types, so the code is "
          "not a rename of one of them",
          all(drop[k] > 0 for k in kinds),
          f"{drop} (on the written song 22 rhymes + 4 near-relations + "
          f"4 repeats; drawn, the near-relation pair is supplied and the "
          f"repeats are the builder's end words used twice)")

    # (3) WHAT THE FINDING SAYS. `FREE` is the word doctrine 28 exists to keep
    # apart from UNDECLARED, and the old rendering printed exactly it: a line
    # in no group prints as `free`, and out-of-scope lines are in no group.
    uf = [f for fs in ins_s["per_line"].values() for f in fs
          if f.code == "COLLISION_UNDECLARED"]
    # The old rendering was `L1 (free) and L3 (free) ...`. The message quotes
    # the two end words, so a drawn end word can itself contain `free`; the
    # check reads the rendering's own token (drawn song, 2026-12-06: seed 1).
    check("no UNDECLARED collision is described to the writer as `free` — "
          "'cannot tell' and 'nothing required here' are different answers",
          uf and not any("(free)" in f.message for f in uf),
          f"{len(uf)} finding(s); before the fix all 49 were rendered "
          f"`L1 (free) and L3 (free) RHYME and share no mandated group`")
    check("it names WHICH line is outside the scope, and what the pair WOULD "
          "have been called if the mandate reached it",
          bool(uf) and all("DOES NOT SPEAK" in f.message for f in uf)
          and any("would be reported as SCHEME_COLLISION" in f.evidence
                  for f in uf)
          and any("would be reported as NEAR_COLLISION" in f.evidence
                  for f in uf),
          uf[0].message if uf else "not emitted")
    check("it is a NOTE, never a flag: the mandate declined to speak here, so "
          "this cannot be a thing the loop asks a writer to change "
          "(doctrine 7)",
          bool(uf) and all(f.severity == "note" for f in uf))

    # (4) SAID ONCE, ABOUT THE MANDATE. Doctrine 1: state the assumption.
    disc = [f for f in ins_s["whole"] if f.code == "MANDATE_SCOPE_DECLARED"]
    # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): the two
    # counts follow the 12 pairs that no longer collide under every reading
    # -- 4 inside the scope (L15's `again` against L34/L35/L36/L39) and 8
    # outside it. MEASURED: "of its 61 collision(s), 20 are inside that
    # scope and 41 touch a line it does not speak about". superseded: 24
    # inside, 49 outside, of 73.
    # REPINNED 2026-10-18: the 14 declared-return pairs listed in this
    # section's first check were all inside the scope, so "of its 61, 20
    # inside" -> "of its 47, 6 inside"; the 41 outside do not move.
    # REPINNED 2026-10-30 (M-322): the 17 pairs named in the first check
    # leave both counts: "of its 47, 6 inside, 41 outside" -> "of its 30, 0
    # inside, 30 outside". The two counts are still printed separately.
    check("the scope itself is disclosed once, with the two counts kept "
          "SEPARATE (doctrine 79)",
          len(disc) == 1
          and f"{len(scoped.scope)} of {len(lines)}" in disc[0].message
          and f"{len(rep_s['collisions'])} collision(s), "
              f"{len(rep_s['collisions']) - len(und)} are inside that scope"
              in disc[0].message
          and f"{len(und)} touch a line it does not speak about"
              in disc[0].message,
          disc[0].message if disc else "not emitted")
    check("and an unscoped mandate discloses nothing, because it has nothing "
          "to disclose — it speaks about every line",
          not [f for f in ins_p["whole"]
               if f.code == "MANDATE_SCOPE_DECLARED"])

    # (5) THE CUT NOTE IS A STATEMENT ABOUT THE CUT, so it counts the same
    # near-relations either way -- the scope changes who is charged, never
    # which pairs the scalar-only cut let through.
    cut_p = [f for f in ins_p["whole"]
             if f.code == "COLLISION_CUT_IS_SCALAR_ONLY"]
    cut_s = [f for f in ins_s["whole"]
             if f.code == "COLLISION_CUT_IS_SCALAR_ONLY"]
    check("`COLLISION_CUT_IS_SCALAR_ONLY` reports the same count with the "
          "scope on and off",
          len(cut_p) == len(cut_s) == 1
          and cut_p[0].message == cut_s[0].message,
          cut_s[0].message if cut_s else "not emitted")

    # (6) A MERGE CAN NEVER BE UNDECLARED, and that is not luck:
    # `_normalise_scope` REFUSES a scope that leaves out a line the mandate's
    # own groups or returns name, so every group member is in scope.
    absorbed = {(i, j) for mg in ins_s["merges"] for i, j, *_ in mg["edges"]}
    check("no edge absorbed into a group merge is UNDECLARED — a scope that "
          "excluded a mandated line would have been REFUSED at construction",
          all(not c.get("undeclared") for c in rep_s["collisions"]
              if tuple(c["lines"]) in absorbed),
          f"{len(absorbed)} absorbed edge(s)")

    # (7) THE SMALL CASE, checkable in one step (doctrine 94's shape: a
    # constructed fixture beside the real one): the cliché draft, whose
    # L2/L4 rhyme while this mandate speaks only about L1/L3.
    # REPOINTED 2026-10-30 (M-322): the typed draft's L2/L4 end words stopped
    # colliding under every reading when one of them gained a derived reading
    # the other did not, so both runs were empty, and two typed lines took
    # their place. DRAWN SINCE 2026-12-07: `_cliche` reads each end word one
    # way where it ends a line (`_read_one_way`), which is the property those
    # two lines were typed for, and holds L2/L4 by the grade.
    small, rc = _cliche()
    m4 = SC.mandate([[1, 3]], n_lines=4, scope=[1, 3])
    ins4 = rc.inspect(small, m4)
    got = [f.code for fs in ins4["per_line"].values() for f in fs
           if f.code in COLLISION_FINDINGS]
    plain4 = [f.code for fs in rc.inspect(small, SC.mandate([[1, 3]],
                                                            n_lines=4))
              ["per_line"].values() for f in fs
              if f.code in COLLISION_FINDINGS]
    check("four lines: L2/L4 rhyme, the mandate speaks only about L1/L3, so "
          "that one collision is UNDECLARED — and is SCHEME_COLLISION under "
          "the same mandate with no scope",
          got == ["COLLISION_UNDECLARED"] and plain4 == ["SCHEME_COLLISION"],
          f"scoped {got}, unscoped {plain4}")

    # (8) A SCOPE THAT COVERS EVERY LINE IS NOT A NARROWING. It is still a
    # DECLARATION, so it is still disclosed -- but no pair can be UNDECLARED
    # under it, and every collision code is what it was.
    full = SC.mandate(groups, n_lines=len(lines), returns=SONG_RETURN,
                      scope=list(range(1, len(lines) + 1)))
    ins_f = R.inspect(lines, full)
    by_f = collections.Counter(f.code for fs in ins_f["per_line"].values()
                               for f in fs if f.code in COLLISION_FINDINGS)
    check("a scope over EVERY line reproduces the unscoped collision codes "
          "exactly, and discloses itself as speaking about all of them",
          by_f == by_p and not by_f["COLLISION_UNDECLARED"]
          and any(f"{len(lines)} of {len(lines)}" in f.message
                  for f in ins_f["whole"]
                  if f.code == "MANDATE_SCOPE_DECLARED"),
          f"{dict(by_f)} -- `scope` is a claim about what the mandate "
          f"COVERS, and covering everything is the same claim the empty "
          f"tuple makes implicitly")


# The drafts tests 34 and 36 discriminate on, drawn (`_readability_drafts`,
# `_substituted_draft`). Every one is four lines, and only L1/L2 are ever
# mandated -- L3/L4 are FREE, which is the whole point.

#: The words of the pairs this file declares a cliché: no drawn end word is
#: one of them, so a drawn pair never trips the declared list.
_CLICHE_WORDS = frozenset().union(*DECLARED_CLICHES)


def _rd_end(line):
    """A `_judged_end` line whose end word is in no declared cliché pair."""
    return _judged_end(line) and CL.words_of(line)[-1] not in _CLICHE_WORDS


def _swap_last(line, token):
    """`line` with its last whitespace-separated token replaced by `token`."""
    head, _, _ = line.rstrip().rpartition(" ")
    return f"{head} {token}" if head else token


#: How many drawn draft sets `_readability_drafts` and `_substituted_draft`
#: try before they fail by name.
DRAFT_TRIES = 12


def _flags(res):
    """-> the sorted (code, lines) of every flag an `inspect()` result files,
    whole-draft and per line."""
    return sorted({(f.code, tuple(f.locations)) for f in res["whole"]
                   if f.severity == "flag"}
                  | {(f.code, (ln,)) for ln, fs in res["per_line"].items()
                     for f in fs if f.severity == "flag"})


def _stray_flags(whole_of, lines_of):
    """-> the flags that stand anywhere but on L1/L2: every whole-draft flag
    of the `inspect()` result `whole_of`, and every flag `lines_of` files on
    a line other than L1/L2."""
    return sorted({(f.code, "whole") for f in whole_of["whole"]
                   if f.severity == "flag"}
                  | {(f.code, ln) for ln, fs in lines_of["per_line"].items()
                     if ln not in (1, 2) for f in fs if f.severity == "flag"})


@functools.lru_cache(maxsize=1)
def _readability_drafts():
    """-> {name: draft}, the drafts tests 34 and 36 read, drawn once.

    The head is three drawn lines: a rhyme pair (`CL.draw_pairs`, the
    partner's word drawn evenly and spelled differently) and a third line,
    each ending on a word the engine reads one way and that is in no
    declared cliché pair (`_rd_end`). `nonword` is a drawn string no
    dictionary reads (`CL.nonword`). The fourth lines:

    - `good`: a drawn line.
    - `free`: `good` with its last word replaced by the nonword.
      DISCRIMINATING: the unreadable end word stands on a line the mandate
      leaves FREE, so `refusals_for_pairs` -- which is scoped to MANDATED
      pairs -- never sees it. Under a mandate that declares L3/L4 too it
      is the NON-DISCRIMINATING input a reader reaches for first.
    - `piece`: a drawn line whose last word is joined by a hyphen to the
      nonword. DISCRIMINATING, the OTHER cause: a line-final COMPOUND whose
      last piece is unread is `UNREADABLE_END_WORD_PIECE`, not
      `UNREADABLE_END_WORD`.
    - `notokens`: the good line's last word in parentheses, a line with no
      word tokens once the parenthetical is stripped. NON-DISCRIMINATING for
      a second, different reason -- see test 34.

    A set is kept only when, with `good` as L4 and L1/L2 mandated, the
    draft carries no flag and the grade judges the mandated pair and holds
    it: every finding test 34 reads must come from L4's end word, and a
    whole-draft flag (the floor's share of grammar words, which a short
    drawn draft can cross) would stop the loop before any round. A set
    that fails is passed over and printed; this is the CONTROL test 34
    states first."""
    m12 = SC.mandate([[1, 2]], n_lines=4)
    for at in range(1, DRAFT_TRIES + 1):
        tag = "revise/readability" + ("" if at == 1 else f"/{at}")
        (first, second), = CL.draw_pairs(1, f"{tag}/head", "rhyme",
                                         where=_rd_end, spread=True,
                                         unlike_spelling=True)
        third, good, piece = (CL.lines(1, f"{tag}/{part}", where=_rd_end)[0]
                              for part in ("third", "free", "piece"))
        head = [first, second, third]
        flagged = _flags(R.inspect(head + [good], m12))
        held = R.grade(head + [good], m12)
        if flagged:
            print(f"  readability drafts {at} passed over: the draft with a "
                  f"readable L4 carries the flag(s) {flagged}")
            continue
        if (held["pairs_judged"], len(held["violations"])) != (1, 0):
            print(f"  readability drafts {at} passed over: the grade does "
                  "not judge and hold the mandated L1/L2")
            continue
        nonword = CL.nonword(tag)
        last = CL.words_of(good)[-1]
        return {"head": head, "nonword": nonword, "good": head + [good],
                "free": head + [_swap_last(good, nonword)],
                "piece": head + [_swap_last(
                    piece, f"{CL.words_of(piece)[-1]}-{nonword}")],
                "notokens": head + [f"({last})"]}
    raise RuntimeError(f"readability drafts: none of {DRAFT_TRIES} drawn "
                       f"sets carries no flag with its mandated pair held "
                       f"(LYRIC_DRAW_SEED={CL.seed()})")


@functools.lru_cache(maxsize=1)
def _substituted_draft():
    """-> (draft, readable, nonword, substitute): four drawn lines for test
    36, L4 a drawn line with the drawn nonword (`CL.nonword`) after its last
    word, so the last word that READS is that line's own last word,
    `substitute`; and `readable`, the same draft with that drawn line as L4.
    The nonword reads in no dictionary, so the substitute is a plausible
    word and nothing about the output looks wrong.

    The loop test 36 runs under `m12` (L1/L2 mandated) has one thing to
    act on, the mandated pair: the round it takes is the repair of a
    VIOLATION. A draft is kept only when the grade names a violation on
    L1/L2, and no flag stands anywhere else: none whole-draft on the draft
    itself (a whole-draft flag stops the loop before any round, whatever
    the lines say, and the floor's thresholds read the draft's own token
    count) and none on L3 or L4 with the readable L4 (each would start a
    round of its own). The line flags are read with the readable L4
    because what the nonword makes the engine file on L4 is what test 36
    checks, so it may not choose the draft. A draft that fails either is
    passed over and printed; these are the two CONTROLs test 36 states,
    read off the drawn words, never off the loop's rounds or stop
    reason."""
    m12 = SC.mandate([[1, 2]], n_lines=4)
    for at in range(1, DRAFT_TRIES + 1):
        first, second, third, last = CL.lines(
            4, f"revise/substituted/{at}", where=_rd_end)
        nonword = CL.nonword(f"revise/substituted/{at}")
        readable = [first, second, third, last]
        draft = readable[:3] + [f"{last.rstrip()} {nonword}"]
        held = not any(tuple(v["lines"]) == (1, 2)
                       for v in R.grade(draft, m12)["violations"])
        stray = _stray_flags(R.inspect(draft, m12), R.inspect(readable, m12))
        if held:
            print(f"  substituted draft {at} passed over: the grade holds "
                  "its L1/L2, so there is no violation to repair")
        elif stray:
            print(f"  substituted draft {at} passed over: it carries the "
                  f"flag(s) {stray} beside L1/L2's")
        else:
            return draft, readable, nonword, CL.words_of(last)[-1]
    raise RuntimeError(f"substituted draft: none of {DRAFT_TRIES} drawn "
                       f"drafts has a violation on L1/L2 and no flag but "
                       f"L1/L2's "
                       f"(LYRIC_DRAW_SEED={CL.seed()})")


def test_the_readability_report_joins_the_revision_loop():
    print("\n34. `quality/readability.py`'s own report REACHES `inspect()` — "
          "the records `_matrix` already computes on every run stop being "
          "thrown away (CLAUDE.md known gap 8)")
    m12 = SC.mandate([[1, 2]], n_lines=4)
    rd = _readability_drafts()
    flagged = _flags(R.inspect(rd["good"], m12))
    held = R.grade(rd["good"], m12)
    check("CONTROL: with a readable L4 the draft carries no flag and its one "
          "mandated pair is judged and holds, so every finding below comes "
          "from L4's end word",
          not flagged and (held["pairs_judged"], len(held["violations"]))
          == (1, 0),
          f"flags {flagged}; {held['pairs_judged']} judged, "
          f"{len(held['violations'])} violated")

    # -- THE DISCRIMINATING INPUT ------------------------------------------
    res = R.inspect(rd["free"], m12)
    got = _find(res, "UNREADABLE_END_WORD")
    check("an unreadable end word on a line the mandate leaves FREE is "
          "reported at all — before this join it produced NOTHING, while "
          "`readability.report` on the same lines called it a flag",
          len(got) == 1 and got[0].locations == [4],
          got[0].message if got else "not emitted")
    check("...and it is filed on the LINE it is about, so a writer reading "
          "L4's brief sees it",
          4 in res["per_line"]
          and any(f.code == "UNREADABLE_END_WORD" for f in res["per_line"][4]))
    check("the evidence names the WORD, not just the line",
          bool(got) and rd["nonword"] in got[0].evidence,
          got[0].evidence[:80] if got else "")

    # -- THE SEVERITY DECISION ---------------------------------------------
    check("it is a NOTE here though `readability.report` calls it a FLAG: a "
          "refusal is not a violation (doctrine 79) and `verify()` gates "
          "acceptance on `new_flags` alone",
          bool(got) and got[0].severity == "note",
          f"severity {got[0].severity!r}" if got else "")
    src = {f.code: f.severity for f in RD.report(R.lex, rd["free"])["findings"]}
    check("...and the asymmetry is REAL rather than assumed — the source "
          "module really does say flag for this code",
          src.get("UNREADABLE_END_WORD") == "flag", f"readability.py: {src}")
    unread = _find(R.inspect(rd["free"], SC.mandate([[1, 2], [3, 4]],
                                                    n_lines=4)),
                   "SCHEME_UNREADABLE")
    check("INTERNAL CONSISTENCY is what forces the note: `SCHEME_UNREADABLE` "
          "— the SAME refusal on a pair the mandate DECLARED — is a note, so "
          "a flag here would fail an unmandated line HARDER than a mandated "
          "one",
          bool(unread) and all(f.severity == "note" for f in unread))
    check("the downgrade says so in its own evidence rather than silently, "
          "and names the coordinate that changes the answer",
          bool(got) and "NOTE" in got[0].evidence
          and "fallback" in got[0].evidence)

    # -- THE SECOND CAUSE, WHICH IS A SEPARATE CODE ------------------------
    piece = _find(R.inspect(rd["piece"], m12), "UNREADABLE_END_WORD_PIECE")
    check("the `piece` cause arrives under its OWN code — the two partition "
          "and must not be summed (doctrine 44's separation)",
          len(piece) == 1 and piece[0].locations == [4]
          and piece[0].severity == "note",
          piece[0].message if piece else "not emitted")

    # -- THE TWO INPUTS THAT CANNOT DISCRIMINATE, PINNED BESIDE THEM -------
    # (a) THE OBVIOUS ONE. Put the identical word on a MANDATED line and the
    # loop ALREADY said something about it before this join existed, because
    # `refusals_for_pairs` covers mandated pairs. A test asserting only "L4
    # carries a readability finding" is GREEN against the pre-fix code here --
    # and note that `"UNREAD" in "SCHEME_UNREADABLE"` is True, so even a
    # substring filter is fooled. Only naming the CODE discriminates.
    res_m = R.inspect(rd["free"], SC.mandate([[1, 2], [3, 4]], n_lines=4))
    loose = [f.code for f in res_m["per_line"].get(4, []) if "UNREAD" in f.code]
    check("NON-DISCRIMINATING (a): on a MANDATED line a loose 'L4 carries a "
          "readability finding' assertion is GREEN with or without this "
          "join — `SCHEME_UNREADABLE` is already there and its own name "
          "contains 'UNREAD', so even a substring filter is fooled",
          "SCHEME_UNREADABLE" in loose,
          f"L4 carries {sorted(loose)}; the pre-fix code supplies the first "
          f"on its own, so only naming the CODE discriminates")
    # (b) THE BOUNDARY THAT RETURNS EARLY. A line that is one word in
    # parentheses looks like the perfect unreadable line -- its record says
    # `readable: False` and its reason says the harness could not anchor it
    # -- but the parenthetical is stripped, so `readability.countable` is
    # False for it (no word tokens), `report()` emits nothing and the loop
    # is silent BOTH before and after this change. The word is the good
    # line's own end word, which reads: what empties the line is the
    # stripping, not the word.
    rec = readability_records(R.lex, rd["notokens"])[3]
    res_n = R.inspect(rd["notokens"], m12)
    check("NON-DISCRIMINATING (b): a line with NO word tokens records "
          "`readable=False` and still yields no finding — `countable()` "
          "drops it before the changed line runs, so this fixture is green "
          "either side of the fix",
          rec["readable"] is False and rec["final_token"] is None
          and not RD.countable(rd["notokens"][3])
          and not [f for f in res_n["per_line"].get(4, [])
                   if "UNREADABLE_END" in f.code],
          f"reason: {rec['reason']}")

    # -- THE STOP CONDITIONS ARE UNMOVED -----------------------------------
    from quality.loop import revise_loop
    lr = revise_loop(R, rd["free"], m12)
    check("`revise_loop` still returns SUCCESS on this draft: a per-line "
          "NOTE is briefed and disclosed and starts no round, so none of the "
          "three stop conditions moved",
          lr.stop_reason == "success" and not lr.unresolved,
          f"{lr.stop_reason}, {len(lr.rounds)} round(s), "
          f"unresolved {[b.line_no for b in lr.unresolved]}")
    b4 = next((b for b in R.brief(rd["free"], m12) if b.line_no == 4), None)
    check("...and L4 IS briefed, with no candidate field: the code is not in "
          "RHYME_FINDINGS, so the writer is handed the fact and not a list "
          "of rhyme words the finding has no use for",
          b4 is not None and not b4.candidates,
          "briefed" if b4 else "L4 absent from the brief")

    # -- THE BLAST RADIUS AT `verify()`, WHICH IS WHERE A NEW CODE BITES ---
    # `verify()` diffs the WHOLE finding set and gates on `new_flags`, so a
    # new CODE moves two things. Both are measured here rather than argued,
    # and both move the right way.
    good = rd["good"]
    fix = R.verify(rd["free"], good, m12, targeted=[4])
    check("a revision that makes an unreadable line READABLE is now ACCEPTED "
          "— pre-fix `fixed` was empty here and the loop rejected it as "
          "'nothing was fixed', calling a real repair a no-op",
          fix["accepted"] and (4, "UNREADABLE_END_WORD") in fix["fixed"],
          f"fixed {fix['fixed']}, accepted {fix['accepted']}")
    brk = R.verify(good, rd["free"], m12, targeted=[4])
    check("...and the reverse is DISCLOSED and still cannot reject: a "
          "revision that makes a line unreadable lands in `new_notes`, never "
          "`new_flags`, so doctrine 7 holds — pre-fix it landed nowhere and "
          "the loop could not see the regression at all",
          (4, "UNREADABLE_END_WORD") in brk["new_notes"]
          and (4, "UNREADABLE_END_WORD") not in brk["new_flags"],
          f"new_notes {brk['new_notes']}, new_flags {brk['new_flags']}")

    # -- THE RECORDS THE TWO PATHS READ CANNOT DISAGREE --------------------
    # `report(lex, lines)` recomputes `readability_records` without the
    # anchors `_matrix` already holds. The only field these findings read is
    # `final_unreadable`, which is `not line_anchors(...)`; `promote` is the
    # one coordinate that differs between the two calls, and it is a bool.
    flips = 0
    for text in rd["free"] + rd["piece"] + drawn_mandate()[0]:
        a_t, _, _ = line_anchors(R.lex, text, promote=True)
        a_f, _, _ = line_anchors(R.lex, text, promote=False)
        flips += (not a_t) != (not a_f)
    check("`promote` — the one coordinate `_matrix` passes and `report` does "
          "not — cannot flip `final_unreadable`, so recomputing the records "
          "is not a second opinion (doctrine 1)",
          flips == 0,
          f"0 flips over {len(rd['free'] + rd['piece'] + drawn_mandate()[0])} "
          f"lines, at BOTH values of the boolean")


def test_overlapping_spans_reaches_the_loop_not_only_fit():
    print("\n35. `OVERLAPPING_SPANS` reaches `Reviser._meter_findings` — one "
          "check, two surfaces (CLAUDE.md known gap 9)")
    # Two lines in ONE section that share bar-time. An overlap is a relation
    # BETWEEN lines, so `fit_line` cannot see it from inside one and this loop
    # reported nothing about it while `fit` printed it on the same file.
    # The overlap is read off the places alone (`fit.overlap_findings`
    # intersects bar, beat and duration), so the four lines are drawn: no
    # check reads their words. L1 is the first line of its draw that the
    # meter reader reads more than one way (`fit.read_line(...).disputed`: a
    # word in it has readings that disagree on what the bar must hold), so
    # it is judged on a chosen reading and the evidence check below covers
    # that reading at every seed. Each line passed over for it is printed,
    # and the CONTROL below states the premise.
    chosen = None
    for k, cand in enumerate(CL.lines(40, "revise/overlap/chosen",
                                      where=_FILLER), 1):
        if FT.read_line(_bare(cand)).disputed:
            chosen = _bare(cand)
            break
        print(f"    passed over draw {k} of revise/overlap/chosen: the meter "
              f"reader reads each of its words one way")
    rest = [t for t in (_bare(l) for l in CL.lines(4, "revise/overlap/lines",
                                                    where=_FILLER))
            if t != chosen][:3]
    texts = [chosen or rest[0]] + rest
    places = [(1, 1, 16), (1, 2, 8), (3, 1, 4), (4, 1, 4)]
    bp = {"bpm": 120, "meter": "4/4",
          "sections": [{"name": "verse1", "bars": 4, "start_bar": 1,
                        "function": "verse",
                        "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
          "lines": [{"text": t, "bar": bar, "beat": beat,
                     "duration": dur, "section": "verse1"}
                    for t, (bar, beat, dur) in zip(texts, places)]}
    lines = [l["text"] for l in bp["lines"]]
    m = SC.mandate([[3, 4]], n_lines=4)
    sub = FT.Subdivision(slots_per_pulse=2, source="test 35")

    res = R.inspect(lines, m, blueprint=bp, subdivision=sub)
    ov = _find(res, "OVERLAPPING_SPANS")
    check("the revision loop reports the overlap the `fit` verb reports — "
          "before the wiring `fit` printed `over 4` on this blueprint and "
          "`song` printed twelve meter findings and never mentioned it",
          len(ov) == 8, f"{len(ov)} finding(s)")
    check("BOTH members of each overlapping pair are told, not only the "
          "later one — an overlap is symmetric and a writer looking at "
          "either line needs to see it",
          sorted({l for f in ov for l in f.locations}) == [1, 2, 3, 4])
    # `ov` is asserted NON-EMPTY inside the same condition on purpose: an
    # `all()` over an empty list is vacuously true, which is precisely how a
    # pin goes on passing after the thing it guards has disappeared (this
    # repo's own commit 044b169, "the pin guarding the stale number was
    # quantifying over an empty list").
    check("it is a NOTE: `fit.py` marks an overlap satisfiable (two vocal "
          "parts sharing a pulse is legal), and `_meter_findings` keeps that "
          "module's severity rather than forming a second opinion",
          bool(ov) and all(f.severity == "note" for f in ov),
          f"{len(ov)} finding(s), all note" if ov else "VACUOUS: none emitted")

    # THE SAME ARITHMETIC, NOT A SECOND COPY. `fit_song` and `_meter_findings`
    # both call `fit.overlap_findings`, so the evidence strings must be equal
    # character for character -- that is what makes this one check rather than
    # two that happen to agree today.
    #
    # `inspect` adds what it adds to every meter finding it files: a
    # finding's condition, and, when a word of the line has readings that
    # disagree on what the bar must hold, the whole reading the line was
    # judged on (THE ANY-READING RULE, "READ AS" in `revise.py`). The fit
    # surface records that same reading on its own line, so the expected
    # evidence is the fit surface's with those two clauses, built from the
    # fit surface's own line. L1 holds such a word by construction.
    song = FT.fit_song(bp, subdivision=sub)
    check("CONTROL: L1 is judged on a chosen reading and carries an overlap "
          "finding, so the comparison below covers the reading `inspect` "
          "adds to its evidence",
          bool(song.lines[0].units.reading)
          and any(f.code == "OVERLAPPING_SPANS" for f in song.lines[0].findings),
          f"{sum(1 for l in song.lines if l.units.reading)} line(s) judged on "
          f"a chosen reading")

    def _as_inspect(line, f):
        ev = f.evidence
        if f.conditional_on:
            ev += f" CONDITIONAL ON: {f.conditional_on}"
        if line.units.reading:
            ev += f" READ AS: {line.units.describe_reading()}"
        return ev

    from_fit = sorted(_as_inspect(l, f) for l in song.lines
                      for f in l.findings if f.code == "OVERLAPPING_SPANS")
    check("the evidence is byte-identical to the `fit` surface's, with the "
          "reading the line was judged on — one function, two callers, so "
          "the two cannot drift",
          from_fit == sorted(f.evidence for f in ov),
          f"{len(from_fit)} from `fit_song`, {len(ov)} from `inspect`; "
          f"{sum(1 for l in song.lines if l.units.reading)} line(s) judged "
          f"on a chosen reading")

    # NON-DISCRIMINATING, and it is what every shipped fixture would give:
    # all four blueprints in `quality/fixtures/` have ZERO overlapping lines,
    # which is exactly why this wiring cost no test churn -- and exactly why
    # a test built on one of them proves nothing about it. An overlap is a
    # property of the places, so it is read off the drawn song
    # (`DB.song`), which keeps the shipped song's places and draws its words.
    clean = FT.fit_song(DB.song())
    check("NON-DISCRIMINATING: the song's places hold NO overlapping "
          "lines, so it reports zero either side of the fix — the wiring is "
          "invisible to every fixture this suite already had",
          not [f for l in clean.lines for f in l.findings
               if f.code == "OVERLAPPING_SPANS"],
          "which is why the gap survived: no existing fixture could see it")


def test_stanza_lock_reaches_the_loop_not_only_the_grid_verb():
    print("\n36. the SHAPE layer reaches `Reviser._function_findings` — "
          "`stanza_lock` was computed by a function no grading path called")
    from quality import grid as GR

    # THE CLICHE, CONSTRUCTED, and `stanza_lock`'s own docstring names it:
    # "sixteen bars of 4/4 carrying four lines, repeated. Nothing in this repo
    # could see that before -- the rhyme checker would certify it as clean,
    # because every check it had was about words." Four 4-bar sections of 4/4,
    # four lines each, every line on beat 1 and 4 beats long.
    secs = [("verse1", "verse"), ("chorus", "chorus"),
            ("verse2", "verse"), ("chorus2", "chorus")]
    bp = {"sections": [{"name": n, "bars": 4, "start_bar": 1 + 4 * i,
                        "meter": {"beats": 4, "unit": 4}, "function": fn}
                       for i, (n, fn) in enumerate(secs)],
          "lines": [{"text": "", "bar": 1 + b, "beat": 1, "duration": 4,
                     "section": secs[b // 4][0]} for b in range(16)]}
    # Four drawn lines, set down four times (drawn since 2026-12-11; they
    # were typed): the locks are read off the declared grid, so no check
    # here reads their words.
    lines = [_bare(l) for l in CL.lines(4, "revise/stanza-lock",
                                         where=_FILLER)] * 4
    SHAPE = {"METER_LOCKED", "SECTION_LENGTH_LOCKED", "QUATRAIN_LOCK",
             "DOWNBEAT_LOCKED", "UNIFORM_ANACRUSIS", "PHRASE_LENGTH_LOCKED"}

    res = R.inspect(lines, "ABCDABCDABCDABCD", blueprint=bp)
    got = {f.code for f in res["whole"]} & SHAPE
    check("the shape findings reach `inspect()`'s whole-draft set at all",
          len(got) == 5, sorted(got))
    check("QUATRAIN_LOCK is among them — the check whose whole subject is "
          "'every section carries exactly four lines' can now be seen by the "
          "thing that grades a draft",
          "QUATRAIN_LOCK" in got)
    check("UNIFORM_ANACRUSIS is correctly SILENT, not missing: it is the "
          "`elif` of DOWNBEAT_LOCKED, which fired — two shapes of one defect, "
          "and doctrine 24 says the rule relabels rather than deletes",
          "UNIFORM_ANACRUSIS" not in got and "DOWNBEAT_LOCKED" in got)

    shape = [f for f in res["whole"] if f.code in SHAPE]
    check("every one is a NOTE — a convention at an uncalibrated 0.90 "
          "threshold may not be the thing that fails verify() (doctrine 96/16)",
          all(f.severity == "note" for f in shape),
          sorted((f.code, f.severity) for f in shape))
    check("each says in its own evidence that it is read off the DECLARED "
          "grid, so a reader is not left to infer that revising the words "
          "cannot move it",
          all("[SHAPE:" in f.evidence for f in shape))

    # PROVENANCE, not correlation: stub the call out and the five vanish.
    real = GR.stanza_lock
    try:
        GR.stanza_lock = lambda song, threshold=0.90: []
        rev = Reviser().inspect(lines, "ABCDABCDABCDABCD", blueprint=bp)
    finally:
        GR.stanza_lock = real
    was = {f.code for f in rev["whole"]} & SHAPE
    check("REVERTED, the same draft reports NONE of them — so they come from "
          "this call and from nothing else already in the finding set",
          not was, f"reverted {sorted(was)}, at head {sorted(got)}")
    check("and the whole-draft FLAG count is IDENTICAL either side, which is "
          "the invariant that matters: wiring this in cannot change what "
          "`verify()` is entitled to reject on",
          (sum(1 for f in rev["whole"] if f.severity == "flag")
           == sum(1 for f in res["whole"] if f.severity == "flag")))

    # WHY THE GAP SURVIVED, MEASURED RATHER THAN ASSUMED -- and the first
    # answer written here was wrong. The obvious claim is the one `test 35`
    # gets to make about OVERLAPPING_SPANS: no shipped fixture trips it, so
    # nothing could see the layer was unwired. That is FALSE here, and the
    # truth is worse. Three of the four shipped blueprints trip
    # DOWNBEAT_LOCKED right now (`song` 16 lines, `mandate_song` 41,
    # `moonlight_fixture` 20, which also trips PHRASE_LENGTH_LOCKED;
    # `function_fixture` has no lines at all). So the layer was not merely
    # untested -- it was firing on the repo's own fixtures and reporting to
    # nobody, because `stanza_lock` was reachable from the `grid` verb and
    # from no path that grades a draft.
    # The locks are read off the grid alone, so the three fixtures that hold
    # lines are read as the drawn songs that keep their places and draw their
    # words (`DB.song`, `drawn_mandate`, `DB.moonlight`); `function_fixture`
    # holds no lines and is read as it ships.
    drawn = {"song": DB.song(), "mandate_song": drawn_mandate()[1],
             "moonlight_fixture": DB.moonlight()}
    ship = {}
    for name in ("song", "mandate_song", "moonlight_fixture",
                 "function_fixture"):
        s, _h = GR.song_from_blueprint(drawn.get(name) or os.path.join(
            HERE, "fixtures", name + ".blueprint.json"))
        ship[name] = {f.code for f in GR.stanza_lock(s)}
    tripped = set().union(*ship.values())
    # ~~{DOWNBEAT_LOCKED, PHRASE_LENGTH_LOCKED}~~ and ~~FOUR of the six~~ —
    # REPOINTED 2026-08-23 (`MISSING.md` M-75), and the movement makes this
    # section's own claim STRONGER rather than weaker. Every lock was a
    # fraction of SECTIONS, so appending one short section moved the
    # denominator and silenced it; weighting each statistic by the MASS its
    # sections carry brings two more codes out of exactly that hiding place,
    # on these same fixtures, with no threshold touched:
    #   `function_fixture` — eight 2-bar sections and a ONE-BAR outro.
    #       `equal_section_length` read 8/9 = 0.889 and missed by a
    #       hundredth; by bars it is 16/17 = 0.941.
    #   `mandate_song`      — 24/8/24/8 bars of 4/4 and a ONE-BAR outro.
    #       `bars_multiple_of_four` read 4/5 = 0.800, so ONE BAR IN
    #       SIXTY-FIVE was worth a fifth of the statistic; by bars it is
    #       64/65 = 0.985.
    # So "firing on the repo's own fixtures and reporting to nobody" was true
    # of FOUR codes, not two, and the two extra were hidden by the duck this
    # very section is about.
    check("the fixtures' places were ALREADY tripping this layer and "
          "reporting it nowhere — not an untested check, a silent one",
          tripped == {"DOWNBEAT_LOCKED", "PHRASE_LENGTH_LOCKED",
                      "SECTION_LENGTH_LOCKED", "METER_LOCKED"},
          "; ".join(f"{k}: {sorted(v) or '(none)'}" for k, v in ship.items()))
    check("and TWO of the six are tripped by no fixture's places at all, "
          "which is why this test had to construct the cliché rather than "
          "reach for one — it was four before the weighting, and the two that "
          "moved were being silenced by a single one-bar tag",
          sorted(SHAPE - tripped) == ["QUATRAIN_LOCK", "UNIFORM_ANACRUSIS"],
          sorted(SHAPE - tripped))

    # DOCTRINE 17, FOUND ON THE WAY IN AND DELIBERATELY NOT "FIXED".
    # `uniformity`'s own docstring says this repo's 41-line song "cleared the
    # check by giving every second line a pickup of 1.5 pulses" and that
    # "downbeat_locked fell to 51%". It reads 1.00 today and all 41 lines
    # declare `beat: 1` -- the pickups are gone and the recorded figure no
    # longer reproduces. Restoring them is exactly the cheat that docstring
    # exists to condemn, so this pins the CURRENT reading instead and leaves
    # the fixture alone.
    _m, _h = GR.song_from_blueprint(drawn["mandate_song"])
    check("the 41-line fixture reads downbeat_locked 1.00, not the 0.51 "
          "`uniformity`'s docstring records — pinned, not repaired",
          GR.uniformity(_m)["downbeat_locked"] == 1.0,
          "restoring a constant pickup would re-commit the cheat that "
          "UNIFORM_ANACRUSIS was written to name (doctrine 24)")


#: A 4-line draft and a blueprint declaring a hook that IS NOT IN IT, plus
#: the mandate that makes both CLI verbs run rather than refuse. Small on
#: purpose: test 37 runs the CLI as a SUBPROCESS twice, and the 16-line
#: `fixtures/song.txt` costs ~16s a run against this one's ~5s.
#: DRAWN since 2026-12-11 (`gap_draft`); until then ~~`GAP_LINES`,
#: `ABSENT_HOOK` and the title~~ were typed.
GAP_SCHEME = "ABAB"
#: How many drawn drafts `_gap_draft` tries before it fails by name.
GAP_TRIES = 12


@functools.lru_cache(maxsize=1)
def _gap_draft():
    """-> (lines, hook, blueprint as JSON, moved): four drawn lines rhyming
    ABAB, a drawn hook that stands in none of them, the blueprint declaring
    it, and a drawn line on L3's end word that is not L3 (§56 moves the
    hook line onto it).

    The lines are two drawn rhyme pairs (`CL.draw_pairs`) of lines of eight
    syllables the meter reader reads one way (`_metered`), so `song`
    certifies its meter and answers rather than refusing. A draft is passed
    over, and printed, when two of its lines are one line, when it carries
    a flag under ABAB with no blueprint (`_flags`: the CONTROL that the one
    flag the blueprint adds is HOOK_ABSENT), or when no other drawn line
    ends on L3's end word. The hook is a drawn line whose words stand in no
    line of the draft (`_holds`); the title is two drawn end words the hook
    does not hold."""
    metered = _metered(8)
    pairs = CL.draw_pairs(2 * GAP_TRIES, "revise/gap/lines", "rhyme",
                          metered)
    for at in range(GAP_TRIES):
        (l1, l3), (l2, l4) = pairs[2 * at], pairs[2 * at + 1]
        lines = [_bare(l) for l in (l1, l2, l3, l4)]
        why = None
        if len(set(lines)) < 4:
            why = "two of its lines are one line"
        elif _flags(R.inspect(lines, GAP_SCHEME)):
            why = f"it carries {_flags(R.inspect(lines, GAP_SCHEME))}"
        moved = None
        if why is None:
            end = CL.words_of(lines[2])[-1]
            try:
                moved = _bare(CL.lines(
                    1, f"revise/gap/moved/{at}", min_files=1,
                    where=lambda l, end=end: _FILLER(l)
                    and CL.words_of(l)[-1] == end
                    and _bare(l) not in lines)[0])
            except CL.PoolTooSmall:
                why = f"no other drawn line ends on {end!r}"
        if why:
            print(f"  gap draft {at + 1} passed over: {why}")
            continue
        hook = _bare(CL.lines(1, f"revise/gap/hook/{at}", where=lambda l: (
            _FILLER(l) and not any(_holds(x, CL.words_of(l))
                                   for x in lines + [moved])))[0])
        need = CL.words_of(hook)
        title = " ".join(w["word"] for w in CL.draw_words(
            2, f"revise/gap/title/{at}", where=lambda w: w not in need))
        blueprint = {
            "_note": "Drawn (doctrine 94) for test 37: a blueprint whose "
                     "declared hook is absent from the draft, so HOOK_ABSENT "
                     "— the song-function layer's ONLY flag — is whole-draft "
                     "and a FLAG.",
            "title": title,
            "hooks": [hook],
            "sections": [
                {"name": "verse", "bars": 2, "start_bar": 1,
                 "function": "verse",
                 "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}},
                {"name": "chorus", "bars": 2, "start_bar": 3,
                 "function": "chorus",
                 "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
            "lines": [{"text": t, "bar": i + 1, "beat": 1, "duration": 4,
                       "section": "verse" if i < 2 else "chorus"}
                      for i, t in enumerate(lines)]}
        return tuple(lines), hook, json.dumps(blueprint), moved
    raise AssertionError(f"PREMISE: gap draft: none of {GAP_TRIES} drawn "
                         f"drafts meets its premises "
                         f"(LYRIC_DRAW_SEED={CL.seed()})")


def gap_draft():
    """-> (lines, hook, blueprint, moved): `_gap_draft` with a list and a
    blueprint each caller owns."""
    lines, hook, blueprint, moved = _gap_draft()
    return list(lines), hook, json.loads(blueprint), moved


def test_the_whole_draft_half_reaches_the_report():
    print("\n37. the WHOLE-DRAFT half of the finding set reaches the REPORT "
          "— `brief()` is per_line-only by construction and the CLI printed "
          "nothing else, so five findings including a FLAG were computed and "
          "discarded on every `brief` and `song` run")

    GAP_LINES, ABSENT_HOOK, GAP_BLUEPRINT, _moved = gap_draft()
    print(f"    drawn: {GAP_LINES}; hook {ABSENT_HOOK!r}")
    found = R.inspect(GAP_LINES, GAP_SCHEME, blueprint=GAP_BLUEPRINT)

    # 1. THE MECHANISM, stated as an assertion rather than as prose.
    #    `_function_findings` builds its findings with `locations=[]`;
    #    `inspect`'s router (`quality/revise.py`, the `if f.locations: ...
    #    else: whole.append(f)` arm) puts anything with no locations into
    #    `whole`; `brief()` iterates `found["per_line"]` and nothing else.
    hook = [f for f in found["whole"] if f.code == "HOOK_ABSENT"]
    check("HOOK_ABSENT is in `inspect()`'s WHOLE bucket, as a FLAG",
          len(hook) == 1 and hook[0].severity == "flag",
          sorted(f.code for f in found["whole"]))
    check("it names NO line — which is why no `Brief` can carry it: a Brief "
          "is `line_no` + `candidates` + `must_answer`, and a finding with "
          "no line has no place to sit inside one",
          hook and not hook[0].locations)
    per_codes = {f.code for fs in found["per_line"].values() for f in fs}
    check("and it is in no per-line list either, so this is a REACHABILITY "
          "gap and not a duplicate",
          "HOOK_ABSENT" not in per_codes, sorted(per_codes))
    briefs = R.brief(GAP_LINES, GAP_SCHEME, blueprint=GAP_BLUEPRINT)
    check("`brief()` returns not one Brief carrying it — UNCHANGED by this "
          "fix, and deliberately so: fabricating a line number to smuggle a "
          "whole-draft finding into a per-line record is the move "
          "`quality/loop.py` declined to make when its stop conditions hit "
          "this same wall (`LoopResult.whole_flags` instead)",
          not any(f.code == "HOOK_ABSENT"
                  for b in briefs for f in b.findings))

    # 2. THE REPORT PATH, run as a user runs it. A subprocess and not an
    #    import for the reason `quality/test_verbs.py`'s own runner gives:
    #    what is under test is REACHABILITY FROM THE COMMAND LINE, and the
    #    library layer was never the thing that was broken here.
    tmp = tempfile.mkdtemp(prefix="lh_whole_")
    try:
        bp_path = os.path.join(tmp, "gap.blueprint.json")
        lyric = os.path.join(tmp, "gap.txt")
        with open(bp_path, "w", encoding="utf-8") as fh:
            json.dump(GAP_BLUEPRINT, fh)
        with open(lyric, "w", encoding="utf-8") as fh:
            fh.write("[verse]\n" + "\n".join(GAP_LINES[:2])
                     + "\n\n[chorus]\n" + "\n".join(GAP_LINES[2:]) + "\n")
        root = os.path.join(HERE, "..")

        def cli(*args):
            p = subprocess.run([sys.executable, "lyric_harness.py", *args],
                               cwd=root, capture_output=True, text=True,
                               timeout=900)
            return p.returncode, p.stdout

        # The fixture file carries `[verse]`/`[chorus]` section marks, which
        # is SOURCE apparatus: since report A-3 (7d1ded93) a draft is read
        # LITERALLY unless `--input-format=source` declares otherwise, so
        # without the declaration the two marks are two more lyric lines and
        # the 4-letter scheme is refused against a 6-line draft before any
        # finding is computed. The declaration is the file's own truth.
        rc_b, out_b = cli("brief", lyric, GAP_SCHEME, "--blueprint=" + bp_path,
                          "--input-format=source")
        rc_s, out_s = cli("song", bp_path, lyric, GAP_SCHEME,
                          "--input-format=source")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # THE EXIT CODE IS PER-VERB SINCE `song` GAINED A THIRD ONE (2026-08-14,
    # `quality/test_verbs.py` §16): 0 answered clean, 2 REFUSED, 3 answered
    # with a FLAG standing. This draft carries TWO — a per-line
    # SCHEME_VIOLATION on L3 and the whole-draft HOOK_ABSENT this section is
    # about — so `song` is 3 here on the per-line rule alone. `rc == 0` was
    # written before that code existed and was standing in for "the verb ran
    # and produced a report"; the two `check`s below are this section's
    # actual subject and both still hold.
    #
    # SPLIT RATHER THAN WIDENED FOR BOTH, which makes it a STRONGER
    # assertion than the one it replaces: `brief` is pinned at exactly 0,
    # which is the scoping decision (the gate is on the whole-song verb, not
    # on the interactive one) and would now FAIL if `song`'s exit code ever
    # leaked into `brief`.
    # REPINNED 2026-10-04, THE ANY-READING RULE reaches the meter (HANDBOOK.md
    # standing rule 5): nothing is left unjudged and `song` answers with its
    # standing whole-draft flags. ~~(2,)~~ and ~~"EXIT 2 — required checks
    # remain unjudged"~~, which named meter:COUNT_IS_A_LOWER_BOUND:L1 and :L3.
    # RESTATED 2026-12-11 with the drawn draft: the typed draft's banner
    # (one per-line flag on L4, two whole-draft flags, MODAL_RHYME) was a
    # property of its typed words. What `song` owes any draft whose hook is
    # absent is exit 3 -- answered, a flag standing -- and the code of the
    # flag that stands, HOOK_ABSENT, in its whole-draft count.
    # The code is read from the program: the whole-draft finding `inspect()`
    # filed on this draft above.
    hook_code = hook[0].code if hook else None
    for verb, rc, out in (("brief", rc_b, out_b), ("song", rc_s, out_s)):
        answered = (0,) if verb == "brief" else (3,)
        check(f"`{verb}` keeps its exit contract on this incompletely specified draft (exit {' or '.join(map(str, answered))})",
              rc in answered and (verb != "song" or
                                  "WHOLE-DRAFT FLAG(S)" in out
                                  and hook_code is not None
                                  and f"[FLAG] {hook_code}" in out),
              f"rc {rc}, code {hook_code}")
        check(f"`{verb}` PRINTS HOOK_ABSENT — the whole point: this verb's "
              f"own banner says song-function joins the finding set, and "
              f"until this fix that was true of the SET and false of the "
              f"report",
              "HOOK_ABSENT" in out,
              "banner said it, report did not" if "HOOK_ABSENT" not in out
              else "")
        check(f"`{verb}` marks it a FLAG rather than folding it in "
              f"unlabelled — a whole-draft NOTE and a whole-draft FLAG are "
              f"not the same news (doctrine 79)",
              "[FLAG] HOOK_ABSENT" in out)
        check(f"`{verb}` says in the report itself that a whole-draft "
              f"finding names no line and cannot be briefed, so a reader is "
              f"not left to wonder which line to revise",
              "WHOLE DRAFT" in out and "name no single line" in out)
        check(f"`{verb}` does NOT print the unqualified all-clear over a "
              f"draft carrying a whole-draft flag",
              "nothing flagged" not in out)

    # 3. THE ASYMMETRY IS UNDISTURBED, and it is the reason the fix went in
    #    the report rather than in the stop condition. `verify()`'s diff
    #    covers `whole` as well as `per_line`, so a whole-draft flag can
    #    REJECT a revision and can never ASK for one — `quality/loop.py`'s
    #    docstring argues the case and `LoopResult.disclosure()` prints it.
    #    Printing the bucket does not widen what may reject.
    with_hook = list(GAP_LINES)
    with_hook[3] = ABSENT_HOOK
    fixed = {f.code for f in
             R.inspect(with_hook, GAP_SCHEME,
                       blueprint=GAP_BLUEPRINT)["whole"]}
    check("putting the hook INTO the draft clears HOOK_ABSENT, so the "
          "finding tracks the draft and not the blueprint's stored text",
          "HOOK_ABSENT" not in fixed, sorted(fixed))
    res = R.verify(with_hook, GAP_LINES, GAP_SCHEME, targeted={4},
                   blueprint=GAP_BLUEPRINT)
    check("verify() still REJECTS a revision that erases the hook, keyed on "
          "`(0, 'HOOK_ABSENT')` — the whole bucket's own key shape, "
          "untouched by this fix",
          not res["accepted"] and (0, "HOOK_ABSENT") in res["new"],
          res["reasons"])
    check("and it reaches the ACCEPTANCE GATE, not just the disclosure: the "
          "whole-draft flag is the ONLY member of `new_flags`, so the "
          "rejection rests on the half of the finding set the report was "
          "throwing away",
          res["new_flags"] == [(0, "HOOK_ABSENT")],
          f"new_flags={res['new_flags']}, new_notes={res['new_notes']}")
    check("and it is still true that no Brief asks for the hook back: the "
          "loop can reject on it and can never brief it, which is DISCLOSED "
          "now instead of silent",
          not any(f.code == "HOOK_ABSENT" for b in
                  R.brief(GAP_LINES, GAP_SCHEME, blueprint=GAP_BLUEPRINT)
                  for f in b.findings))


#: THE BLANK-LINE DRAFTS, DRAWN (2026-12-07). Until this date
#: `BLANK_DRAFT` and `LEADING_BLANK` were typed; `_blank_draft()` and
#: `_leading_blank()` draw their real lines, and the blank lines are their
#: own.


@functools.lru_cache(maxsize=1)
def _blank_draft():
    """-> a 5-line draft with a BLANK at L2, read under the mandate a writer
    would declare over it: L1 with L3, L4 with L5. The blank is the whole
    fixture: every real line is ordinary, and the two halves of `inspect()`
    still disagree about which line is which.

    L1, L4 and L5 are three drawn lines that end on one word, the first
    drawn among the lines whose end word ends at least three; L3 is a drawn
    line whose end word has another rhyme key (`CL.end_key`). Every line
    passes `_judged_end`. §38 states the premise as its CONTROL."""
    judged = _judged_lines()
    end = lambda line: CL.words_of(line)[-1]  # noqa: E731
    key = lambda line: CL.end_key(line, "rhyme")  # noqa: E731
    repeats = collections.Counter(end(line) for line in judged)
    first = CL.lines(1, "revise/blank/repeat", where=lambda line: (
        line in judged and repeats[end(line)] >= 3))[0]
    same = [first]
    for k in (1, 2):
        same += CL.lines(1, f"revise/blank/repeat/{k}", min_files=1,
                         where=lambda line: (line in judged
                                             and end(line) == end(first)
                                             and line not in same))
    other = CL.lines(1, "revise/blank/other", where=lambda line: (
        line in judged and key(line) != key(first)))[0]
    return (same[0], "", other, same[1], same[2])


@functools.lru_cache(maxsize=1)
def _leading_blank():
    """-> a 5-line draft with a LEADING blank, for the `locations` half:
    four drawn lines that open on one word and end in four different rhyme
    keys (`CL.end_key`), the first drawn among the lines whose first word
    opens lines in at least four keys. Every line passes `_judged_end`.

    REPINNED 2026-11-22: every real line opening on one word made
    `ANAPHORA_OVERLOAD` name all four of them; that check is removed
    (owner's ruling), so no floor finding names a line here now, and
    `_blank_cliche()` below carries the seam alone. §38 states the premise
    as its CONTROL."""
    judged = _judged_lines()
    head = lambda line: CL.words_of(line)[0]  # noqa: E731
    key = lambda line: CL.end_key(line, "rhyme")  # noqa: E731
    keys_of_head = collections.defaultdict(set)
    for line in judged:
        keys_of_head[head(line)].add(key(line))
    got = CL.lines(1, "revise/blank/leading", where=lambda line: (
        line in judged and len(keys_of_head[head(line)]) >= 4))
    for k in (1, 2, 3):
        keys = {key(line) for line in got}
        got += CL.lines(1, f"revise/blank/leading/{k}", min_files=1,
                        where=lambda line: (line in judged
                                            and head(line) == head(got[0])
                                            and key(line) not in keys))
    return ("", *got)


def _blank_cliche():
    """-> the cliché draft (`_cliche`) behind a leading blank, mandated
    1,3;2,4 — chosen so the skew puts a FLAG on the blank line rather than
    merely off by one. With the guard disarmed, `revise_loop` on the typed
    draft this replaces stopped at NO_PROGRESS with `line 1 tier 1
    accepted=False, "no candidates offered"`: it was trying to swap the end
    word of ''."""
    return [""] + list(_cliche()[0])


def _floor_as_inspect_would(lines, spec, rev=None):
    """What `inspect()` hands the floor, reconstructed AROUND the refusal.

    `SC.mandate(spec, n_lines=len(lines))` is `Reviser.mandate` minus the
    blank-line check and `_floor_for`/`SlopFloor.check` are the shipped ones,
    so this is not a model of the defect — it is the defect, one call from
    where a caller used to reach it. Keeping the measurement in the suite is
    the point: a refusal with no record of what it refuses is a rule nobody
    can re-derive. `rev` is the reviser whose floor is asked, R by default.
    """
    m = SC.mandate(spec, n_lines=len(lines))
    fl, pseudo = (rev or R)._floor_for(m)
    return m, fl.check(lines, pseudo)


def _refuses(fn):
    try:
        fn()
        return False
    except NoMandate:
        return True


def test_a_blank_line_is_refused_not_renumbered():
    print("\n38. one draft, TWO line-numberings, and neither half said so")
    blank = list(_blank_draft())
    blank_clean = [l for l in blank if l.strip()]
    lead = list(_leading_blank())
    end = lambda line: CL.words_of(line)[-1]  # noqa: E731
    head = lambda line: CL.words_of(line)[0]  # noqa: E731
    key = lambda line: CL.end_key(line, "rhyme")  # noqa: E731
    check("CONTROL: the blank draft is blank at L2 alone; its L1, L4 and L5 "
          "end on one word, and its L3 on a word of another rhyme",
          [i for i, l in enumerate(blank, 1) if not l.strip()] == [2]
          and end(blank[0]) == end(blank[3]) == end(blank[4])
          and key(blank[2]) != key(blank[0]))
    real = lead[1:]
    check("CONTROL: the leading-blank draft is blank at L1 alone; its four "
          "real lines open on one word and end in four different rhymes",
          not lead[0].strip() and all(l.strip() for l in real)
          and len({head(l) for l in real}) == 1
          and len({key(l) for l in real}) == 4)

    # -- the seam ---------------------------------------------------------
    m, blank_found = _floor_as_inspect_would(blank, "AXABB")
    kept = [l for l in blank if l.strip()]
    check("the mandate is 0-based against the RAW list",
          m.n_lines == 5 and m.pairs0() == [(0, 2), (3, 4)],
          f"groups {m.groups} -> pairs0 {m.pairs0()}; the declared pair "
          f"L4/L5 is (3, 4)")
    check("the floor re-indexes underneath it — 5 lines handed in, 4 graded",
          len(kept) == 4,
          "`SlopFloor.check` opens `[l for l in lines if l.strip()]` and "
          "`QualityFeatures.extract` repeats it. BOTH ARE RIGHT for a direct "
          "floor caller — `test_floor.py` test 2 pins it, 'a stanza break "
          "must not become a datapoint' — and this fix does not touch them")
    check("so the mandated pair L4/L5 falls off the end and is DROPPED",
          m.pairs0()[1][1] >= len(kept),
          "`if i >= len(lines) or j >= len(lines): continue` in "
          "`_relation_findings` — no finding, no count, no refusal")
    check("and the pair that IS graded is one the mandate never declared",
          (kept[0], kept[2]) == (blank[0], blank[3])
          and (1, 4) not in [(i, j) for i, j, _ in m.pairs()],
          "pairs0's (0, 2) lands on stripped[0]/stripped[2] = raw L1/L4")

    # -- the counterfactual: what the drop costs --------------------------
    rep = [f for f in blank_found if f.code == "REPEAT_IN_VERSE"]
    _mc, clean_found = _floor_as_inspect_would(blank_clean, "AABB")
    rep_clean = [f for f in clean_found if f.code == "REPEAT_IN_VERSE"]
    # REPINNED 2026-11-20 (owner's ruling: a word may rhyme with itself):
    # ~~the DECLARED pair earns a FLAG~~ -- a self-rhyme is a note at every
    # length now. What the blank costs is unchanged: the finding moves off
    # the declared pair and onto one the mandate never declared.
    check("COUNTERFACTUAL — blank-free, the DECLARED pair carries the "
          "self-rhyme finding",
          len(rep_clean) == 1 and rep_clean[0].severity == "note"
          and rep_clean[0].locations == [3],
          f"{[(f.severity, f.locations) for f in rep_clean]} — L3/L4 of the "
          f"clean draft are L4/L5 of the raw one, and they close on the same "
          f"word")
    check("with the blank, that finding LEAVES the declared pair and a note "
          "about an UNDECLARED pair stands in its place",
          len(rep) == 1 and rep[0].severity == "note"
          and rep[0].locations == [1],
          f"{[(f.severity, f.locations) for f in rep]} — 'only one rhyme "
          f"pair here' is true of the pair set the floor was left holding, "
          f"and that pair set is not the mandate. Two errors, one cause, and "
          f"the writer is told about neither")

    # -- the same seam, seen in `locations` -------------------------------
    _ml, lead_found = _floor_as_inspect_would(lead, [[2, 4], [3, 5]])
    ana = [f for f in lead_found if f.code == "ANAPHORA_OVERLOAD"]
    truth = [i for i, l in enumerate(lead, 1)
             if l.strip() and head(l) == head(real[0])]
    # REPINNED 2026-11-22: ~~ANAPHORA_OVERLOAD comes back at [1, 2, 3, 4]
    # against true raw lines [2, 3, 4, 5]~~ — the check is removed (owner's
    # ruling), so this draft has no floor finding that names a line, and the
    # CLICHE_PAIR check just below is the seam's witness in `locations`.
    check("the removed same-first-word check names no line here, and no "
          "other floor finding does either",
          not ana and not any(f.locations for f in lead_found)
          and truth == [2, 3, 4, 5],
          f"{[(f.code, f.locations) for f in lead_found]}; true raw lines "
          f"{truth}")

    blank_lines = _blank_cliche()
    _mb, blank_cliche = _floor_as_inspect_would(
        blank_lines, [[1, 3], [2, 4]], _cliche()[1])
    cli = [f for f in blank_cliche if f.code == "CLICHE_PAIR"]
    check("and the skew is not always off-by-one into another real line: "
          "here a FLAG is filed on the BLANK itself",
          len(cli) == 1 and cli[0].severity == "flag"
          and 1 in cli[0].locations and not blank_lines[0].strip(),
          f"CLICHE_PAIR at {cli[0].locations if cli else None}; the pairs it "
          f"measured are raw L2/L4 and L3/L5. With this guard disarmed, "
          f"`revise_loop` on the typed draft returned stop_reason=no_progress "
          f"and "
          f"its first attempt is `line 1 tier 1 accepted=False, 'no "
          f"candidates offered'` — the loop asking for a better end word "
          f"for ''")

    # -- the refusal ------------------------------------------------------
    for fn, args in (("mandate", (blank, "AXABB")),
                     ("grade", (blank, "AXABB")),
                     ("group_merges", (blank, "AXABB")),
                     ("inspect", (blank, "AXABB")),
                     ("brief", (blank, "AXABB")),
                     ("mandate_from_graph", (blank,)),
                     ("verify", (blank, list(blank), "AXABB"))):
        check(f"{fn}() refuses a draft with a blank line",
              _refuses(lambda f=fn, a=args: getattr(R, f)(*a)),
              "NoMandate — the same instrument `SC.mandate` uses for the "
              "sibling defect one coordinate over (a length mismatch), and "
              "every CLI verb already renders it `REFUSED …`, exit 2")
    try:
        R.mandate(blank, "AXABB")
        msg = ""
    except NoMandate as e:
        msg = str(e)
    check("the refusal NAMES THE LINE and names the seam",
          "L2" in msg and "SlopFloor.check" in msg and "RENUMBER" in msg,
          "doctrine 20: locate the defect, name the layer, hand it back. A "
          "refusal a caller cannot act on is a traceback with manners")

    # verify()'s own length gate CANNOT see this one — both drafts are five
    # lines and the blank sits at the same index in each — so the check has
    # to live at the mandate or nowhere.
    same = list(blank)
    same[4] = blank[2]
    check("a blank at the SAME index in before AND after passes verify's "
          "length gate, so the mandate is where it has to be caught",
          len(blank) == len(same)
          and _refuses(lambda: R.verify(blank, same, "AXABB",
                                        targeted={5})),
          "len(before) == len(after) == 5, and `targeted={5}` is the "
          "CALLER's numbering into the raw list — the second coordinate a "
          "strip-then-mandate fix would have silently moved")
    check("a Mandate built over the RAW draft is the third: it carries "
          "n_lines=5, so stripping first would make this method refuse it "
          "for a length mismatch it does not have",
          SC.mandate("AXABB").n_lines == 5
          and _refuses(lambda: R.inspect(blank, SC.mandate("AXABB"))),
          "`schemes.mandate` refuses a Mandate whose n_lines disagrees with "
          "the draft; a strip would manufacture that disagreement")

    # -- the invariant the refusal buys -----------------------------------
    # The cliché draft is read by its own reviser, whose declared pair files
    # the findings and opens the brief these checks read.
    cliche_lines, rc = _cliche()
    for name, lines, spec, rev in (
            ("the clean 4-line draft", blank_clean, "AABB", R),
            ("the cliche fixture", cliche_lines, "ABAB", rc),
            ("the leading-blank draft, blanks removed",
             [l for l in lead if l.strip()], [[1, 3], [2, 4]], R)):
        res = rev.inspect(lines, spec)
        locs = sorted({x for f in res["whole"] for x in f.locations}
                      | {x for fs in res["per_line"].values() for f in fs
                         for x in f.locations}
                      | set(res["per_line"]))
        check(f"every finding location is a real 1-based line of {name}",
              bool(locs) and all(1 <= x <= len(lines) for x in locs),
              f"{locs} over {len(lines)} lines — the invariant `inspect()` "
              f"always assumed and never held")
        check(f"and no brief on {name} is handed an empty line",
              all(b.text.strip() for b in rev.brief(lines, spec)),
              "the loop's only move is a word swap on a named line, and "
              "there is no word to swap in ''")


#: The gap-2 blueprint. A section whose declared lines leave bars 5-8 with no
#: line on them at all, plus a LINELESS section — the archetypal instrumental,
#: and the case only the `sections` argument can reach. Constructed (doctrine
#: 94) because every blueprint shipped in `quality/fixtures/` covers every bar
#: it declares, which is exactly why nothing could see this gap.
def _uncovered_blueprint():
    web = DB.mandate_web()
    lines = [web[n] for n in (1, 2, 3, 4)]
    return {
        "bpm": 120, "meter": "4/4",
        "sections": [{"name": "verse1", "bars": 12, "start_bar": 1,
                      "function": "verse",
                      "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}},
                     {"name": "solo", "bars": 4, "start_bar": 13,
                      "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
        "lines": [{"text": line, "bar": bar, "beat": 1, "duration": 8,
                   "section": "verse1"} for line, bar in zip(lines, (1, 3, 9, 11))]}


def test_substituted_end_word_reaches_the_loop():
    print("\n36. `readability.substitution_report` REACHES `inspect()` — the "
          "sharper half of known gap 8, which the gap-8 wiring did not take")
    m12 = SC.mandate([[1, 2]], n_lines=4)
    # DISCRIMINATING: L4 is a drawn line with a drawn nonword after its last
    # word (`_substituted_draft`), so the last word that READS is a
    # plausible English word -- the trap the function's own docstring
    # names: nothing about the substituted output looks wrong. L4 is FREE
    # under `m12`. The typed draft this replaced (until 2026-12-07) chose
    # its substitute to rhyme with L2's end word; no check read that rhyme,
    # since L4 answers no group here.
    draft, readable, nonword, substitute = _substituted_draft()
    held = R.grade(draft, m12)
    check("CONTROL: the grade names a violation on the mandated L1/L2, the "
          "one thing the repair round below acts on",
          any(tuple(v["lines"]) == (1, 2) for v in held["violations"]),
          f"{held['pairs_judged']} judged, {len(held['violations'])} "
          f"violated")
    res = R.inspect(draft, m12)
    stray = _stray_flags(res, R.inspect(readable, m12))
    check("CONTROL: no flag stands but L1/L2's — none whole-draft, which "
          "would stop the loop below before any round, and, with the drawn "
          "line readable as L4, none on L3 or L4, which would start a round "
          "of its own",
          not stray, str(stray))
    got = _find(res, "SUBSTITUTED_END_WORD")
    check("the loop is told WHICH WORD would have been substituted — before "
          "the wiring `substitution_report`'s only callers were "
          "`readability.main()`, which prints a COUNT and never a word, and "
          "one test",
          len(got) == 1 and got[0].locations == [4]
          and f"{nonword!r}->{substitute!r}" in got[0].message.lower(),
          got[0].message if got else "not emitted")
    check("...and it is filed on the LINE it is about, so a writer reading "
          "L4's brief sees it",
          4 in res["per_line"]
          and any(f.code == "SUBSTITUTED_END_WORD" for f in res["per_line"][4]))
    check("it is a NOTE, and NOT a downgrade: `readability.report` already "
          "says note, so `inspect` re-decides nothing here",
          bool(got) and got[0].severity == "note"
          and RD.report(R.lex, draft)["findings"][-1].severity == "note",
          f"severity {got[0].severity!r}" if got else "")
    check("it is not a SECOND CHARGE, and it says so: this line is already "
          "flagged by UNREADABLE_END_WORD and what the note adds is the word",
          bool(_find(res, "UNREADABLE_END_WORD"))
          and "NOT A SECOND CHARGE" in got[0].evidence)

    # HOW MUCH THIS ACTUALLY BUYS, AND IT IS NARROWER THAN A NEW CODE LOOKS.
    # 8,840 of 8,842 English-corpus substitution lines are ALREADY
    # UNREADABLE_END_WORD, so on nearly all of them the LINE was never silent
    # and only the WORD was. The residue is 2: lines whose final token READS
    # with no vowel at all and syllabifies to nothing, so `line_anchors`
    # returns an anchor built on the PREVIOUS word, `final_unreadable` is
    # False, and every other code in either module stays silent. Doctrine 79
    # in the other direction: do not let one code take credit for a
    # population another code already covers. The line is BUILT, not cited
    # (the owner's ruling of 7 Dec 2026): a drawn line, then, in turn, each
    # word of consonant letters alone that the dictionary reads as ONE
    # consonant (three words when this was written). Every such word is
    # read, so none is chosen. The two lines before it are the drawn head
    # of test 34's drafts.
    vowelless = sorted(
        w for w, ph in CL.cmudict().items()
        if re.fullmatch(r"[bcdfghjklmnpqrstvwxz]{2,}", w) and len(ph) == 1
        and not ph[0][-1].isdigit())
    tail = CL.lines(1, "test_revise/vowelless-line", where=lambda l: (
        bool(re.fullmatch(r"[A-Za-z][A-Za-z ,;:']*", l)) and CL.readable(l)
        and 4 <= len(CL.words_of(l)) <= 10))[0]
    print(f"          every word read as one consonant: {vowelless}")
    codes_of = {}
    for token in vowelless:
        draft3 = _readability_drafts()["head"][:2] + [
            tail.rstrip(".,;:!?' ") + " " + token]
        solo = R.inspect(draft3, SC.mandate([[1, 2]], n_lines=3))
        codes_of[token] = sorted({f.code for f in solo["per_line"].get(3, [])})
    # RESTATED 2026-08-18, when the calibrated bands joined `inspect()`:
    # the final token yields no syllable, which makes this line's count a
    # LOWER BOUND — and the band layer then SAID so with a `BAND_UNJUDGED`
    # note (its own doctrine-79 disclosure, from `_band_findings`). The
    # claim this check makes is unchanged: SUBSTITUTED_END_WORD is still
    # the only READABILITY finding here; BAND_UNJUDGED was a different
    # layer speaking about the same token for its own reason, and pinning
    # the set is what keeps a THIRD arrival on this line from passing
    # silently.
    # 2026-10-01: the prominence band is DELETED (owner ruling, CLAUDE.md
    # standing rule 5), so its BAND_UNJUDGED note no longer arrives here.
    # superseded: codes == {SUBSTITUTED_END_WORD, BAND_UNJUDGED,
    # UNREADABLE_END_WORD}.
    check("the literal unreadable endpoint is disclosed alongside the "
          "substituted anchor, and no band speaks about the token",
          bool(codes_of) and all(
              codes == ["SUBSTITUTED_END_WORD", "UNREADABLE_END_WORD"]
              for codes in codes_of.values()),
          str(codes_of))

    from quality.loop import revise_loop
    # On `m12` the draft holds no text-dependent unknown: L4, the only
    # unreadable line, is FREE, so nothing the mandate asks is unanswered.
    # The one thing to act on is the violation the first CONTROL names, so
    # the oracle proposer repairs L1/L2 in one round and the run certifies:
    # success, 1 round, 1 mandated = 1 judged + 0 refused. MEASURED on the
    # drawn drafts: where the grade HOLDS L1/L2 instead (a pair can hold as
    # consonance through other words of its lines, MISSING.md M-317) the
    # run is success in 0 rounds, which is why the pair is chosen by that
    # CONTROL and not by the round count. History: 2026-10-01 (standing
    # rule 5) the run stopped success in 0 rounds; 2026-10-02 (M-317) its
    # typed pair became a violation and it took 1; superseded before that:
    # no_progress after 1 round with L1/L2/L3 unjudged.
    lr = revise_loop(R, draft, m12, propose=_oracle_propose(R))
    check("on the free-L4 mandate nothing the mandate asks is unknown any "
          "more, so the run stops SUCCESS and certifies",
          lr.stop_reason == "success" and len(lr.rounds) == 1
          and lr.unresolved == [] and lr.coverage["certified"] is True
          and (lr.coverage["pairs_mandated"], lr.coverage["pairs_judged"],
               lr.coverage["pairs_refused"]) == (1, 1, 0),
          f"{lr.stop_reason}, {len(lr.rounds)} round(s)")
    # The subject, rebuilt so it still has a genuine unknown to act on: L3
    # and L4 mandated together, so L4's nonword -- a word no dictionary
    # reads, still a refusal under rule 5 -- holds the pair unjudged.
    # MEASURED: no_progress after 2 rounds (the L1/L2 repair above, then
    # L4's), L4 unresolved and unjudged with notes only, rhyme:3:4 refused,
    # coverage uncertified. superseded (before M-317): 1 round.
    m34 = SC.mandate([[1, 2], [3, 4]], n_lines=4)
    lr34 = revise_loop(R, draft, m34, propose=_oracle_propose(R))
    check("text-dependent unknowns receive a repair pass without turning "
          "notes into violations or certifying incomplete coverage",
          lr34.stop_reason == "no_progress" and len(lr34.rounds) == 2
          and lr34.unresolved == lr34.unresolved_unjudged
          and [b.line_no for b in lr34.unresolved] == [4]
          and not any(f.severity == 'flag' for b in lr34.unresolved
                      for f in b.findings)
          and lr34.coverage["certified"] is False,
          f"{lr34.stop_reason}, {len(lr34.rounds)} round(s), unresolved "
          f"{[b.line_no for b in lr34.unresolved]}")

    # -- NON-DISCRIMINATING, and it is the input a reader reaches for first -
    rd = _readability_drafts()
    check("NON-DISCRIMINATING: a fully readable draft emits nothing, so the "
          "code cannot pass for the wrong reason",
          not _find(R.inspect(rd["good"], m12), "SUBSTITUTED_END_WORD"))
    check("NON-DISCRIMINATING, second cause: the PIECE half of the same "
          "defect is NOT a substitution — a compound whose last piece is "
          "unread keeps its own token in the syllable map, so 174 of the "
          "9,252 unreadable-final lines are correctly silent here",
          not _find(R.inspect(rd["piece"], m12), "SUBSTITUTED_END_WORD")
          and bool(_find(R.inspect(rd["piece"], m12),
                         "UNREADABLE_END_WORD_PIECE")))


def test_uncovered_bars_reaches_the_loop_not_only_fit():
    print("\n37. `UNCOVERED_BARS` reaches `Reviser._meter_findings` — a "
          "SECTION-level relation, taken off the flat list the same way "
          "`overlap_findings` was")
    sub = FT.Subdivision(slots_per_pulse=2, source="test 37")
    m = SC.mandate("ABAB", n_lines=4)

    blueprint = _uncovered_blueprint()
    lines = [row["text"] for row in blueprint["lines"]]
    song = FT.fit_song(blueprint, subdivision=sub)
    rows = {r["section"]: r["uncovered_bars"] for r in song.table()}
    check("the `fit` verb has always had this: its table prints 4 empty bars "
          "in `verse1` and a wholly empty `solo`",
          rows == {"verse1": (5, 6, 7, 8), "solo": (13, 14, 15, 16)},
          f"{rows}")

    res = R.inspect(lines, m, blueprint=blueprint, subdivision=sub)
    ub = _find(res, "UNCOVERED_BARS")
    check("the revision loop now reports what the `fit` verb reports — "
          "before the wiring `inspect()` returned eleven distinct codes on a "
          "blueprint like this and NOT ONE was about a bar nobody sings",
          len(ub) == 2
          and sorted(f.message.split("section ")[1].split("'")[1]
                     for f in ub) == ["solo", "verse1"],
          f"{[f.message for f in ub]}")
    check("the LINELESS section is among them, and only the declared section "
          "list can reach it — `solo` contributes no LineFit at all",
          any("'solo'" in f.message for f in ub),
          "an instrumental break declared as bars and never written to is "
          "the archetypal case for a check named `uncovered_bars`")

    # THE SAME ARITHMETIC, NOT A SECOND COPY -- the invariant test 35 pins
    # for `overlap_findings`, applied to this one.
    check("the message and evidence are byte-identical to the `fit` "
          "surface's — one function, two callers",
          sorted((f.message, f.evidence) for f in song.section_findings)
          == sorted((f.message, f.evidence) for f in ub))

    # -- THE CHARGE, WHICH IS THE DECISION THIS WIRING MAKES ---------------
    check("WHOLE-DRAFT, and it names NO LINE: bar/beat/duration are exactly "
          "what the writer declared on every one of these lines, and no "
          "rewrite of any line's WORDS moves the answer",
          all(f.locations == [] for f in ub)
          and not any(f.code == "UNCOVERED_BARS"
                      for fs in res["per_line"].values() for f in fs),
          f"locations {[f.locations for f in ub]}")
    check("it is a NOTE, and `revise.py` forms no second opinion: `fit.py` "
          "marks it satisfiable and this method's `satisfiable`->severity "
          "rule is the one the per-line loop above it already uses",
          all(f.severity == "note" for f in ub)
          and all(f.satisfiable for f in song.section_findings),
          "an empty bar is a rest, an instrumental, or a melisma this layer "
          "declares itself unable to see (doctrine 96)")

    # THE COUNTERFACTUAL, MEASURED RATHER THAN ARGUED, and it is the reason
    # the two decisions above are not interchangeable. `revise.py`'s own
    # readability block records the price of a flag the loop has no move for:
    # "it returns NO_PROGRESS after 1 round with L4 permanently unresolved
    # ... the cost is a destroyed SUCCESS". Charged PER LINE as a flag, this
    # finding is exactly that shape -- the loop's only move is a word swap on
    # a named line, and no word swap covers a bar.
    from quality.loop import revise_loop
    shipped = revise_loop(R, lines, m, blueprint=blueprint,
                          subdivision=sub)
    # 2026-10-01, CLAUDE.md standing rule 5: the text-dependent unknowns
    # this draft held were L3/L4's BAND_UNJUDGED notes, and the prominence
    # band is deleted, so no line stays open. What the draft cannot give is
    # still whole-draft -- meter counts on L3/L4 that are lower bounds -- so
    # the loop finishes every line and stops UNCERTIFIED rather than
    # SUCCESS. MEASURED: uncertified after 1 round, unresolved [], refused
    # obligations meter:COUNT_IS_A_LOWER_BOUND:L3/L4. superseded:
    # no_progress after 2 rounds with L3/L4 unresolved and unjudged.
    # REPINNED 2026-10-04, THE ANY-READING RULE reaches the meter: those two
    # lower bounds were `every` (L3) and `toward` (L4), words whose
    # dictionary readings disagree on the count, now judged on one whole
    # reading. Nothing is left the draft cannot give, so the loop stops
    # SUCCESS and certifies with the uncovered bars standing as notes.
    # ~~stop_reason "uncertified", certified False~~. The genuine-unknown
    # half is the `qzzxv` draft below, unchanged.
    check("uncovered bars remain whole-draft notes and hold no line open; "
          "a draft whose every line is judged certifies with them standing",
          shipped.stop_reason == "success"
          and shipped.unresolved == []
          and shipped.coverage.get("certified") is True
          and any(f.code == "UNCOVERED_BARS" for f in shipped.whole)
          and not any(f.severity == "flag" for f in shipped.whole
                      if f.code == "UNCOVERED_BARS"),
          f"{shipped.stop_reason}, {len(shipped.rounds)} round(s), "
          f"whole={[f.code for f in shipped.whole]}")
    # The subject's other half, rebuilt so it still has a genuine unknown:
    # the same blueprint with L4 ending on a word no dictionary reads, so
    # the ABAB pair L2/L4 is refused (rule 5 never guesses an unreadable
    # word). MEASURED: no_progress after 2 rounds, L4 unresolved and
    # unjudged with notes only, UNCOVERED_BARS still whole-draft notes.
    import copy
    _ub_q = copy.deepcopy(blueprint)
    _ub_q["lines"][3]["text"] = " ".join(CL.words_of(lines[3])[:-1] + [CL.nonword("uncovered/end")])
    unread = revise_loop(R, [l["text"] for l in _ub_q["lines"]], m,
                         blueprint=_ub_q, subdivision=sub)
    check("uncovered bars remain whole-draft notes; text-dependent unknowns "
          "are retained and the unfilled setting still prevents certification",
          unread.stop_reason == "no_progress"
          and unread.unresolved == unread.unresolved_unjudged
          and [b.line_no for b in unread.unresolved] == [4]
          and not any(f.severity == 'flag' for b in unread.unresolved
                      for f in b.findings)
          and unread.coverage.get("certified") is False
          and any(f.code == "UNCOVERED_BARS" for f in unread.whole),
          f"{unread.stop_reason}, {len(unread.rounds)} round(s), "
          f"unresolved {[b.line_no for b in unread.unresolved]}, "
          f"whole={[f.code for f in unread.whole]}")

    _orig = RV.Reviser._meter_findings

    def _as_per_line_flag(self, lines, blueprint, subdivision, assume=None):
        per, whole = _orig(self, lines, blueprint, subdivision, assume=assume)
        keep = []
        for f in whole:
            if f.code != "UNCOVERED_BARS":
                keep.append(f)
                continue
            sec = f.message.split("section ")[1].split("'")[1]
            _s, places = FT.from_blueprint(blueprint)
            for i, p in enumerate(places):
                if p.section == sec:
                    per.setdefault(i + 1, []).append(RV.Finding(
                        f.code, "flag", f.message, f.evidence, [i + 1]))
        return per, keep

    try:
        RV.Reviser._meter_findings = _as_per_line_flag
        counter = revise_loop(R, lines, m, blueprint=blueprint,
                              subdivision=sub)
        briefs = R.brief(lines, m, blueprint=blueprint,
                         subdivision=sub)
    finally:
        RV.Reviser._meter_findings = _orig
    check("COUNTERFACTUAL (per-line flag): the identical draft returns "
          "NO_PROGRESS with EVERY line permanently unresolved — SUCCESS "
          "destroyed, which is the measured price `inspect()`'s own comment "
          "records for a flag the loop has no move for",
          counter.stop_reason == "no_progress"
          and sorted(b.line_no for b in counter.unresolved) == [1, 2, 3, 4],
          f"{counter.stop_reason}, {len(counter.rounds)} round(s), "
          f"unresolved {sorted(b.line_no for b in counter.unresolved)} "
          f"— against SUCCESS in 0 rounds at head")
    # Was "3 of the 4": one line earned a rhyme field. No line does since
    # 2026-10-27 (D6 on #519).
    check("...and the brief it produces carries no candidates on any line: "
          "the code is in no candidate-bearing family, so each line would be "
          "briefed, attempted and never resolved",
          briefs and all(not b.candidates for b in briefs),
          f"candidate fields {[len(b.candidates) for b in briefs]}")

    # -- `verify()`, WHERE A NEW CODE BITES -------------------------------
    # Coverage is a function of the BLUEPRINT alone, so it is identical on
    # both sides of any word swap and cancels out of the multiset diff. That
    # is what makes the note safe rather than merely mild: it cannot reject,
    # and it could not reject even if it were a flag.
    broken = lines[:3] + [" ".join(CL.words_of(lines[3])[:-1] + CL.words_of(lines[0])[-1:])]
    v = R.verify(broken, lines, m, targeted=[4],
                 blueprint=blueprint, subdivision=sub)
    check("a word swap cannot move bar coverage, so UNCOVERED_BARS lands in "
          "neither `fixed` nor `new` and can never reject a revision",
          not any(c == "UNCOVERED_BARS" for _, c in v["new"])
          and not any(c == "UNCOVERED_BARS" for _, c in v["fixed"]),
          f"new {v['new']}, fixed {v['fixed']}")

    # NON-DISCRIMINATING, and it is why the gap survived: every shipped
    # blueprint covers every bar it declares.
    clean = drawn_mandate()[1]
    cres = FT.fit_song(clean, subdivision=sub)
    check("NON-DISCRIMINATING: the shipped blueprint has NO uncovered bar, "
          "so it reports zero either side of the wiring — no existing "
          "fixture could see this gap (doctrine 94, aimed at a fixture set)",
          not cres.section_findings
          and all(r["uncovered_bars"] == () for r in cres.table()))


def test_a_holding_requirement_is_not_fixed_by_breaking_it():
    """39. `verify()` paid a revision for breaking a chorus.

    `fixed` was `set(cb - ca)` over EVERY code, so a finding that named
    something RIGHT counted as repaired the moment the revision destroyed
    the thing it named. Measured before the split, on the fixture below:

        accepted : True
        fixed    : [(0, 'RETURN_LOCKED')]
        new_flags: []          new_notes: []
        reasons  : ['fixed 1, introduced 0, changed only [7]']

    THE DECLARED HALF WAS NEVER EXPOSED and this test says so in its own
    third check: a return declared with `Return(verbatim=True)` raises
    `RETURN_NOT_VERBATIM`, a FLAG, and the net-new gate rejects on it. Only
    the CONVENTION half was reachable, because `grid.py`'s only flag is
    `HOOK_ABSENT` -- so the fix DISCLOSES rather than rejects (doctrine 96),
    and the rejection comes from `fixed` being correctly empty instead.
    """
    print("\n39. a requirement that HOLDS is not repaired by ending it")
    import quality.schemes as _SC
    M = {"beats": 4, "unit": 4, "groups": [2, 2]}

    def _sec(n, fn, s):
        return {"name": n, "function": fn, "bars": 4, "start_bar": s,
                "meter": dict(M)}
    dec, drift, repair = DB.declared_return()
    (a, c), = CL.draw_pairs(1, "revise/holding-pair", where=DB._where(8),
                            unlike_spelling=True)
    CH = [dec[0], CL.lines(1, "revise/holding-repeat", DB._where(8))[0]]
    base = [a, dec[1], *CH, c, dec[3], *CH]
    bp = {"sections": [_sec("v1", "verse", 1), _sec("c1", "chorus", 5),
                       _sec("v2", "verse", 9), _sec("c2", "chorus", 13)],
          "lines": [{"text": t, "bar": b, "beat": 1, "duration": 4}
                    for t, b in zip(base, [1, 2, 5, 6, 9, 10, 13, 14])]}
    m = _SC.mandate("ABXXABXX")

    if not any(b.line_no == 2 and any(f.severity == "flag" for f in b.findings)
               for b in R.brief(base, m, blueprint=bp)):
        raise AssertionError("PREMISE: the base draft must flag L2")
    found = R.inspect(list(base), m, blueprint=bp)
    check("the two chorus instances are verbatim, so RETURN_LOCKED holds",
          any(f.code == "RETURN_LOCKED" for f in found["whole"]),
          sorted({f.code for f in found["whole"]}))

    # BREAK-ONLY: the revision's entire accomplishment is ending the return.
    only = list(base)
    only[6] = drift
    r1 = R.verify(base, only, m, targeted={7}, blueprint=bp)
    check("a revision whose ONLY effect is ending the return is REJECTED -- "
          "it was accepted before, on the strength of the record it destroyed",
          r1["accepted"] is False and r1["fixed"] == []
          and r1["broken"] == [(0, "RETURN_LOCKED")],
          f"accepted={r1['accepted']} fixed={r1['fixed']} "
          f"broken={r1['broken']}")
    check("...and the reason says which half it is, rather than 'nothing "
          "was fixed' alone",
          "regression and not a repair" in r1["reasons"][0],
          r1["reasons"][0][:120])

    # A REAL REPAIR that incidentally ends it: accepted, and DISCLOSED.
    # `flight` STOOD HERE UNTIL 2026-08-18 with the comment "offered,
    # non-modal" — true under the old cliff, false under the two-tier ban:
    # flight/night share the spelled rime 'ight', tier 1 territory, so the
    # repair itself became a rejected modal move. `ignite` is measured
    # clean against 'night' both ways ('ite' vs 'ight').
    both = list(base)
    both[1] = repair
    both[6] = drift
    r2 = R.verify(base, both, m, targeted={2, 7}, blueprint=bp)
    check("a genuine repair that incidentally ends it is ACCEPTED and says "
          "so -- doctrine 96, the return is convention-measured and a writer "
          "may depart from it",
          r2["accepted"] is True and r2["broken"] == [(0, "RETURN_LOCKED")]
          and "ENDING 1 holding requirement/licence" in r2["reasons"][0],
          f"accepted={r2['accepted']} broken={r2['broken']} :: "
          f"{r2['reasons'][0][:110]}")

    # THE DECLARED HALF, which never needed this fix and must not lose its flag.
    dm = _SC.mandate([[1, 3], [2, 4]], n_lines=4, returns=[[1, 3]])
    broke = list(dec)
    broke[0] = drift
    r3 = R.verify(dec, broke, dm, targeted={1})
    check("a DECLARED verbatim return still rejects on its own FLAG, so this "
          "split changed nothing there",
          r3["accepted"] is False
          and (3, "RETURN_NOT_VERBATIM") in r3["new_flags"],
          f"accepted={r3['accepted']} new_flags={r3['new_flags']}")

    check("MANDATE_EXCUSED_BY_OVERLAP is NOT in the set -- it records a pair "
          "that FAILED and was excused, so its removal IS a repair",
          "MANDATE_EXCUSED_BY_OVERLAP" not in SATISFACTION_FINDINGS,
          sorted(SATISFACTION_FINDINGS))


def test_the_mandate_block_is_gated_on_the_mandate():
    """The brief's MANDATE block and its CANDIDATE FIELD are two gates.

    FOUND 2026-08-16 BY WRITING A SONG THROUGH `--propose=defer:`, not by
    reading the code, and it took a WRITER to find: the stub proposer never
    reads the mandate block and never reasons about a word it was offered,
    so no run before this one could see it (`quality/
    COVERAGE_PREREGISTRATION.md`, rung 1).

    `brief()` gated BOTH on `wants and groups` -- `wants` being "this line
    carries a finding in `RHYME_FINDINGS`". So a line flagged for METER
    ALONE while sitting in a mandated group got NO `must_answer`, and
    `quality/propose.py`'s `_mandate_block`, with nothing to print, fell
    through to `(no rhyme group declared for this line)`. That sentence
    states something about the MANDATE; the condition that produced it is
    about the FINDING SET. One question, two readings, and the rendered one
    is FALSE (doctrine 1).

    THE COST IS NOT THE SENTENCE. Told no group existed, the writer fixed
    the meter by shortening the line and moved its END WORD -- and
    `verify()` accepted, correctly by its own rules, so the word the other
    half of the only mandated pair has to answer changed in silence.

    M-305 (2026-09-21): this fixture was never rhyme-satisfied. The pair
    fails, but its finding belongs to L2. L1 now receives an offer for its
    incident violation. A separate holding-pair control preserves the rule
    that genuine meter-only repair needs no rhyme menu. A line in NO group
    must still get the default sentence.
    """
    print("\n40. the MANDATE block is gated on the MANDATE, and the "
          "CANDIDATE FIELD on the finding set -- two gates, not one")
    from quality import propose as _PR
    import quality.fit as _FT
    import quality.schemes as _SC2

    # L1/L2 are group A and do not rhyme (four ~ stairs, 0.612 NO_RELATION);
    # L3 is in NO group. All three overflow their bar at subdivision 2, so
    # every line is briefed and L1/L3 carry METER findings and no rhyme one.
    web = DB.mandate_web()
    carriers = CL.lines(3, "revise/mandate-block/overfull", where=_metered(9))
    lines = [_bare(prefix) + " " + CL.words_of(web[n])[-1]
             for prefix, n in zip(carriers, (1, 2, 41))]
    call = CL.words_of(lines[1])[-1]
    bp = {"_note": "constructed inline for this regression -- deliberately "
                   "NOT a fixture file: it is three lines built to put a "
                   "meter flag on a mandated line, not a song",
          "sections": [{"name": "V1", "bars": 3, "start_bar": 1,
                        "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
          "lines": [{"text": t, "bar": i + 1, "beat": 1, "duration": 4,
                     "section": "V1"} for i, t in enumerate(lines)]}
    R = Reviser()
    m = _SC2.mandate([[1, 2]], n_lines=3, default_relation="RHYME")
    sub = _FT.Subdivision(2, source="constructed for this regression")

    found = R.inspect(lines, m, blueprint=bp, subdivision=sub)
    codes1 = {f.code for f in found["per_line"].get(1, ())}
    check("the premise: L1 carries a METER flag and NO rhyme finding, so "
          "the old `wants` gate was False on a line the mandate speaks about",
          "SLOTS_EXCEEDED" in codes1
          and not (codes1 & RV.RHYME_FINDINGS),
          f"L1 codes {sorted(codes1)}")
    check("...and the mandate DOES speak about it -- this is the fact the "
          "brief was contradicting",
          m.groups_of(1) == [0] and m.labels[0] == "A"
          and m.requirement(1, 2) is _SC2.REQUIRE_RHYME,
          f"groups_of(1)={m.groups_of(1)} requirement={m.requirement(1, 2)}")

    briefs = {b.line_no: b for b in R.brief(lines, m, blueprint=bp,
                                            subdivision=sub)}
    b1 = briefs.get(1)
    check("L1's brief NAMES its group and the word it must answer, with no "
          "rhyme finding anywhere on the line",
          b1 is not None and b1.must_answer == [("A", [1, 2], [(2,
                                                               call)])]
          and b1.must_rhyme_with == (2, call),
          f"must_answer={b1.must_answer if b1 else '?'}")
    # REPOINTED 2026-10-27 (D6): "needs the rhyme field" is now "is told
    # its group is violated"; no field is computed for any line.
    check("M-305: the incident pair really fails, so L1 is told its group "
          "is violated even though the finding belongs to L2",
          b1 is not None and b1.violated_groups == ("A",)
          and not b1.field_computed and not b1.candidates,
          f"candidates={len(b1.candidates) if b1 else '?'}")

    # Keep the original no-unneeded-offer guarantee on a genuinely holding
    # relation, not on absence of an endpoint-owned finding.
    import copy
    def closed_word(vowel):
        def eligible(w):
            rows = R.lex.entries.get(w, ())
            return (rows and tuple(rows[0]) == ("R", vowel, "D") and all(
                len(row) == 3 and row[0] == "R" and row[-1] == "D" for row in rows))
        return CL.draw_words(1, "revise/holding-consonance/" + vowel,
                             where=eligible, min_files=1)[0]["word"]

    holding = [lines[0] + " " + closed_word("EH1"),
               lines[1] + " " + closed_word("OW1"), lines[2]]
    holding_bp = copy.deepcopy(bp)
    for row, text in zip(holding_bp['lines'], holding):
        row['text'] = text
    holding_m = _SC2.mandate([[1, 2]], n_lines=3,
                             default_relation='class:CONSONANCE')
    hb = next(b for b in R.brief(holding, holding_m, blueprint=holding_bp,
                                subdivision=sub) if b.line_no == 1)
    check("CONTROL: a genuinely holding pair leaves the meter-only line "
          "without a rhyme menu or forbidden set",
          any(f.code == 'SLOTS_EXCEEDED' for f in hb.findings)
          and not hb.violated_groups and not hb.field_computed
          and not hb.candidates and not hb.forbidden_modal,
          f"violated={hb.violated_groups} field={hb.field_computed}")

    p1 = _PR.render_line(b1, lines, whole=found["whole"])
    # REPINNED 2026-09-02: the group sentence names the PLACE the group
    # binds since M-184 ("at its end word" here, "at its word 4" for a
    # `T4` member), because a line bound at two places is two words and
    # the prompt has to say which one each group is about. The claim this
    # check makes -- the group is STATED, the default sentence is gone --
    # is unchanged; only the spelling of the stated group moved.
    # REPINNED 2026-11-21 (bug hunt finding 2): ~~"this line must stand in
    # at least one relation with: L2 ('stairs')"~~. Group A declares a
    # relation (RHYME), so its row is worded by that rule and the rule is
    # printed under it; "at least one relation" is the wording of a group
    # that declares nothing, and it is weaker than what this group is
    # graded by. The claim is unchanged: the group is STATED and the
    # default sentence is gone.
    # REPINNED 2026-11-22 (the follow-up to finding 2): ~~"RULE of group A
    # (class:RHYME), where N and M are any two lines of the group"~~. The
    # row showed an internal id; a declared class is named in plain words
    # now ("rhyme") and its clauses follow (`quality.plan.class_rule`).
    check("the TIER-1 PROMPT -- the surface a writer actually reads -- no "
          "longer claims no group was declared, and states the group instead",
          "(no rhyme group declared for this line)" not in p1
          and "group A [1, 2] at its end word — this line must satisfy the "
          f"rule printed under this row with each of: L2 ('{call}')" in p1
          and "    RULE of group A (rhyme), where N and M are any two "
          "lines of the group" in p1
          and "class:RHYME" not in p1,
          [l.strip() for l in p1.splitlines()
           if "group" in l and "rhyme" in l][:2])

    b3 = briefs.get(3)
    check("CONTROL: L3 is in NO mandated group and STILL gets the default "
          "sentence -- the repair states a fact, it does not delete a line "
          "of the prompt",
          b3 is not None and not b3.must_answer
          and "(no rhyme group declared for this line)"
          in _PR.render_line(b3, lines, whole=found["whole"]),
          f"L3 must_answer={b3.must_answer if b3 else '?'}")

    b2 = briefs.get(2)
    check("CONTROL: L2 -- which carries SCHEME_VIOLATION -- names its group "
          "and, since 2026-10-27 (D6), is offered and forbidden no words",
          b2 is not None and b2.must_answer
          and not b2.candidates and not b2.forbidden_modal,
          f"candidates={len(b2.candidates) if b2 else '?'} "
          f"forbidden={len(b2.forbidden_modal) if b2 else '?'}")


def test_rule_three_asks_whether_a_word_was_taken():
    """`revise` and `verify` disagreed about the same before/after pair.

    FOUND 2026-08-16 BY RUNNING `verify` ON A DRAFT `revise` HAD JUST
    CONVERGED ON — the rung-1 re-run, `quality/COVERAGE_PREREGISTRATION.md`.
    The loop returned SUCCESS; the verb, handed the identical pair with the
    same mandate, blueprint and subdivision, returned `REJECTED — L2 took the
    modal candidate 'stairs'`. One question, two answers, from two surfaces of
    one module (doctrine 1).

    AND THE REJECTION'S OWN SENTENCE WAS FALSE. L2 did not TAKE 'stairs' — it
    already ended on 'stairs' and was revised elsewhere in the line, for its
    METER. `forbidden_modal` CARRIED two rules at once: the modal head
    (doctrine 9) and `brief()`'s incumbent clause, *"the word currently there
    is itself excluded"*. Check 1 measures that `stairs` was on the list ONLY
    by the second, so the message named the rule that did not fire.
    (The two rules are two fields as of the same day — see §42 — so check 4
    now reads the disclosure off `forbidden_incumbent`. This section is kept
    on the CONFLATED story it was written for because that is the history the
    fix is answering; §42 owns the split itself.)

    THE FIX IS THAT TAKING REQUIRES A CHANGE. Doctrine 9 is about REACHING for
    the obvious answer, and a byte-identical end word reached for nothing.
    Check 4 is the control that keeps the rule alive: a revision that really
    does land on a modal candidate is still rejected, in the same words.
    """
    print("\n41. RULE 3 asks whether a modal candidate was TAKEN, and "
          "`revise`/`verify` agree about one before/after pair")
    from quality import loop as _LP
    import quality.fit as _FT

    # THE PAIR WENT SINGULAR 2026-08-24, AND THE REASON IS A RULING, NOT A
    # REPAIR. `stairs`/`glares` share the plural `-s`, so `SHARED_SUFFIX`
    # fires on them — and that note joined `loop.MANDATORY_PURSUE` on
    # 2026-08-23 by the owner's ruling (`MISSING.md` M-85). A pursued note
    # holds the line open, this fixture's proposer has exactly two answers,
    # and the loop therefore stopped at `no_progress` with the PREMISE below
    # red. Nothing about RULE 3 — this section's actual subject — moved.
    # `stair`/`glare` carry no shared ending, so the pursue does not fire and
    # the section grades the rule it was written for.
    #
    # AND THE PURSUE WAS UNANSWERABLE ON THE OLD PAIR, RECORDED HERE BECAUSE
    # IT IS A FINDING ABOUT THE RULING AND NOT ABOUT THIS TEST: every one of
    # the 24 words `brief()` offered L1 for `stairs` ends in `-s` — 24 of 24 —
    # because that is what rhyming with a plural means, so the loop was asking
    # for a word the field cannot contain. `MISSING.md` M-90 holds that
    # measurement and the question it puts to the owner; this fixture answers
    # it in neither direction.
    # All-readings pronunciation now leaves nobody's stress unresolved.
    # Use a determinate subject so this Rule-3 positive control can still
    # prove convergence; uncertainty is covered by the dedicated regressions.
    R = Reviser()
    source, _, repair = DB._ban_lines()
    incumbent = source.split()[-1]
    from quality import frequency as FREQ
    mono = _monosyllables()
    incumbent_vowel = CL.end_key(incumbent, "assonance")
    incumbent_coda = CL.final_coda(incumbent)
    def different_family(w):
        return (w.isalpha() and w in mono
                and CL.end_key(w, "assonance") != incumbent_vowel
                and mono[w][1] != incumbent_coda
                and bool(FREQ.LAYER.conditional("eng-song", w, scoring=FREQ.UNSEEN)))
    for record in CL.draw_words(32, "revise/rule-three/calls", where=different_family):
        call = record["word"]
        _, forb_ex = R.modal_field(call, exclude=(incumbent,))
        _, forb_raw = R.modal_field(call)
        ranked = sorted(w for w in forb_ex if w in mono and w != incumbent)
        if ranked and incumbent not in forb_raw:
            break
    else:
        raise AssertionError("no independent call with a ranked monosyllabic partner")
    long_stems = [_bare(line) for line in CL.lines(2, "revise/rule-three/long",
                                                   where=_metered(9))]
    before = [long_stems[0] + " " + call, long_stems[1] + " " + incumbent]
    bp = {"_note": "constructed inline for this regression, not a fixture",
          "sections": [{"name": "V1", "bars": 2, "start_bar": 1,
                        "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
          "lines": [{"text": t, "bar": i + 1, "beat": 1, "duration": 4,
                     "section": "V1"} for i, t in enumerate(before)]}
    sub = _FT.Subdivision(2, source="constructed for this regression")
    kw = dict(blueprint=bp, subdivision=sub)

    ANSWERS = [repair, source]
    check("the incumbent lies outside both modal rankings",
          incumbent not in forb_ex and incumbent not in forb_raw,
          f"excluded={forb_ex} raw={forb_raw}")

    seq = list(ANSWERS)

    def propose(brief, lines, attempt, reasons=None, whole=()):
        return seq.pop(0) if seq else None

    # The mandate DECLARES `class:RHYME` since 2026-08-25 (M-116): under
    # the whole-vocabulary default four~stair stands in a schema, so L2
    # carried no rhyme finding, earned no candidate field, and RULE 3 —
    # this section's whole subject — had nothing to enforce against. The
    # declared relation restores the failing pair the section was written
    # on; RULE 3's mechanics are untouched.
    m_aa = SC.mandate(SC.mandate("AA", n_lines=2),
                      default_relation="class:RHYME")
    res = _LP.revise_loop(R, before, m_aa, propose=propose, **kw)
    check("PREMISE: the loop converges on this pair",
          res.stop_reason == "success" and list(res.lines) == ANSWERS,
          f"{res.stop_reason} -> {list(res.lines)}")

    v = R.verify(before, list(res.lines), m_aa, **kw)
    check("`verify` on the draft the LOOP emitted now ACCEPTS it — the two "
          "surfaces answer one question the same way",
          v["accepted"] is True,
          f"accepted={v['accepted']} reasons={v['reasons']}")
    # RULE 3 WAS REMOVED 2026-10-27 (D6 on #519): nothing below asks
    # whether a word was predictable. These two checks pinned the KEPT
    # disclosure and the 'took the modal candidate' rejection; both now pin
    # their absence, which fails on the code before that day.
    check("...and no RULE 3 disclosure remains: no `modal_endword_unchanged`, "
          "no 'KEPT its end word' reason",
          "modal_endword_unchanged" not in v
          and not any("KEPT its" in r for r in v["reasons"]),
          f"{v['reasons']}")

    took = [before[0], long_stems[1] + " " + ranked[0]]
    v2 = R.verify(before, took, m_aa, **kw)
    check("moving to a word the internal ranking calls most predictable is "
          "NOT rejected for that: no `modal_violations`, no 'took the modal "
          "candidate' reason, and the fixed/new accounting runs",
          "modal_violations" not in v2
          and not any("took the modal candidate" in r for r in v2["reasons"])
          and "new_flags" in v2 and ranked[0] in forb_ex,
          f"accepted={v2['accepted']} reasons={v2['reasons']}")


def test_the_forbidden_list_is_two_rules_in_two_fields():
    """The FORBIDDEN head and the incumbent rule are both gone (D6 on #519,
    2026-10-27). This section pinned them as two fields with two renderings;
    it now pins that neither field is filled, neither renderer prints a
    list, and `verify()` neither rejects nor discloses on either rule."""
    print("\n42. no FORBIDDEN list and no incumbent rule (D6, 2026-10-27)")
    from quality import propose as _PR
    import quality.fit as _FT

    R = Reviser()
    m_aa = SC.mandate("AA", n_lines=2, default_relation="RHYME")
    web = DB.mandate_web()
    before = [web[2], web[1]]
    b2 = [x for x in R.brief(before, m_aa) if x.line_no == 2][0]
    check("the brief fills neither field",
          not b2.forbidden_modal and not b2.forbidden_incumbent,
          f"head={b2.forbidden_modal} incumbent={b2.forbidden_incumbent!r}")

    sub = _FT.Subdivision(2, source="constructed for this regression")
    bp = {"_note": "constructed inline for this regression, not a fixture",
          "sections": [{"name": "V1", "bars": 2, "start_bar": 1,
                        "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
          "lines": [{"text": t, "bar": i + 1, "beat": 1, "duration": 4,
                     "section": "V1"} for i, t in enumerate(before)]}
    # Both lines now fit eight slots. The first moves onto a rhyme
    # with the second, whose incumbent end word survives the shortening.
    after = [" ".join(CL.words_of(web[i])[-3:]) for i in (3, 1)]
    v = R.verify(before, after, m_aa, blueprint=bp, subdivision=sub)
    check("`verify()` accepts the kept word with no incumbent disclosure",
          v["accepted"] is True and "modal_endword_unchanged" not in v
          and not any("INCUMBENT" in r for r in v["reasons"]),
          f"accepted={v['accepted']} reasons={v['reasons']}")

    p = _PR.render_line(b2, before, whole=())
    check("the tier-1 prompt has no FORBIDDEN block, no word-already-there "
          "block and no rule about moving onto a listed word",
          "FORBIDDEN" not in p and "THE WORD ALREADY THERE" not in p
          and "MOVES TO" not in p,
          [l for l in p.splitlines() if "FORBIDDEN" in l or "MOVES TO" in l])
    s = str(b2)
    check("`Brief.__str__` prints neither rule",
          "FORBIDDEN" not in s and "ALREADY THERE" not in s, s[-200:])


def test_a_return_is_not_rendered_as_a_rhyme():
    """`must_answer` carried the GROUP and dropped the REQUIREMENT KIND.

    FOUND BY RUNG 3 of the coverage experiment (see
    `quality/COVERAGE_PREREGISTRATION.md` §R3.7) — a blind writer's draft
    graded against a declaration carrying both `--groups` and `--returns`,
    where one flagged line sat in a group of each. Measured at the API level
    on that draft:

        L7~L8   REQUIRE_RHYME
        L7~L3   REQUIRE_RHYME
        L7~L19  REQUIRE_RETURN     <- and the prompt said "must rhyme with"

    `Brief.must_answer` is `(label, members, [(line, endword), ...])`. There
    is no requirement in that tuple, so BOTH renderers printed one sentence
    over all three: "this line must stand in at least one relation with: L19 ('ear')". That is not a
    lighter wording of the mandate, it is A DIFFERENT AND STRICTLY WEAKER
    REQUIREMENT — a writer who answers it with a rhyme has not returned, and
    `RETURN_NOT_VERBATIM` is a FLAG, so the loop rejects the very answer its
    own prompt asked for.

    THE HONEST CONSEQUENCE IS PART OF THE FIX. Rule 2 forbids the writer
    changing the other line, so where a return endpoint must ALSO move to
    satisfy a rhyme group, no legal answer satisfies both. Saying so is
    doctrine 20: the writer is owed the fact that the mandate, not their
    writing, is what breaks.

    ASKED OF THE MANDATE, NOT INFERRED FROM MEMBERSHIP — check 3 is the
    reason. `Return(verbatim=False)` is `LICENSE_REPEAT`, membership in
    `returns` and all, and a writer told that line "must BE" the other one
    would be told something the grader will not enforce.
    """
    print("\n43. a declared RETURN is not rendered as a rhyme")
    import dataclasses
    from quality import propose as _PR
    import quality.schemes as _SC
    from quality.schemes import Return
    from quality.loop import AnchorSlot, GroupBrief

    DEC, drift, clean = DB.declared_return()
    end = CL.words_of(DEC[0])[-1]
    partner = CL.words_of(DEC[1])[-1]
    dm = _SC.mandate([[1, 3], [2, 4]], n_lines=4, returns=[[1, 3]])
    bs = {b.line_no: b for b in R.brief(DEC, dm)}
    b3 = bs[3]
    # L4 was briefed here only for a MODAL_RHYME note on the declared pair
    # (typed until 2026-12-10, drawn since), which is no longer filed (D6 on #519, 2026-10-27). The ordinary-group
    # control is taken from the same fixture with L4's end word swapped so
    # group B fails and L4 is briefed for a flag.
    missed = []
    for row in CL.draw_words(24, "revise/ordinary-group",
                             where=lambda w: DB.different_vowel(w, partner)):
        DEC4 = DEC[:3] + [DEC[3].rsplit(" ", 1)[0] + " " + row["word"]]
        briefs = {b.line_no: b for b in R.brief(DEC4, dm)}
        if 4 in briefs and "B" in briefs[4].violated_groups:
            b4 = briefs[4]
            break
        missed.append((row["word"], sorted(briefs)))
    else:
        raise AssertionError(f"PREMISE: ordinary group B must fail on L4: {missed}")

    check("the brief for a line in a declared verbatim return CARRIES the "
          "requirement kind, which `must_answer` alone cannot say",
          b3.return_groups == ("A",),
          f"return_groups={b3.return_groups} must_answer={b3.must_answer}")
    check("CONTROL: an ordinary rhyme group is NOT marked, though its "
          "members sit in `must_answer` in exactly the same shape",
          b4.return_groups == () and b4.must_answer,
          f"return_groups={b4.return_groups} must_answer={b4.must_answer}")

    # THE MECHANISM. Same `returns` membership, same group, same lines --
    # only `verbatim` differs, and only `requirement()` can see it.
    lic = dataclasses.replace(dm, returns=(
        Return(lines=(1, 3), label="R1", verbatim=False),))
    b3l = [x for x in R.brief(DEC, lic) if x.line_no == 3][0]
    check("a LICENSED repeat is not marked a return — the field is asked of "
          "`Mandate.requirement`, not inferred from `returns` membership",
          lic.requirement(1, 3).name == "LICENSE_REPEAT"
          and b3l.return_groups == () and b3l.must_answer,
          f"requirement={lic.requirement(1, 3).name} "
          f"return_groups={b3l.return_groups}")

    # BOTH RENDERERS. `Brief.__str__` is the API-facing one; `render_line`
    # and `render_group` are the two that reach a writer, and rung 3 found
    # this in the TIER 2 prompt, so all three are pinned.
    s = str(b3)
    check("`Brief.__str__` says the line must BE the other one, word for "
          "word, and no longer states a relation obligation",
          "group A [1, 3] is a RETURN" in s and f"must BE L1 ('{end}')" in s
          and "not merely a rhyme" in s
          and "group A [1, 3] — this line must stand in at least one relation with" not in s,
          [l.strip() for l in s.splitlines() if "group A" in l])

    p1 = _PR.render_line(b3, DEC, whole=())
    check("the TIER 1 prompt says the same",
          "group A [1, 3] is a RETURN" in p1
          and "the same line word for word" in p1
          and "at least one relation with: L1" not in p1,
          [l.strip() for l in p1.splitlines() if "group A" in l])
    # The consequence is hard-wrapped across three lines, so it is asserted
    # against the whitespace-collapsed text -- pinning the sentence and not
    # the wrap column, which a later lot may move.
    flat = " ".join(p1.split())
    check("the prompt advertises the actual atomic return rewrite",
          "VERBATIM RETURN CLASS: L1, L3" in flat
          and "tool mirrors the one replacement to this exact class" in flat
          and "applies your one answer to L1, L3" in flat,
          flat[:300])

    pb = GroupBrief(pivot_line_no=3, pivot_text=DEC[2], pivot_word=end,
                    pivot_offered=[CL.words_of(clean)[-1]],
                    anchors=(AnchorSlot(line_no=1, text=DEC[0],
                                        word=end,
                                        offered=(partner,)),),
                    label="A", members=[1, 3],
                    brief=b3, lines=DEC, attempt=0)
    p2 = _PR.render_group(pb)
    check("the TIER 2 prompt says the same — this is the channel rung 3 "
          "found it on, and it renders the mandate through the SAME block",
          "group A [1, 3] is a RETURN" in p2
          and "the same line word for word" in p2
          and "at least one relation with: L1" not in p2,
          [l.strip() for l in p2.splitlines() if "group A" in l])

    # CONTROL ON THE RENDERERS -- the ordinary sentence is not gone, it is
    # merely no longer printed over a return.
    p4 = _PR.render_line(b4, DEC4, whole=())
    # REPINNED 2026-09-02 with §40's: M-184 puts the binding PLACE in the
    # group sentence, so the ordinary spelling carries "at its end word".
    check("CONTROL: an ordinary group still renders its relation "
          "obligation, and "
          "is not relabelled a return",
          "group B [2, 4] at its end word — this line must stand in at least one relation with: "
          f"L2 ('{partner}')" in p4
          and "RETURN" not in p4.split("THE RHYME MANDATE")[-1].split(
              "LINES THAT MUST NOT CHANGE")[0],
          [l.strip() for l in p4.splitlines() if "group B" in l])


#: BACKLOG 1.2's own example, rebuilt as two lines. `best_score` takes a max
#: over k span pairs; here the winner reaches back past BOTH end words
#: (`let it go` ~ `folded receipt`), so a report naming `'go' ~ 'receipt'`
#: names a pair that had nothing to do with the number.
#: L2 REPINNED 2026-08-25 (M-116): it read "she signed her name across the
#: bottom of receipt", whose pair with L1 stands in 'chain rhyme (rap)'
#: ("got the" ~ "bottom", a shared AA-AH nucleus run) under the
#: whole-vocabulary default — so no SCHEME_VIOLATION carried the evidence
#: this section reads. This spelling is MEASURED to stand in no schema
#: (relations.whole_vocabulary_pairs) while keeping the mosaic attribution
#: the section is about.
#: AND THE WINNER IS NO LONGER A MOSAIC, 2026-09-16 (`MISSING.md` E-5).
#: Withdrawing the empty/empty coda evidence changed WHICH span pair wins on
#: this fixture: ~~`let it go` ~ `folded receipt`~~, two multi-word spans, is
#: now `go` ~ `-receipt [last 1 of 2 syllables of 'receipt']`. The claim this
#: section makes is untouched -- the winner still is NOT the named pair, so
#: the report still owes the sentence, and the section's first check proves
#: that premise from the harness before the report is read. What is LOST is
#: that this fixture used to exhibit a MOSAIC reaching back past both end
#: words; it now exhibits a sub-word span. A fixture carrying a multi-word
#: mosaic under the CURRENT comparator is owed and is not supplied here,
#: because choosing new lines until a span wins is tuning the instrument.
#: DRAWN since 2026-12-11 by the integrator's ruling (Boris): "Check the
#: claim both ways over every drawn pair of lines (when the winning span pair
#: isn't the named end-word pair the report says so; when it is, it
#: doesn't); require each case at least once, printed as a count. No pair is
#: chosen by its outcome." Until then ~~`GO_RECEIPT`~~ was two typed lines.
#: How many drawn pairs of lines §44 grades, each as its own two-line draft.
RECEIPT_PAIRS = 16


def _span_is_word(prov, word):
    """The test's own reading of one side of a score, by plain spelling and
    the span's structured record (`span_provenance`), never by the
    harness's `claims`: True when the span covers exactly one word, that
    word is `word` letter for letter (lower case), and the span holds all of
    it -- from its first syllable to its last, with no piece of it unread."""
    if not prov or len(prov["runs"]) != 1:
        return False
    run = prov["runs"][0]
    return (run["word"].lower() == word.lower()
            and run["first_syllable"] == 1
            and run["syllables"] == run["word_syllables"]
            and not run["unread"])


def test_a_report_says_when_the_named_pair_is_not_the_evidence():
    """BACKLOG 1.2, the WRITER-FACING half. `check_scheme` closed it; the
    findings that reach a writer did not.

    `best_score` picks ONE span pair out of k and has carried an
    `Attribution` naming the winner since adversary 7. `lyric_harness.
    check_scheme` prints it through `spans_note`. `inspect()`'s findings —
    the ones `brief()` and `quality/propose.py` hand to whoever is rewriting
    the line — printed the two END WORDS, the number, and nothing else. Two
    words and a number on one line is an ASSERTION (doctrine 45), and it was
    being made without ever being checked.

    THE GATE IS THE DESIGN, not a detail. MEASURED on rung 3's 26-line draft:
    325 of 325 pairs carry a provenance note and 208 of them name something
    other than the two end words, so printing it always would bury the cases
    that matter under two hundred that say `scored on: humming ~ coming`.
    `Attribution.claims` is the assertion evaluated, and the note is printed
    exactly when it comes back False.

    CHECK 5 IS THE ONE THAT KEEPS THIS A REPORT CHANGE: no verdict moves.
    """
    print("\n44. a report says when the pair it NAMES is not the pair that "
          "was scored")
    import lyric_harness as _LH

    R2 = Reviser()
    # The drafts: RECEIPT_PAIRS drawn pairs of lines, each graded as its own
    # two-line draft under one mandated pair, as the written section graded
    # its one. Each line's end word is spelled in letters alone, the second
    # line's on another last stressed vowel than the first's
    # (`DB.different_vowel`), so the mandated pair is one the default rhyme
    # relation does not hold. Which span wins a pair is never asked before
    # the draw.
    drawn = [_bare(l) for l in CL.lines(
        RECEIPT_PAIRS, "revise/receipt/first",
        where=lambda l: _FILLER(l) and CL.words_of(l)[-1].isalpha())]
    drafts = [[first, _bare(CL.lines(
        1, f"revise/receipt/second/{k}", where=lambda l, first=first: (
            _FILLER(l) and CL.words_of(l)[-1].isalpha()
            and DB.different_vowel(first, l)
            and _bare(l) not in drawn))[0])]
        for k, first in enumerate(drawn)]
    mandate = SC.mandate([[1, 2]], n_lines=2, default_relation="RHYME")

    # EACH DRAWN PAIR, BOTH WAYS. The expected side -- is the winning span
    # pair the two end words, whole? -- is read off the score's structured
    # spans against the lines' last words by plain spelling
    # (`_span_is_word`); the report's side is whether its sentence is there.
    exact, differs, unviolated, wrong, gate, scored = [], [], [], [], [], []
    for k, lines in enumerate(drafts):
        _a, e, _rec, mat = R2._matrix(lines)
        s = mat[0][1]
        scored.append((lines, s))
        wi, wj = (CL.words_of(line)[-1] for line in lines)
        same = (_span_is_word(s.spans["a"], wi)
                and _span_is_word(s.spans["b"], wj))
        text = next((f.evidence for b in R2.brief(lines, mandate)
                     for f in b.findings if f.code == "SCHEME_VIOLATION"),
                    None)
        if text is None:
            unviolated.append(k)
            continue
        (exact if same else differs).append(k)
        said = "NAMED PAIR IS NOT THE EVIDENCE" in text
        won = (_LH.span_label(s.spans["a"]) in text
               and _LH.span_label(s.spans["b"]) in text)
        if same and said or not same and not (said and won):
            wrong.append((wi, wj, text[:160]))
        # THE GATE on the same pair: where the end words ARE the evidence
        # the note is EMPTY though `spans_note` is not; where they are not,
        # it is the note.
        note = R2._attribution(s, e[0], e[1])
        if (note == "") != same or _LH.spans_note(s) == "":
            gate.append((wi, wj, note[:80]))
    counts = (f"{len(drafts)} pairs drawn: {len(differs)} scored on another "
              f"span pair, {len(exact)} on the end words, {len(unviolated)} "
              f"with no SCHEME_VIOLATION to report on")
    print(f"    {counts}; first pair {drafts[0]}")
    if not exact or not differs:
        raise AssertionError(f"PREMISE: each case at least once -- {counts} "
                             f"(LYRIC_DRAW_SEED={CL.seed()})")
    check("the finding a WRITER is handed says NAMED PAIR IS NOT THE "
          "EVIDENCE, naming the scored spans, exactly where the winning span "
          "pair is not the two end words -- and is byte-free of it where it "
          "is", not wrong, wrong[:3] or counts)
    check("CONTROL: the gate is EMPTY exactly where the end words ARE the "
          "evidence, though `spans_note` itself never is", not gate,
          gate[:3])

    # THE COLLISION HALF reads the same gate off the same matrix, and a
    # near-relation collision is exactly where an interior reach is likeliest
    # to be what scored.
    import inspect as _inspect
    grade_src = _inspect.getsource(Reviser.grade)
    check("the collision record carries the same field, so the two report "
          "paths cannot drift about one question (doctrine 1)",
          '"attribution": self._attribution(' in grade_src
          and grade_src.count("self._attribution(") == 2,
          f"{grade_src.count('self._attribution(')} call site(s) in grade()")

    # NOTHING ABOUT THE VERDICT MOVED. This is a REPORT repair; a score,
    # a relation or a `why` that changed would make it something else.
    with_note = [R2.grade(lines, mandate)["verdicts"][0] for lines in drafts]
    R2._attribution = lambda *args: ""
    moved = []
    for (lines, s), v in zip(scored, with_note):
        bare = R2.grade(lines, mandate)["verdicts"][0]
        if (abs(v["score"] - s["total"]) >= 1e-12
                or not set(s["relations"]) <= set(v["relations"])
                or any(v[k] != bare[k] for k in ("score", "relations",
                                                  "why"))):
            moved.append((lines, v["score"], s["total"]))
    check("CONTROL: the verdict itself is untouched -- same score, same "
          "relation, same `why` on every drawn pair; only the report gained "
          "a sentence", not moved, moved[:3])


def test_a_refusal_speaks_for_one_group_not_the_pair():
    """§46 — `MISSING.md` M-149(b): grade()'s refused set is keyed per
    (pair, GROUP), never per pair.

    It held bare `(i, j)` keys, so a refusal minted while judging ONE
    group's reading of a pair silenced every sibling group's DIFFERENT
    reading of the same two lines. Measured on the first full plan the
    repaired schema judge ever graded: two groups on one line pair were
    never judged at all because a third group's slot refusal on the same
    pair landed first — and when the key was repaired, NINE violations
    surfaced in a banked song that had graded clean, every one of them a
    real obligation a sibling's refusal had been hiding. The counts were
    skewed the same way (M-144's shape at the sharing seam): `judged`
    subtracted refusal RECORDS while the skip consumed refusal PAIRS, so
    silently-skipped group-pairs sat in the judged column.

    THE MUTATION is restoring `(i, j)` keys at the skip; it reds the
    sibling-judged check and both count identities.
    """
    print("\n46. a refusal speaks for one group, not for the pair "
          "(M-149b)")
    R46 = Reviser()
    # Five drawn lines and two drawn nonwords (`CL.nonword`: consonants only,
    # outside the dictionary). No check here needs a rhyme: a pair is JUDGED
    # when the engine reads both of its words one way, whatever the verdict,
    # so every drawn end word is read one way (`_judged_end`).
    a, b, c, d, e = (_bare(l) for l in CL.lines(
        5, "revise/refusal/lines", where=_judged_end))
    first, end = (CL.nonword("revise/refusal/first"),
                  CL.nonword("revise/refusal/end"))
    check("CONTROL: the engine anchors neither drawn nonword, so a slot on "
          "either one has nothing to read and is refused, and it reads every "
          "drawn end word one way, so a pair of two is judged",
          not R46._word_anchors(first)[0] and not R46._word_anchors(end)[0]
          and all(_read_one_way(CL.words_of(x)[-1])
                  for x in (a, b, c, d, e)))

    # ONE pair, two questions: group A binds L1's FIRST token, a drawn
    # nonword, so the slot has no anchor and A's reading is REFUSED; group B
    # binds the same two lines at their ends, two drawn words the engine
    # reads, so B is judged. B's question must survive A's refusal.
    # 2026-10-01, CLAUDE.md standing rule 5: a small word may be sung
    # stressed, so the old typed first token (a small word) began to ANCHOR
    # and A was judged, which left no refusal for this section to be about
    # (measured: refusals [], counts (2, 2, 0)). The first token is now a
    # word the phonology cannot anchor.
    f1 = [f"{first} {a}", b]
    g1 = R46.grade(f1, SC.mandate([["1.T1", 2], [1, 2]], n_lines=2))
    check("the sibling group IS judged — B has a verdict on the pair whose "
          "other group was refused, where the pair-keyed set skipped it",
          any(v["label"] == "B" and v["lines"] == (1, 2)
              for v in g1["verdicts"]),
          [(v["label"], v["lines"]) for v in g1["verdicts"]])
    check("the refusal record names ONLY the refused group — naming B "
          "would claim a refusal nobody made",
          len(g1["refusals"]) == 1 and g1["refusals"][0]["groups"] == ["A"],
          [r["groups"] for r in g1["refusals"]])
    check("mandated = judged + refused, on the TRIPLE set (2 = 1 + 1)",
          (g1["pairs_mandated"], g1["pairs_judged"], g1["pairs_refused"])
          == (2, 1, 1),
          (g1["pairs_mandated"], g1["pairs_judged"], g1["pairs_refused"]))

    # THE SCALAR HALF: an unreadable END word speaks for every DEFAULT-slot
    # group of its pair — here both A(1,2) and B(1,2) — and for nothing
    # else: B(1,3) reads two clean end words and is judged.
    f2 = [c, " ".join(CL.words_of(d)[:-1] + [end]), e]
    g2 = R46.grade(f2, SC.mandate([[1, 2], [1, 2, 3]], n_lines=3))
    check("an unreadable end word refuses every default-slot group of its "
          "pair — (1,2) is refused for A AND B, and the record names both",
          any(sorted(r["groups"]) == ["A", "B"] and r["lines"] == (1, 2)
              for r in g2["refusals"]),
          [(r["lines"], r["groups"]) for r in g2["refusals"]])
    check("...and refuses nothing beyond it — B's (1,3) is judged, and the "
          "triple arithmetic closes: 4 mandated = 1 judged + 3 refused",
          any(v["label"] == "B" and v["lines"] == (1, 3)
              for v in g2["verdicts"])
          and (g2["pairs_mandated"], g2["pairs_judged"],
               g2["pairs_refused"]) == (4, 1, 3),
          (g2["pairs_mandated"], g2["pairs_judged"], g2["pairs_refused"]))
    check("a pair recorded once is recorded ONCE — the record list carries "
          "no duplicate for a pair two groups share",
          len([r for r in g2["refusals"] if r["lines"] == (1, 2)]) == 1,
          [r["lines"] for r in g2["refusals"]])


def test_the_field_says_which_door_it_was_read_at():
    """§45 — the candidate field is read at the GRADER'S door, which is
    every relation: an admitted coarse relation at its cut OR any registry
    schema at the two line ends (`Reviser._field_one`). A narrowed `admit`
    shuts the schema half exactly as it shuts it in `grade()`. With the
    field consulting the schemas, no renderer discloses a skipped route.
    """
    print("\n45. the candidate field is read at the grader's door -- every "
          "relation, schemas included")
    import io as _io
    import subprocess as _sp
    from quality import propose as PR
    from quality.loop import GroupBrief, AnchorSlot
    from lyric_harness import Declaration, admits_decl, best_score

    A = Reviser(floor=R.floor)
    B = Reviser(decl=Declaration(admit=frozenset({"RHYME"})))

    # -- 45a THE SCHEMA HALF IS IN THE FIELD, and only under the default.
    # DRAWN since 2026-12-11 (the call `sight` was typed): two call words
    # that end corpus lines, of one syllable and read one way
    # (`_monosyllables`). Every check runs over each; the CONTROL is that at
    # least one drawn call has a schema-only partner, so the check on them
    # judges some.
    calls = [d["word"] for d in CL.draw_words(
        2, "revise/field-door/schema-call", where=_monosyllables().__contains__)]
    print(f"    drawn calls: {calls}")
    unschema, uncoarse, counts = [], [], []
    for call in calls:
        fa = A._field_one(call)
        anc_c, lab_c = A._word_anchors(call)

        def coarse(rv, w, anc_c=anc_c, lab_c=lab_c):
            anc_w, lab_w = rv._word_anchors(w)
            return admits_decl(best_score(anc_c, anc_w, rv.decl, lab_c,
                                          lab_w), rv.decl)
        schema_only = [w for w in fa if not coarse(A, w)]
        # Every schema-only partner, not the first twenty the written check
        # read: the field already asked each of them, so this is memo reads.
        unschema += [(call, w) for w in schema_only
                     if not A._end_pair_schemas(call, w)]
        fb = B._field_one(call)
        uncoarse += [(call, w) for w in fb if not coarse(B, w)]
        counts.append(f"{call}: {len(schema_only)} of {len(fa)} schema-only "
                      f"{schema_only[:4]}, narrowed {len(fb)}")
    check("CONTROL: the default field of a drawn call offers partners that "
          "stand in no admitted coarse relation",
          any(" 0 of " not in c for c in counts), counts)
    check("the default field's schema-only partners each stand in a "
          "registry schema", not unschema, unschema[:6])
    check("a NARROWED admit shuts the schema half: every word in that field "
          "passes the narrowed coarse door", not uncoarse, uncoarse[:6])

    # -- 45b NO RENDERER DISCLOSES A SKIPPED ROUTE any more. The cliché
    # draft is read by its own reviser, whose declared pair is what opens a
    # brief with a violated group; the group brief's words are the draft's
    # own end words and the brief's own calls.
    OLD = "77-SCHEMA HALF OF THE DEFAULT"
    lines, rc = _cliche()
    ends = [CL.words_of(line)[-1] for line in lines]
    ba = next((x for x in rc.brief(lines, "ABAB") if x.violated_groups), None)
    check("CONTROL: the cliché draft opens a brief with a violated group, or "
          "the renderers below are handed none",
          ba is not None, "no brief names a violated group")
    if ba is None:
        return
    buf = _io.StringIO()
    rc.report(lines, "ABAB", stream=buf)
    gb = GroupBrief(pivot_line_no=3, pivot_text=lines[2],
                    pivot_word=ends[2], pivot_offered=[ends[0]],
                    anchors=(AnchorSlot(line_no=1, text=lines[0],
                                        word=ends[0], offered=(ends[2],),
                                        calls=tuple(dict.fromkeys(
                                            w for _, _, cl in ba.must_answer
                                            for _, w in cl if w))),),
                    label="A", members=[1, 3], brief=ba, lines=lines,
                    attempt=0)
    tmp = os.path.join(tempfile.gettempdir(), "m139_cliche.txt")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    proc = _sp.run([sys.executable,
                    os.path.join(HERE, "..", "lyric_harness.py"),
                    "brief", tmp, "ABAB"],
                   capture_output=True, text=True, timeout=900)
    sites = {
        "revise.Brief.__str__": str(ba),
        "revise.Reviser.report": buf.getvalue(),
        "propose.render_line": PR.render_line(ba, lines),
        "propose.render_group": PR.render_group(gb),
        "lyric_harness._print_brief_report": proc.stdout,
    }
    check("the CLI brief ran (a renderer that crashes discloses nothing and "
          "proves nothing)", proc.returncode in (0, 1, 3) and proc.stdout,
          proc.stderr[-300:])
    check("no renderer prints the old skipped-route disclosure",
          not any(OLD in " ".join(t.split()) for t in sites.values()),
          [k for k, t in sites.items() if OLD in " ".join(t.split())])

    # -- 45c THE FIELD AGREES WITH THE GRADE ON SCHEMA-ONLY PAIRS. Every
    # mandated pair the grade accepts ONLY through a schema whose partner is
    # in the engine's pool for the call (the bound on what the field judges)
    # is in that call's field.
    #
    # SUPPLIED, NOT HOPED FOR (drawn, 2026-12-06). This read the written
    # song, whose two mandated pairs gave none -- (1,3) refused, (2,4)
    # admitted on a coarse relation -- so the check passed at 0 of 0. The
    # draft is drawn with such a pair (`schema_only_supplied`), and a named
    # CONTROL holds that at least one pair is judged. WHAT IT CAN CATCH: the
    # field asks the same `_end_pair_schemas` the draw screens on, so a pooled
    # partner is in the field unless the field's own pool (`_field_split`)
    # leaves out a word the engine's pool holds. That is what this check
    # holds; a wrong `_end_pair_schemas` reaches both sides and is not caught
    # here.
    lines, passed = schema_only_supplied(A)
    for p in passed:
        print(f"          passed over: {p}")
    only, pooled, via_field, via_escape, mandated = [], 0, 0, 0, 0
    if lines is not None:
        rep = A.grade(lines, FIELD_DOOR_COVER)
        mandated = rep["pairs_mandated"]
        only = [v for v in rep["verdicts"]
                if v["why"] is None and not v["admitted"]
                and v.get("schemas")]
        m = A.mandate(lines, FIELD_DOOR_COVER)
        _a, endwords, _r, _mx = A._matrix(lines)
        for v in only:
            i, j = v["lines"]
            wi, wj = (A._slot_word(lines, m, v["group"], x, endwords)
                      for x in (i, j))
            pool = {c["word"] for c in A.engine.candidates(
                wi, n=len(A.engine.index) + 1)["candidates"]}
            if wj.lower() not in pool:
                continue
            pooled += 1
            # `_member` is the field's own test for one word: `_field_one`
            # is the coarse half plus each pending word `_member` admits,
            # and `_member` refuses any word outside the field's pool. So
            # this is the same answer without building the whole field.
            if A._member(wi, wj.lower()):
                via_field += 1
            elif not A._end_pair_schemas(wi, wj.lower()):
                via_escape += 1
    check("CONTROL: a drawn draft carries a mandated pair the grade accepts "
          "only through a schema, its partner in the engine's pool for the "
          "call, or the check below judges nothing",
          pooled >= 1,
          f"{pooled} pooled of {len(only)} schema-only pair(s), after "
          f"{len(passed)} trial(s) passed over")
    check("every schema-only pair inside the engine's pool is offerable "
          "(or its end words alone stand in no schema -- the line pair's "
          "schema is not an end-word relation): the field's pool holds the "
          "engine's",
          via_field + via_escape == pooled,
          f"{via_field} through the field and {via_escape} through the "
          f"no-end-word-schema escape, of {pooled} pooled; {len(only)} "
          f"schema-only pair(s) of {mandated} mandated. Both sides read "
          f"`_end_pair_schemas`, so a wrong one is not caught here")


def test_a_field_is_per_place_not_per_line():
    """`MISSING.md` M-184 — a line bound at two PLACES is two questions.

    THE DEFECT, reproduced by the 2026-09-01 audit's probe and pinned here
    on the same draft. `brief()` took every group's calls into ONE
    `joint_field`, whatever place each group bound this line at, and
    `Brief.slot` was the FIRST group's place. On L3 below — bound at its T2
    word by group A (L2 'night') and at its end by group B (L1 'door') —
    the intersection of the night family with the door family is empty, so
    the brief printed NO JOINT CANDIDATE / "the MANDATE is what needs
    revising", OFFERED was empty, `joint_conflict` sent the loop to tier 2,
    and a stub `revise` on the four-line variant rewrote L1 to 'like' so L3
    could end on 'cut' — a consonance conjunction the grader never asked to
    meet — when L3 needed one night-rhyme at its T2 word. MEASURED BEFORE
    THE FIX on this fixture: `candidates == []`, `forbidden_modal == []`,
    `joint_conflict True`, `slot` the END. After: 12 offered at T2 (spite,
    moonlight, sprite, ...), 33 forbidden (the night head), `joint_conflict`
    False, `slot` T2, and the loop fixes L3 through tier 1 in one attempt.
    """
    print("\n50. M-184 — one candidate field per binding PLACE, and the "
          "violated place is the one the brief is about")
    from quality import propose as PR
    from quality import slots as _SL
    from quality.loop import revise_loop
    # DRAWN AND SPLICED since 2026-12-11, as §52 builds its draft from
    # `DB.mandate_web`: L1 is the web's L1 and L2 its L2 (families K1 and
    # K2); L3 is the web's L3, which rhymes with L1 (family K1), with its T2
    # word replaced by the end word of the web's L5 (a lone line, in a vowel
    # group no K2 line is in, so T2 does not rhyme with L2) and its T4 word
    # by the end word of the web's L8 (family K3). L4, below, is the web's
    # L6, of family K3 on another word: it rhymes with L3's T4 word.
    web = DB.mandate_web()
    third = CL.words_of(web[3])
    if len(third) < 5:
        raise AssertionError(f"PREMISE: the web's L3 {web[3]!r} has fewer "
                             f"than five words (LYRIC_DRAW_SEED={CL.seed()})")
    third[1] = CL.words_of(web[5])[-1]
    third[3] = CL.words_of(web[8])[-1]
    draft = [_bare(web[1]), _bare(web[2]), " ".join(third)]
    print(f"    drawn: {draft} + {_bare(web[6])!r}")
    m = SC.mandate([[2, "3.T2"], [1, 3]], n_lines=3, default_relation="RHYME")
    bs = {b.line_no: b for b in R.brief(draft, m)}
    check("the probe's shape: only L3 is flagged, and its flag is group A "
          "at its T2 word (L2's end word ~ L3's T2 word)",
          [n for n, brief in bs.items()
           if any(f.severity == "flag" for f in brief.findings)] == [3]
          and any(f.code == "SCHEME_VIOLATION" and f.locations == [2, 3]
                  for f in bs[3].findings),
          {ln: [f.code for f in b.findings] for ln, b in bs.items()})
    b = bs[3]
    check("the violated group is attributed off the finding's own pair, "
          "and the holding one is named as holding",
          b.violated_groups == ("A",) and b.group_slots == {"A": "3.T2",
                                                            "B": None},
          f"violated={b.violated_groups} slots={b.group_slots}")
    check("`slot` is the VIOLATED place — T2 — not the first group's",
          b.slot is not None and not _SL.is_default(b.slot)
          and str(b.slot) == "3.T2", str(b.slot))
    # REPOINTED 2026-10-27 (D6 on #519): the per-place FIELD checks pinned
    # an offer, a FORBIDDEN head and the incumbent at T2. The brief builds
    # no field now; the place, its group and its standing are what remain.
    check("no field is built at either place, and no word is named",
          not b.fields_by_slot and not b.candidates and not b.forbidden_modal
          and not b.forbidden_incumbent,
          {k: len(v.offered) for k, v in (b.fields_by_slot or {}).items()})
    check("no joint conflict: two places are two questions, and the "
          "conjunction at T2 has one call", not b.joint_conflict
          and not b.slot_conflict)
    check("the groups a tier-2 backtrack may touch are the ones at THIS "
          "place", b.slot_groups == ("A",), b.slot_groups)
    prompt = PR.render_line(b, draft)
    check("the prompt no longer blames the mandate, names the T2 word as "
          "the word to change, and tells the writer group B holds",
          "the MANDATE, not the line" not in prompt
          and "is what needs revising" not in prompt
          and "HOLDS as written" in prompt
          and "VIOLATED, this is the word to change" in prompt
          and "binds at 2 PLACES" in prompt,
          prompt[:400])
    # AN ORDINARY END-RHYME MANDATE IS BYTE-IDENTICAL: one place, one field,
    # the same call order — pinned against the song's own L14, whose field
    # §19 measures.
    draft4 = draft + [_bare(web[6])]
    m4 = SC.mandate([[2, "3.T2"], [1, 3], [4, "3.T4"]], n_lines=4,
                    default_relation="RHYME")
    # The words come from the test's oracle since 2026-10-27 (D6): the
    # mechanical stub walked the brief's offer, which no longer exists.
    res = revise_loop(R, draft4, m4, propose=_oracle_propose(R))
    a1 = [a for r in res.rounds for a in r.attempts if a.line_no == 3]
    check("a proposer answering at L3's T2 word fixes it through TIER 1 in "
          "round 1 — L1 and L4 are never touched",
          a1 and a1[0].tier == 1 and a1[0].accepted
          and res.lines[0] == draft4[0] and res.lines[3] == draft4[3]
          and res.lines[2] != draft4[2],
          [(a.tier, a.accepted, a.reason[:60]) for a in a1])


def test_the_findings_own_direction_is_pinned():
    """M-184, the OTHER direction (added 2026-09-02 by the tier-A
    verification). §50's fixture has the FIRST group violated, so its
    slot-attribution checks — `slot` is the violated place, the incumbent is
    the word AT that place — survive a revert by an accident of ordering:
    the first group's place IS the violated one there. The audit's finding
    ran the other way: group A at T2 HOLDS (kite ~ night) and group B at the
    END is violated (lamp ~ door), and a brief that took the first group's
    place would name `kite` as the word to change and search the night
    family for a door rhyme. Pinned on that draft.
    """
    print("\n52. M-184 — the first group HOLDS and the second is violated: "
          "the brief is about the violated place, not the first")
    from quality import propose as PR
    web = DB.mandate_web()
    third = CL.words_of(web[6])
    third[1] = CL.words_of(web[4])[-1]
    draft = [web[1], web[2], " ".join(third)]
    m = SC.mandate([[2, "3.T2"], [1, 3]], n_lines=3,
                   default_relation="RHYME")
    bs = {b.line_no: b for b in R.brief(draft, m)}
    check("only L3 is flagged, and its flag is group B at the END; group A at T2 holds",
          [n for n, brief in bs.items()
           if any(f.severity == "flag" for f in brief.findings)] == [3]
          and any(f.code == "SCHEME_VIOLATION" and f.locations == [1, 3]
                  for f in bs[3].findings)
          and not any(f.locations == [2, 3] for f in bs[3].findings),
          {ln: [(f.code, f.locations) for f in b.findings]
           for ln, b in bs.items()})
    b = bs[3]
    check("the violated group is B alone, and the brief's place is the END "
          "(the default slot, spelled as the bare line number) — not the "
          "first group's T2",
          tuple(getattr(b, "violated_groups", ())) == ("B",)
          and str(b.slot) == "3",
          (getattr(b, "violated_groups", None), str(b.slot)))
    # REPOINTED 2026-10-27 (D6): the incumbent and the field at the END are
    # no longer computed; the place and the violated group above are what
    # the direction pins.
    check("no incumbent, no field and no joint conflict are carried",
          not b.forbidden_incumbent and not b.candidates
          and not b.forbidden_modal and not b.joint_conflict,
          (b.forbidden_incumbent, b.candidates[:6], b.forbidden_modal[:4]))
    p = PR.render_line(b, draft, whole=())
    check("the prompt names the end word as the word to change and never "
          "blames the mandate",
          "is what needs revising" not in p and "VIOLATED" in p
          and "HOLDS as written" in p,
          [l.strip() for l in p.splitlines() if "group" in l][:3])


def test_the_offer_is_screened_from_the_offered_words_own_side():
    """`MISSING.md` M-185 — the menu cannot re-open the line.

    THE DEFECT. `grade()`'s MODAL_RHYME note is SYMMETRIC (`wj in head(wi)
    OR wi in head(wj)`), the loop PURSUES it (`MANDATORY_PURSUE`), and the
    offer was screened in ONE direction — the head of the calls' field.
    MEASURED on the 2026-09-01 audit's probe: the first six words offered
    for `door` (lenore, bore, gore, yore, implore, wore) each carry `door`
    in their OWN head, so taking any of them filed the note and parked the
    line at exit 3 — while `joint_field`'s comment said the menu and the
    verdict could not disagree.

    WHAT THIS PINS. (1) `modal_head` — the grader's new accessor — is the
    same head `modal_field` returned, unchanged; (2) the screen drops
    rhyme-typed words and COUNTS them; (3) EXACTLY: no offered word has
    the call in its exact head (`modal_head` of each, a lexicon pass apiece
    — the expensive form the screen approximates conservatively), and
    ~~the first six dropped words DO~~ (RESTATED 2026-12-11 by the
    reviewer's ruling: the screen is conservative, so a dropped word is not
    proven inside the head) every dropped word has a nonzero count beside
    the call in its own song table, with how many really carry the call
    printed, not asserted; (4) ~~the brief carries the count and the prompt
    says why the menu is short~~ (removed with D6).
    """
    print("\n51. M-185 — offered words are screened from THEIR side, so "
          "taking one cannot re-open the line")
    # DRAWN since 2026-12-11 (the audit's call `door` was typed): two call
    # words that end corpus lines, of one syllable, read one way
    # (`_monosyllables`), each with at least six other such words on its
    # vowel and final consonant by the dictionary -- a common call, chosen on
    # the dictionary and never on what the screen does with it. Two, because
    # each offered word's exact head is a lexicon pass (25 to 50 s a call).
    words = _monosyllables()
    rime_of = collections.Counter(words.values())
    calls = [d["word"] for d in CL.draw_words(
        2, "revise/screened/call",
        where=lambda w: w in words and rime_of[words[w]] >= 7)]
    print(f"    drawn calls: {calls}")
    same, disjoint, reopen_kept, uncounted, dropping = [], [], [], [], 0
    carried, dropped_all = 0, 0
    for call in calls:
        head = R.modal_head(call)
        _off_old_shape, forb = R.modal_field(call)
        if head != forb:
            same.append((call, head[:6], forb[:6]))
        offered, forbidden, dropped = R.joint_field_screened([call])
        dropping += bool(dropped)
        if set(dropped) & set(offered) or set(dropped) & set(forbidden):
            disjoint.append(call)
        reopen_kept += [(call, w) for w in offered
                        if call in R.modal_head(w)]
        # The dropped side, as the screen is entitled to answer it (ruling
        # of 2026-12-11 on this section's finding: the screen is
        # CONSERVATIVE, `_offer_reopens`). A word is dropped only where the
        # call has a nonzero count beside it in the word's own song table,
        # read as the program reads it (`FREQ.LAYER.conditional`, scoring
        # UNSEEN, the call folded by `_end_key`); a zero count is outside
        # the word's head by construction and may never drop it.
        key = RV._end_key(call)
        uncounted += [(call, w) for w in dropped
                      if FREQ.LAYER.conditional(
                          "eng-song", w.lower(),
                          scoring=FREQ.UNSEEN).get(key, 0) <= 0]
        exact = [w for w in dropped if call in R.modal_head(w)]
        carried += len(exact)
        dropped_all += len(dropped)
        print(f"    {call}: head {len(head)}, {len(offered)} offered, "
              f"{len(forbidden)} forbidden, {len(dropped)} dropped, "
              f"{len(exact)} of them carrying the call in their exact head")
    print(f"    dropped words that really carry the call (exact "
          f"`modal_head`): {carried} of {dropped_all}")
    check("`modal_head` is the head `modal_field` returns, unchanged, for "
          "every drawn call", not same, same)
    check("CONTROL: the screen drops a rhyme-typed word for at least one "
          "drawn call, so the checks below judge a screen that acted",
          dropping >= 1, f"{dropping} of {len(calls)} calls dropped a word")
    check("the screen counts the dropped words apart from the offer and the "
          "head (doctrine 79)", not disjoint, disjoint)
    check("EXACT: no offered word carries the call in its own head — the "
          "conservative screen kept nothing it should have dropped",
          not reopen_kept, reopen_kept)
    check("every dropped word has a nonzero count beside the call in its own "
          "song table — the screen drops only where the head could hold "
          "the call", not uncounted, uncounted[:6])
    # REMOVED 2026-12-11: the audit's six dropped words; the dropped side is the count check above (ruling of 2026-12-11: the screen may drop a word it cannot prove outside).
    # REMOVED 2026-12-11: screened_out check could not fail (never set, revise.py:683); covered by §53's and §69's no-menu prompt checks.


def test_the_ban_is_the_same_field_as_the_offer():
    """`MISSING.md` M-209 — M-204 screened the OFFER and left the BAN.

    THE DEFECT, found by writing seed 5007's song. The forbidden list comes
    off the raw pool; M-204's `schema_screen` touched `_off` alone. So the
    ban held words the group's own relation REFUSES, and three readers of
    that list were wrong at once — the renderer's stated cause for an empty
    field, `verify()` RULE 3's outright rejection, and `joint_conflict`,
    which is gated on `not forbidden` and so could not dispatch tier 2 on a
    place whose field was genuinely empty.
    """
    print("\n55. M-209 — the ban and the offer are ONE field, and an "
          "unscreened ban held the trapdoor shut")
    # `family rhyme` is asked of drawn words (`_family_split`): it accepts
    # the call word's two perfect rhymes and refuses the two words on its
    # vowel whose final consonant has another manner — asked of the judge,
    # not asserted.
    R = RV.Reviser()
    fam = "schema:family rhyme"
    call, kept_words, refused_words = _family_split("revise/family")
    kept, refused = R.schema_screen(kept_words + refused_words, [call], fam)
    check("the premise: this relation splits the raw pool — it accepts the "
          "call word's two perfect rhymes and refuses the two words on its "
          "vowel whose final consonant has another manner",
          sorted(kept) == sorted(kept_words)
          and sorted(refused) == sorted(refused_words), (kept, refused))
    # Three drawn lines of three words or more. The call word is spliced in
    # at L1's word 2 and the two refused words at L2's word 3 and L3's word
    # 2, the places the group binds: L2's place holds a word the premise
    # above refuses against L1's, so the pair is a violation filed on L2.
    base = [CL.words_of(l) for l in CL.lines(
        3, "revise/family/lines",
        where=lambda l: _FILLER(l) and len(CL.words_of(l)) >= 3)]
    for i, k, w in ((0, 1, call), (1, 2, refused_words[0]),
                    (2, 1, refused_words[1])):
        base[i][k] = w
    lines = [" ".join(ws) for ws in base]
    m = SC.mandate([["1.T2", "2.T3", "3.T2"]], n_lines=3,
                   relations={"A": fam})
    b = [x for x in R.brief(lines, m) if x.line_no == 2]
    check("CONTROL: L2 is briefed, so the check below reads a brief",
          bool(b), "L2 carries no finding")
    # REPOINTED 2026-10-27 (D6 on #519): the brief builds no field, so there
    # is no ban or offer left to keep in step; `schema_screen` above is the
    # judge they shared and still stands.
    check("L2's brief builds no field at its place: no offer, no ban",
          bool(b) and not b[0].fields_by_slot and not b[0].candidates
          and not b[0].forbidden_modal,
          b[0].fields_by_slot if b else "not briefed")


def test_a_differ_coda_relation_is_offered_from_the_vowel_band():
    """M-257 correction: a two-token approximation is not the whole figure.

    Production audit REL03 established that analysed rhyme requires its full
    member graph. The previous regression treated the two-word vowel/coda
    edge as that entire figure. A refused coordinate cannot furnish a
    verified word menu, even when the words pass that incomplete edge test.
    """
    print("\n56. an unsupported pair-only figure is refused, not offered as verified")
    R = RV.Reviser()
    relation = "schema:analysed rhyme"
    # The four words on the drawn call word's vowel (`_family_split`): the
    # refusal is structural, so any words would do; these keep the vowel
    # band the section is named for.
    call, kept_words, refused_words = _family_split("revise/family")
    words = kept_words + refused_words
    kept, refused = R.schema_screen(words, [call], relation)
    check("the incomplete two-token screen certifies none of the words",
          kept == [] and set(refused) == set(words), (kept, refused))
    # Two drawn lines whose words the dictionary reads, and whose slotted
    # words (L1's word 6, L2's word 2) the engine reads one way, so the
    # grade refuses the pair for the figure and not for a reading.
    lines = [_bare(l) for l in CL.lines(
        1, "revise/differ-coda/first",
        where=lambda l: _FILLER(l) and len(CL.words_of(l)) >= 6
        and _read_one_way(CL.words_of(l)[5]))]
    lines += [_bare(l) for l in CL.lines(
        1, "revise/differ-coda/second",
        where=lambda l: _FILLER(l) and len(CL.words_of(l)) >= 2
        and _read_one_way(CL.words_of(l)[1]) and _bare(l) != lines[0])]
    bp = {"sections": [{"name": "verse1", "bars": 2, "start_bar": 1,
                         "function": "verse",
                         "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
          "lines": [{"text": t, "bar": i + 1, "beat": 1, "duration": 4,
                     "section": "verse1"} for i, t in enumerate(lines)]}
    m = SC.mandate([["1.T6", "2.T2"]], n_lines=2, relations={"A": relation})
    found = R.inspect(lines, m, blueprint=bp)
    check("the full grader reports why these declared tokens are insufficient",
          found["grade"]["pairs_refused"] == 1 and
          any("full member graph" in row["reason"] for row in found["grade"]["refusals"]),
          found["grade"]["refusals"])
    check("that unresolved requirement blocks certification",
          found["coverage"]["certified"] is False)
    briefs = R.brief(lines, m, blueprint=bp)
    check("the refused figure is never presented as a verified replacement menu",
          all(not brief.candidates for brief in briefs))
    kept, refused = R.schema_screen([kept_words[0], refused_words[0]], [call],
                                    "schema:family rhyme")
    check("CONTROL: a supported pair relation still discriminates its actual coordinates",
          kept == [kept_words[0]] and refused == [refused_words[0]],
          (kept, refused))


def test_a_pair_finding_names_its_own_group():
    """`MISSING.md` M-207 — two groups can hold ONE line pair at TWO words.

    THE DEFECT, found by writing seed 4010's song. `_violated_groups`
    attributed a pair finding by its `locations` — the two LINES — and asked
    which groups hold the other line. On a draft where the planner had drawn
    BOTH an end-word group and a word-2 group over lines 5 and 6, both
    answered, so a HOMEOTELEUTON computed on the END WORDS ('hold'/'cold')
    marked the WORD-2 place violated. The brief then told the writer *"group
    B at its word 2 — VIOLATED, this is the word to change"* about a pair
    `relations.pair_satisfies` answers True on, and emptied its own offer
    with doctrine 9's ban on the call word's family.

    The fact was one field away the whole time: the two-tier ban runs over
    `grade()`'s VERDICTS and a verdict carries `label`.
    """
    print("\n54. M-207 — a pair finding names two LINES, and the group it "
          "was actually judged in")
    # DERIVED since 2026-12-11 (`_twin_pairs`); until then the phonological
    # twins' ~~wait/weight/hold/cold~~ were typed. A drawn homophone pair is
    # bound at L1's T3 and L2's T2, a drawn same-spelled rhyme pair at the
    # line ends, and the other words are drawn end words.
    homophones, rimes = _twin_pairs()
    rng = __import__("random").Random(f"{CL.seed()}/revise/m207")
    (h1, h2), (r1, r2) = rng.choice(homophones), rng.choice(rimes)
    fill = [d["word"] for d in CL.draw_words(
        5, "revise/m207/fill",
        where=lambda w: w not in {h1, h2, r1, r2} and w.isalpha())]
    lines = [" ".join([fill[0], fill[1], h1, fill[2], r1]),
             " ".join([fill[3], h2, fill[4], r2])]
    print(f"    derived: homophones {h1}/{h2} of {len(homophones)}, "
          f"same-spelled rhyme {r1}/{r2} of {len(rimes)}; lines {lines}")
    # B binds word 3 against word 2; H binds the two line ENDS. Both hold the
    # same LINE PAIR, at different WORDS — which is what the planner's own
    # overlap rule guarantees whenever two groups share a pair (M-80).
    m = SC.mandate([["1.T3", "2.T2"], [1, 2]], n_lines=2,
                   relations={"A": "schema:rime riche"})
    R = RV.Reviser()
    # Since 2026-10-27 (D6 on #519) inspect() files no ban on a pair that
    # holds, so the finding the attribution reads is built here from the
    # same verdict through `earned_pair_ban`, which still exists.
    b = [x for x in R.brief(lines, m) if x.line_no == 2]
    check("the brief files no HOMEOTELEUTON and calls neither place violated",
          not b or (not any(f.code == "HOMEOTELEUTON" for f in b[0].findings)
                    and not b[0].violated_groups),
          [f.code for f in b[0].findings] if b else "not briefed")
    rep = R.grade(lines, m)
    bans = [f for f in (R.earned_pair_ban(v) for v in rep["verdicts"]) if f]
    check("the premise: the ban, asked directly, fires on the END words",
          any(f.code == "HOMEOTELEUTON" for f in bans),
          [f.code for f in bans])
    ban = next((f for f in bans if f.code == "HOMEOTELEUTON"), None)
    if ban is None:
        return
    check("...and the judge PASSES the other place",
          RL.pair_satisfies(
              RL.REGISTRY["rime riche"],
              RL.build_stream(lines, RV._relation_phonology(),
                              declaration={"language": "eng"}),
              (0, 2), (1, 1)) is True)
    check("the finding NAMES its own group — read off the verdict's `label`, "
          "not inferred from the lines",
          tuple(ban.groups) == ("B",), ban.groups)
    import dataclasses as _dc
    _mut = _dc.replace(ban, groups=())
    _groups = [(k, [x for x in m.groups[k] if x != 2])
               for k in range(len(m.groups)) if 2 in m.groups[k]]
    check("the MUTATION — the same finding with its group dropped marks "
          "BOTH places, which is what every brief did before this repair",
          RV.Reviser._violated_groups(m, 2, _groups, [_mut])
          == {0, 1}
          and RV.Reviser._violated_groups(m, 2, _groups, [ban]) == {1},
          (sorted(RV.Reviser._violated_groups(m, 2, _groups, [_mut])),
           sorted(RV.Reviser._violated_groups(m, 2, _groups, [ban]))))
    check("`groups` is DISCLOSURE — a Finding that names none is the object "
          "it always was, and no default changed",
          FL.Finding("X", "note", "m", "e", [1, 2]).groups == ())


def test_a_holding_pair_with_a_pursued_note_is_not_violated():
    """A pair that HOLDS is never labelled VIOLATED and never asked to change.

    2026-10-02 this pinned the LABEL only: a pair that held and carried a
    MODAL_RHYME note stayed in `violated_groups`, offered a field, forbade the
    modal head and was printed "which the loop still asks to change". Since
    2026-10-27 (D6 on #519) a note never asks for a word to change: the group
    is not in `violated_groups`, no field is offered, and the renderers say
    HOLDS as written. read/bed no longer carries the note at all, so the note
    rendering is pinned on the same brief with a note attached.
    """
    print("\n70. a holding pair is not VIOLATED and is not asked to change")
    import dataclasses
    from quality import propose as PR
    # REMOVED 2026-12-11: read/bed and mic/bike holding checks repeat §29; covered by "...files no MODAL_RHYME or HOMEOTELEUTON" and its no-brief check.
    # DRAWN since 2026-12-11 (read/floor was typed): two drawn lines whose
    # end words are one syllable, read one way (`_monosyllable_at`), on two
    # different last stressed vowels (`DB.different_vowel`) and sharing no
    # phone, so no relation the default admits can hold the pair.
    l1 = _bare(CL.lines(1, "revise/held-note/L1", where=lambda l: (
        _FILLER(l) and _monosyllable_at(l, -1)))[0])
    w1 = CL.words_of(l1)[-1]
    l2 = _bare(CL.lines(1, "revise/held-note/L2", where=lambda l: (
        _FILLER(l) and _monosyllable_at(l, -1) and DB.different_vowel(l1, l)
        and set(CL.cmudict()[CL.words_of(l)[-1]]).isdisjoint(
            CL.cmudict()[w1])))[0])
    bad = [l1, l2]
    print(f"    drawn: {bad}")
    m = SC.mandate([[1, 2]], n_lines=2)
    R = RV.Reviser()
    bv = next((x for x in R.brief(bad, m) if x.line_no == 2), None)
    check("CONTROL: L2 of the pair that does not hold is briefed",
          bv is not None, "L2 carries no brief")
    if bv is None:
        return
    # The standing text, built from the drawn end word in the program's own
    # shape (`Brief.__str__`: `L{n} ({w!r})` and then ` — VIOLATED`).
    violated = f"L1 ({w1!r}) — VIOLATED"
    check("a pair that does NOT hold is still VIOLATED, with no note "
          "recorded",
          bv.violated_groups == ("A",)
          and not getattr(bv, "noted_groups", None)
          and violated in str(bv),
          (bv.violated_groups, getattr(bv, "noted_groups", None), violated))
    held = dataclasses.replace(bv, violated_groups=(),
                               noted_groups={"A": ("SHARED_SUFFIX",)})
    check("a group holding with a note prints HOLDS as written, with the "
          "note, and no request to change",
          "— HOLDS as written (NOTE SHARED_SUFFIX)" in str(held)
          and "asks to change" not in str(held)
          and "VIOLATED" not in str(held), str(held))
    prompt = PR.render_line(held, bad)
    # REPINNED 2026-11-14 (#671 A11): HOLDS is the status; the instruction
    # that followed it ("leave that word alone") is gone -- only breaking
    # the group rejects.
    check("the writer prompt says the same: HOLDS as written, with no "
          "instruction after it, and not 'this is the word to change'",
          "— HOLDS as written (NOTE SHARED_SUFFIX)\n" in prompt
          and "leave that word alone" not in prompt
          and "the word to change" not in prompt
          and "asks to change" not in prompt, prompt[:600])
    # REMOVED 2026-12-11: `dead` verify repeats §41; covered by "moving to a word the internal ranking calls most predictable is NOT rejected for that".


def test_the_offer_falls_back_per_call_when_the_conjunction_is_empty():
    """`MISSING.md` M-202, repointed 2026-10-27 (D6 on #519). The brief used
    to print per-call menus when no word answered every call. It prints no
    menu now; what stands is the M-202 finding itself: the grader flags
    PAIRS, so a word answering ONE call, spliced at the slot the brief
    names, is accepted. The words come from the test's own oracle."""
    print("\n53. M-202 — no per-call menu, and a one-call answer is still "
          "accepted")
    from quality import propose as PR
    from quality.loop import swap_at_slot
    # DRAWN since 2026-12-11 (the three lines were typed): L1's and L2's end
    # words and L3's T2 word -- the group's three places -- are on three
    # different last stressed vowels (`DB.different_vowel`), so no pair of
    # them rhymes and L3 is briefed with two calls; L3's T2 word is one
    # syllable read one way (`_monosyllable_at`) and not its end word.
    l1 = _bare(CL.lines(1, "revise/one-call/L1", where=_FILLER)[0])
    l2 = _bare(CL.lines(1, "revise/one-call/L2", where=lambda l: (
        _FILLER(l) and DB.different_vowel(l1, l)))[0])
    l3 = _bare(CL.lines(1, "revise/one-call/L3", where=lambda l: (
        _FILLER(l) and len(CL.words_of(l)) >= 4 and _monosyllable_at(l, 1)
        and DB.different_vowel(l1, l2, CL.words_of(l)[1])))[0])
    draft = [l1, l2, l3]
    print(f"    drawn: {draft}")
    m = SC.mandate([["1", "2", "3.T2"]], n_lines=3, default_relation="RHYME")
    b = {x.line_no: x for x in R.brief(draft, m)}.get(3)
    check("L3 is briefed with no joint search result and no per-call menu",
          b is not None and not b.joint_conflict and not b.partial_by_call
          and not b.candidates,
          None if b is None else (b.joint_conflict, b.partial_by_call))
    prompt = PR.render_line(b, draft)
    check("...and the prompt prints neither the struck sentence's block nor "
          "a per-call list",
          "NO JOINT" not in prompt and "WHAT EACH CALL" not in prompt
          and "OFFERED" not in prompt, prompt[:300])
    calls = tuple(dict.fromkeys(
        w for _, _, cl in b.must_answer for _, w in cl if w))
    accepted, asked = [], 0
    for call in calls:
        offered, _head = R.joint_field((call,))
        # The oracle's words ANSWER the call under the declared RHYME by the
        # dictionary (`CL.end_key`), read on the words alone, never on what
        # `verify` does with them: the default field also offers near
        # partners (at seed 3 `lord` for `abroad`), which the declared
        # relation does not admit, so they answer no call. (2026-12-11)
        key = CL.end_key(call, "rhyme")
        rhymes = [w for w in offered if w.isalpha()
                  and CL.end_key(w, "rhyme") == key]
        asked += len(rhymes[:6])
        for w in rhymes[:6]:
            moved = swap_at_slot(draft[2], b.slot, w, lex=R.lex)
            if moved is None:
                continue
            after = list(draft)
            after[2] = moved
            v = R.verify(draft, after, m, targeted={3})
            if v.get("accepted"):
                accepted.append((call, w, v["fixed"]))
                break
    if not asked:
        raise AssertionError(
            f"PREMISE: no word the field offers for {calls} rhymes with its "
            f"call by the dictionary (LYRIC_DRAW_SEED={CL.seed()})")
    check("a word answering ONE call, spliced at the slot the brief names, "
          "is ACCEPTED by `verify()`", accepted, accepted[:3])


def test_the_per_call_menu_is_screened_by_the_grader():
    print("\n69. M-315 repointed (D6, 2026-10-27): a brief at a non-default "
          "place carries no per-call menu, so no menu can cost a pair its "
          "measurement")
    from quality import propose as _PRp
    # Twenty drawn lines of five words or more, so every slot the group
    # below binds has its token. No check reads their words.
    draft = [_bare(l) for l in CL.lines(
        20, "revise/per-call/draft",
        where=lambda l: _FILLER(l) and len(CL.words_of(l)) >= 5)]
    m = SC.mandate([["3.head", "7.T2", "8", "9.T3", "12.T2", "13.T5",
                     "14.T1", "15.T5"]], n_lines=20)
    # Seven members bind a place other than the line end. The grade charges
    # the group's failure to the members it judges against, so which of them
    # carries a finding is a property of the draw: the brief read below is
    # the first of the seven the grade files on, asked for by target. The
    # CONTROL states that one exists.
    filed = R.inspect(draft, m)["per_line"]
    ln = next((x for x in (3, 7, 9, 12, 13, 14, 15) if filed.get(x)), None)
    print(f"    the brief read below is L{ln}'s" if ln else
          "    the grade files on no member at a place other than the end")
    b = (None if ln is None else
         {x.line_no: x for x in R.brief(draft, m, target_lines={ln})}.get(ln))
    check("CONTROL: a member at a place other than the line end is briefed, "
          "so the checks below read a brief",
          b is not None,
          "the grade filed on none of the seven" if ln is None else
          "the grade filed on the member and its targeted brief is missing")
    check("the member's brief carries no joint search result, no per-call "
          "menu and no screened-word disclosure",
          b is not None and not b.joint_conflict and not b.partial_by_call
          and not b.grader_refused and not b.schema_refused,
          None if b is None else (b.joint_conflict, len(b.partial_by_call or ()),
                                  len(b.grader_refused or ())))
    prompt = _PRp.render_line(b, draft) if b is not None else ""
    check("...and the prompt prints no menu disclosure",
          prompt and "the band admitted" not in prompt
          and "WHAT EACH CALL" not in prompt, prompt[:300])


def test_the_hook_is_read_from_the_slot_not_the_snapshot():
    print("\n56. M-212 — a blueprint that declares `hook_slot` has its hook "
          "re-read from THIS draft's line at that slot, so revising the "
          "hook line is not HOOK_ABSENT; a blueprint naming only a phrase "
          "is graded exactly as before")
    import copy as _cp
    GAP_LINES, _hook, GAP_BLUEPRINT, moved = gap_draft()
    before = list(GAP_LINES)
    # A blueprint whose `hooks` is a SNAPSHOT of L3 (the chorus's first
    # line), the shape `plan.fill_plan` writes.
    bp_phrase = _cp.deepcopy(GAP_BLUEPRINT)
    bp_phrase["hooks"] = [before[2]]
    bp_slot = _cp.deepcopy(bp_phrase)
    bp_slot["hook_slot"] = 3
    after = list(before)
    # DRAWN since 2026-12-11 (a typed head was set before L3's end word): a
    # drawn line on L3's own end word (`gap_draft`), so the rhyme endpoint
    # is preserved and this control reaches the hook diff.
    after[2] = moved
    print(f"    drawn: {before}; L3 moved to {moved!r}")
    codes = lambda found: {f.code for f in found.get("whole", [])}  # noqa: E731

    f0 = R.inspect(before, GAP_SCHEME, blueprint=bp_slot)
    check("before the revision, the slot reading finds the hook (no "
          "HOOK_ABSENT) — the slot and the snapshot agree on an unmoved draft",
          "HOOK_ABSENT" not in codes(f0), str(sorted(codes(f0))))
    f1 = R.inspect(after, GAP_SCHEME, blueprint=bp_slot)
    check("after the hook line moves, the SLOT reading still finds it — the "
          "hook is whatever the draft holds at line 3 now",
          "HOOK_ABSENT" not in codes(f1), str(sorted(codes(f1))))
    f2 = R.inspect(after, GAP_SCHEME, blueprint=bp_phrase)
    check("the same revision under a PHRASE-only blueprint is HOOK_ABSENT, "
          "as it always was — a phrase the writer named names itself",
          "HOOK_ABSENT" in codes(f2), str(sorted(codes(f2))))
    # THE LOOP'S OWN GATE: `verify()` on the hook line's revision. Under the
    # snapshot it was rejected for introducing HOOK_ABSENT (the seed 7009
    # run, attempt 1 on L14); under the slot it is judged on its merits.
    v_slot = R.verify(before, after, GAP_SCHEME, targeted={3},
                      blueprint=bp_slot)
    v_phrase = R.verify(before, after, GAP_SCHEME, targeted={3},
                        blueprint=bp_phrase)
    check("verify() under the phrase blueprint names HOOK_ABSENT among its "
          "reasons and under the slot blueprint does not",
          any("HOOK_ABSENT" in r for r in v_phrase.get("reasons", []))
          and not any("HOOK_ABSENT" in r for r in v_slot.get("reasons", [])),
          f"slot={v_slot.get('reasons')} phrase={v_phrase.get('reasons')}")
    # THE HELPER'S OWN CONTRACT: dict or path, int or nothing.
    import json as _js
    import tempfile as _tf
    check("_blueprint_hook_slot reads a dict, ignores a bool, and answers "
          "None for a phrase-only blueprint",
          R._blueprint_hook_slot(bp_slot) == 3
          and R._blueprint_hook_slot(bp_phrase) is None
          and R._blueprint_hook_slot({"hook_slot": True}) is None)
    with _tf.TemporaryDirectory() as td:
        pth = os.path.join(td, "bp.json")
        with open(pth, "w", encoding="utf-8") as fh:
            _js.dump(bp_slot, fh)
        check("...and reads the same slot off a PATH, the other shape "
              "`grid.song_from_blueprint` takes",
              R._blueprint_hook_slot(pth) == 3
              and R._blueprint_hook_slot(os.path.join(td, "nope.json")) is None)


def test_an_offer_the_ban_emptied_points_at_the_group_backtrack():
    """No offer, empty or full, and no ban pointer reaches the writer (D6 on
    #519, 2026-10-27): `ban_emptied_note` was deleted with the field."""
    print("\n57. a five-line perfect-rhyme group whose L2 breaks it gets no "
          "offer and no ban pointer")
    from quality.propose import render_line
    # Five drawn lines whose end words are replaced. L1, L3, L4 and L5 end
    # on four drawn words of one rhyme, one syllable each, read one way
    # (`_monosyllables`), with four different onsets. L2 ends on a drawn
    # word on another stressed vowel, so its pairs in the group are
    # violations and L2 is briefed: the line the old code handed an offer.
    words = _monosyllables()
    rimes = {}
    for w, vc in words.items():
        rimes.setdefault(vc, {}).setdefault(CL.onset(w), w)
    first = CL.draw_words(1, "revise/ban-emptied/first",
                          where=lambda w: w in words
                          and len(rimes[words[w]]) >= 4)[0]["word"]
    group = [first]
    for k in range(3):
        taken = {CL.onset(w) for w in group}
        group += [CL.draw_words(
            1, f"revise/ban-emptied/partner{k}",
            where=lambda w, taken=taken: w in words
            and words[w] == words[first] and CL.onset(w) not in taken,
            min_files=1)[0]["word"]]
    other = CL.draw_words(1, "revise/ban-emptied/other",
                          where=lambda w: w in words
                          and words[w][0] != words[first][0])[0]["word"]
    ends = [group[0], other] + group[1:]
    lines = [" ".join(CL.words_of(l)[:-1] + [e]) for l, e in zip(CL.lines(
        5, "revise/ban-emptied/lines",
        where=lambda l: _FILLER(l) and len(CL.words_of(l)) >= 3), ends)]
    r = Reviser()
    m = SC.mandate([[1, 2, 3, 4, 5]], n_lines=5, default_relation="schema:perfect rhyme")
    b = next((b for b in r.brief(lines, m) if b.line_no == 2), None)
    check("CONTROL: L2 is briefed, so the checks below read a brief",
          b is not None, "L2 carries no finding")
    check("the brief carries no offer, no ban and no ban pointer",
          b is not None and not b.candidates and not b.forbidden_modal
          and not b.offer_emptied_by_ban,
          None if b is None else repr(b.candidates))
    check("...and no renderer prints a menu or the old backtrack pointer",
          b is not None and "joint backtrack" not in str(b)
          and "OFFERED" not in render_line(b, lines)
          and "joint backtrack" not in render_line(b, lines))
    check("the deleted pointer function is gone",
          not hasattr(RV, "ban_emptied_note"))


def test_the_verdict_carries_the_judging_spans():
    print("\n— the verdict carries the `Scored` that JUDGED it, so a renderer "
          "never reads a slotted pair off the end-word matrix (`MISSING.md` "
          "M-253)")
    # THE DEFECT, 2026-09-06, reported by a writer on the connector: a group
    # bound at L3's T2 word was graded by `_slot_score` on `night ~ left`,
    # and the `song`/`revise` renderer then printed that verdict's slot words
    # beside the END-WORD matrix cell's spans (`night ~ lamp`), so
    # `report_pair`'s attribution check said, correctly, `right is 'lamp',
    # not 'left'` — a renderer contradiction that read as a grader defect.
    import copy as _copy
    import pickle as _pickle
    import inspect as _inspect
    from lyric_harness import Attribution
    import lyric_harness as _LH
    # DRAWN since 2026-12-11 (the report's three lines were typed). The two
    # words the slotted pair judges -- L2's end word and L3's T2 word -- are
    # one syllable and read one way (`_monosyllable_at`), so the span
    # that judges them is each word whole and can claim it; L3 has four
    # words or more, so its T2 word is not its end word.
    draft = [_bare(l) for l in CL.lines(1, "revise/judging-spans/L1",
                                         where=_FILLER)]
    draft += [_bare(l) for l in CL.lines(
        1, "revise/judging-spans/L2", where=lambda l: _FILLER(l)
        and _monosyllable_at(l, -1) and _bare(l) not in draft)]
    draft += [_bare(l) for l in CL.lines(
        1, "revise/judging-spans/L3", where=lambda l: _FILLER(l)
        and len(CL.words_of(l)) >= 4 and _monosyllable_at(l, 1)
        and _bare(l) not in draft)]
    print(f"    drawn: {draft}")
    # THE CLI'S OWN SHAPE (`_groups` in lyric_harness.py): members left as
    # strings, so `mandate()` — the one definition of what a member may be —
    # parses the `3.T2` placement exactly as `--groups=2,3.T2;1,3` does.
    m = SC.mandate([["2", "3.T2"], ["1", "3"]], n_lines=3,
                   default_relation="RHYME")
    g = R.grade(draft, m)
    slotted = [v for v in g["verdicts"] if v["lines"] == (2, 3)]
    check("the slotted pair's verdict carries `spans`",
          slotted and slotted[0].get("spans") is not None,
          [sorted(v) for v in slotted[:1]])
    check("...and those spans CLAIM the verdict's own words — the judging "
          "object, not the matrix cell",
          slotted and slotted[0]["spans"].claims(*slotted[0]["endwords"]),
          slotted and (slotted[0]["endwords"],
                       getattr(slotted[0]["spans"], "kinds", None)))
    check("every verdict and every violation carries the field",
          all("spans" in v for v in g["verdicts"])
          and all("spans" in v for v in g["violations"]),
          [v["lines"] for v in g["verdicts"] if "spans" not in v])
    _, _, _, mx = R._matrix(draft)
    dflt = [v for v in g["verdicts"] if v["lines"] == (1, 3)]
    check("a DEFAULT-slot verdict's spans ARE the matrix cell's — the "
          "mosaic disclosures test_verbs §27 pins are byte-identical",
          dflt and dflt[0]["spans"] is mx[0][2]["spans"])
    # THE COPY THAT CRASHED THE VERB. `quality/replay_memo.py` deep-copies
    # every result it stores; the first verdict to carry an `Attribution`
    # met it and `revise` died in TypeError, because `copy._reconstruct`
    # sets `_frozen` BEFORE re-inserting the items. An immutable record is
    # its own copy, and any rebuild goes through __init__.
    a = slotted[0]["spans"]
    check("deepcopy of a frozen Attribution is the record itself",
          _copy.deepcopy({"v": a})["v"] is a)
    p = _pickle.loads(_pickle.dumps(a))
    def _still_frozen(x):
        try:
            x["x"] = 1
            return False
        except TypeError:
            return True
    check("pickle round-trips equal AND still frozen",
          p == a and isinstance(p, Attribution) and _still_frozen(p))
    # THE RENDERER READS THE VERDICT, NOT THE MATRIX (source pin): the block
    # that builds `span_by_pair` in lyric_harness reads `v.get("spans")` and
    # no longer calls `_matrix` to fetch a score for a violation.
    src = _inspect.getsource(_LH.main)
    i = src.find("span_by_pair = {}")
    blk = src[i:i + 900]
    check("the verb's span_by_pair block reads the verdict's spans and "
          "never `_matrix(lines)`",
          i >= 0 and 'v.get("spans")' in blk and "_matrix(lines)" not in blk,
          blk[:200])


def test_a_slot_offer_names_only_words_the_slot_can_anchor():
    print("\n— a token-slot offer names only words the grade can anchor "
          "there (song run A, 2026-09-30)")
    # THE DEFECT: a 20-line run bound L16's end word to L17's third word,
    # and the revise brief offered `on` FIRST for that place. `on` carries no
    # stress at T3, so `slots.resolve` finds no anchor, the grade REFUSES the
    # pair, and the writer who took the first offered word was rejected for
    # turning a judged pair into a refused one. The default-relation offer is
    # not screened through the grade (M-315), so the slot's own anchor test
    # has to be asked of it: the SAME predicate `grade()` applies.
    from quality import slots as _SL
    import lyric_harness as _LH
    # DRAWN since 2026-12-11 (the run's two lines were typed): two drawn
    # lines, L2 of four words or more so its T3 word is not its end word.
    draft = [_bare(l) for l in CL.lines(1, "revise/slot-offer/call",
                                         where=_FILLER)]
    draft += [_bare(l) for l in CL.lines(
        1, "revise/slot-offer/place",
        where=lambda l: _FILLER(l) and len(CL.words_of(l)) >= 4
        and _bare(l) != draft[0])]
    print(f"    drawn: {draft}")
    m = SC.mandate([["1.endword", "2.T3"]], n_lines=2)
    b = {x.line_no: x for x in R.brief(draft, m)}.get(2)
    # The brief offers nothing since 2026-10-27 (D6 on #519); the place
    # field it was built from is asked for directly, so the anchoring
    # screen below is still held to the grade.
    check("the brief offers no words at L2's T3 place",
          b is None or not b.fields_by_slot, b and b.fields_by_slot)
    f = R.member_place_field(draft, m, 2, 0)
    check("the fixture: the internal T3 place field is non-empty",
          f is not None and len(f.offered) > 0,
          (list(f.offered)[:6], f.grader_refused) if f else f)
    if f is None:
        return
    bad = [w for w in f.offered if not R._anchors_at(draft[1], f.slot, w)]
    check("every offered word anchors at T3 when spliced in — the grade "
          "could judge each of them", bad == [], bad)
    # 2026-10-01, CLAUDE.md standing rule 5: a small word may be sung
    # stressed, so `on` anchored at T3 on its stressed reading AA1 N and the
    # grade judged the spliced pair. DERIVED since 2026-12-11, over the
    # whole population rather than the run's one word: every SMALL word --
    # one the program's own weak lists name (`WEAK_ALWAYS_V2`,
    # `WEAK_NONFINAL_V2`) -- that has a reading with a primary stress in the
    # raw cmudict.dict must anchor at T3 spliced in, and none the field held
    # before the anchor screen is named as one the grader could not judge.
    small = sorted(w for w in _LH.WEAK_ALWAYS_V2 | _LH.WEAK_NONFINAL_V2
                   if any(p.endswith("1") for r in _raw_cmudict().get(w, ())
                          for p in r))
    unanchored = [w for w in small
                  if not R._anchors_at(draft[1], f.slot, w)]
    cur = R._incumbent(draft, 2, f.slot)
    pre, _forb, _drop = R.joint_field_screened(list(f.calls), exclude=(cur,))
    small_refused = [w for w in small if w in pre and w in f.grader_refused]
    nonword = CL.nonword("revise/slot-offer/nonword")
    check("every small word with a stressed reading anchors at T3 sung "
          "stressed, none the field held is named as one the grader could "
          "not judge — and the anchor predicate still refuses a word no "
          "dictionary reads",
          small and not unanchored and not small_refused
          and not R._anchors_at(draft[1], f.slot, nonword),
          f"{len(small)} small words; not anchoring {unanchored}; "
          f"grader-refused {small_refused}; nonword {nonword!r}")
    # The CONTROL, drawn since 2026-12-11 (`swan` was typed): a content word
    # -- not small -- from the field the calls give BEFORE the anchor screen
    # (`joint_field_screened`, the screen's own input) is still offered.
    content = sorted(w for w in pre if w not in small and w != cur)
    if not content:
        raise AssertionError(
            f"PREMISE: the field before the anchor screen holds no content "
            f"word for calls {f.calls} (LYRIC_DRAW_SEED={CL.seed()})")
    import random as _rnd
    kept = _rnd.Random(f"{CL.seed()}/revise/slot-offer/content").choice(
        content)
    check("control: a content word the slot does anchor is still offered",
          kept in f.offered, (kept, list(f.offered)[:12]))


def test_a_denominator_changes_no_verdict_but_meter_locked():
    print("\n— the planner draws the denominator (owner ruling 2026-10-19): "
          "same beats, same grouping, same verdicts")
    # `plan._sample_unit` replaced `_unit_for` (8 if any group is 3, else 4),
    # so the same bars now reach the grader as 3/4, 3/8 or 3/16. The slot
    # arithmetic never reads the unit; this holds the WHOLE finding set to
    # that, per line and whole-draft, and names the one judgment that does
    # read it: `grid.uniformity` scores `four_four` as (beats, unit) ==
    # (4, 4), so METER_LOCKED fires on 4/4 and not on the same bars as 4/8 or
    # 2/2. That reading is a grader input and is left as it is here; whether
    # it should test pulses and grouping instead is the owner's call (#519).
    # Eight drawn lines of nine syllables, read so by the dictionary and by
    # the meter reader (`_metered(9)`). Nine is more than a bar holds at two
    # slots a pulse in 3/4 (6) and in 4/4 (8), so every line carries
    # `SLOTS_EXCEEDED` at both, which the CONTROL states. The sets compared
    # also hold the assonance verdicts the mandate asks for; no unit can move
    # those, and without the CONTROL they alone would keep the per-line sets
    # non-empty.
    lines = [_bare(l) for l in CL.lines(8, "revise/denominator/lines",
                                        where=_metered(9))]
    sub = FT.Subdivision(slots_per_pulse=2,
                         source="test_revise.py denominator test, a declared choice "
                                "for this fixture only")
    m = SC.mandate("AABBCCDD", default_relation="ASSONANCE")

    def graded(beats, groups, unit):
        meter = {"beats": beats, "unit": unit, "groups": groups}
        bp = {"sections": [
                  {"name": f"V{k + 1}", "bars": 4, "start_bar": 4 * k + 1,
                   "meter": dict(meter)} for k in range(2)],
              "lines": [{"text": t, "bar": i + 1, "beat": 1,
                         "duration": beats, "section": f"V{i // 4 + 1}"}
                        for i, t in enumerate(lines)]}
        f = R.inspect(lines, m, blueprint=bp, subdivision=sub)
        per = sorted((ln, x.code, x.severity)
                     for ln, fs in f["per_line"].items() for x in fs)
        whole = sorted((x.code, x.severity) for x in f["whole"])
        return per, whole

    three = {u: graded(3, [3], u) for u in (4, 8, 16)}
    four = {u: graded(4, [2, 2], u) for u in (4, 8, 2)}

    def _over(per):
        return {ln for ln, c, _s in per if c == "SLOTS_EXCEEDED"}

    check("CONTROL: at 3/4 and at 4/4 every line carries SLOTS_EXCEEDED, so "
          "the sets compared below hold meter findings",
          _over(three[4][0]) == _over(four[4][0]) == set(range(1, 9)),
          {"3/4": sorted(_over(three[4][0])), "4/4": sorted(_over(four[4][0]))})
    check("3/4, 3/8 and 3/16 over the same bars grade IDENTICALLY — every "
          "per-line and whole-draft finding, code and severity",
          three[4] == three[8] == three[16] and three[4][0],
          sorted({c for _ln, c, _s in three[4][0]}))
    check("4/4, 4/8 and 4/2 grade identically line by line",
          four[4][0] == four[8][0] == four[2][0] and four[4][0])
    _d8 = sorted(set(four[4][1]) ^ set(four[8][1]))
    _d2 = sorted(set(four[4][1]) ^ set(four[2][1]))
    check("...and whole-draft the ONLY difference is METER_LOCKED, which "
          "reads the literal 4/4 — present at /4, absent at /8 and /2",
          _d8 == _d2 == [("METER_LOCKED", "note")]
          and ("METER_LOCKED", "note") in four[4][1],
          {"4/8": _d8, "4/2": _d2})


def test_a_declared_return_is_not_a_collision():
    print("\n— a chorus the mandate declares as returning is not charged as "
          "a collision with itself (song \"Last Run\", 2026-10-18)")
    # THE DEFECT: a 20-line song whose chorus L1-8 comes back verbatim at
    # L13-20 was certified with 8 REPEAT_ACROSS_GROUPS and 6
    # SCHEME_COLLISION notes, every one on a pair the mandate itself requires
    # -- the same line (REQUIRE_RETURN) or a rhyme carried through the return
    # (REQUIRE_RHYME). The collision loop asked only whether the RAW groups
    # shared the pair, and a returned line is in none of them; it never asked
    # `Mandate.requirement()`, the answer every other reader of the pair uses.
    web = DB.mandate_web()
    # The first family supplies three distinct rhyming endings, including
    # the free-line control below. Each remaining group has its own rhyme.
    chorus = [web[n] for n in (1, 2, 5, 3, 6, 11, 4, 8)]
    verse = [web[n] for n in (10, 7, 41, 12)]
    lines = chorus + verse + chorus
    groups = [[1, 4], [2, 7], [5, 8], [9, 12]]
    m = SC.mandate(groups, n_lines=20, returns="13-20<=1-8")
    rep = R.grade(lines, m)
    declared = {(i, j) for i in range(1, 21) for j in range(i + 1, 21)
                if m.requirement(i, j) in (SC.REQUIRE_RETURN,
                                           SC.LICENSE_REPEAT,
                                           SC.REQUIRE_RHYME)}
    charged = sorted(tuple(c["lines"]) for c in rep["collisions"]
                     if tuple(c["lines"]) in declared)
    check("no pair the mandate requires (a return, or a rhyme carried "
          "through one) is reported as a collision", charged == [], charged)
    echoes = {tuple(c["lines"]) for c in rep.get("required_echoes", ())}
    check("and the pairs are not deleted: each is kept as a required echo, "
          "the verbatim returns and the carried rhymes alike",
          {(1, 13), (8, 20), (1, 16), (4, 13), (13, 16)} <= echoes,
          sorted(echoes))
    ins = R.inspect(lines, m)
    on_declared = [(f.code, f.locations) for fs in ins["per_line"].values()
                   for f in fs if f.code in COLLISION_FINDINGS
                   and tuple(sorted(f.locations)[:2]) in declared]
    check("so inspect() files no collision finding on them either",
          on_declared == [], on_declared[:6])

    # CONTROL: the same draft with NO return declared is charged exactly as
    # before -- the fix reads the declaration, it does not guess a refrain
    # from the words.
    plain = SC.mandate(groups, n_lines=20)
    prep = R.grade(lines, plain)
    got = {tuple(c["lines"]) for c in prep["collisions"]}
    check("control: undeclared, L1~L13 is still a REPEAT collision and "
          "L4~L13 a rhyme collision", {(1, 13), (4, 13)} <= got,
          sorted(got))
    check("control: undeclared, nothing is a required echo",
          not prep.get("required_echoes"), prep.get("required_echoes"))

    # THE REFRAIN MERGE MUST STILL SEE ITS EDGES. With the returned chorus
    # given letters of its own, `group_merges` condition (a) needs every
    # cross edge, and those edges are now required echoes rather than
    # collisions; the declared merge has to survive the move.
    own = groups + [[13, 16], [14, 19], [17, 20]]
    mm = SC.mandate(own, n_lines=20, returns="13-20<=1-8")
    merges = {tuple(sorted(mg["groups"])): mg["declared"]
              for mg in R.group_merges(lines, mm)}
    check("with the return given its own letters, A/E and C/G still merge "
          "and are still DECLARED", merges.get((0, 4)) is True
          and merges.get((2, 6)) is True, merges)

    check("the excused pairs are listed in the coverage report, not simply "
          "gone", {(1, 13), (4, 13)} <= {tuple(e["lines"]) for e in
                                         ins["coverage"]["required_echoes"]},
          ins["coverage"].get("required_echoes", [])[:4])

    # A TRUE POSITIVE SURVIVES: a free verse line that happens to rhyme with
    # the chorus is an unmandated rhyme on both sides of the return.
    tl = list(lines)
    tl[10] = web[34]
    tr = {tuple(c["lines"]) for c in R.grade(tl, m)["collisions"]}
    check("a free verse line rhyming with the chorus is still reported, "
          "against the original and against the copy",
          {(1, 11), (4, 11), (11, 13), (11, 16)} <= tr, sorted(tr))

    # A REPEAT ON A COPY OF A MANDATED RHYME PAIR, verbatim: L4 now ends on
    # L1's word. L4~L13 is then L4~L1 again, which grade() judges as the
    # mandated pair -- reported there once, not a second time here.
    rl = list(lines)
    rl[3] = " ".join(CL.words_of(chorus[3])[:-1] + CL.words_of(chorus[0])[-1:])
    rr = R.grade(rl, m)
    # REPINNED 2026-11-20 (owner's ruling): ~~a violation of that pair~~ --
    # night/night on a mandated pair is identical rhyme and passes; it is
    # still judged there, and still not reported again on its copy.
    check("a same word on a mandated pair is identical rhyme on that pair "
          "(L1/L4), not a violation, and is not reported again on its "
          "verbatim copy L4~L13",
          not any(tuple(v["lines"]) == (1, 4) for v in rr["violations"])
          and (4, 13) not in {tuple(c["lines"]) for c in rr["collisions"]},
          (sorted(tuple(v["lines"]) for v in rr["violations"]),
           sorted(tuple(c["lines"]) for c in rr["collisions"])))

    # A BROKEN RETURN STILL SURFACES, and the copy that now repeats where the
    # mandate needs a rhyme is reported with a sentence that is TRUE.
    bl = list(lines)
    bl[12] = web[36]
    bi = R.inspect(bl, m)
    bcol = {tuple(c["lines"]): c for c in bi["grade"]["collisions"]}
    check("a copy that changed its end word: L4~L13 is still "
          "a collision, because no judged pair speaks for it",
          (4, 13) in bcol and bcol[(4, 13)]["carried"] == (4, 1),
          sorted(bcol))
    msgs = [f.message for fs in bi["per_line"].values() for f in fs
            if f.code in COLLISION_FINDINGS and f.locations[:2] == [4, 13]]
    check("and its finding says the pair must rhyme through the return, not "
          "that it shares no mandated group",
          msgs and all("must RHYME through a declared return" in t
                       and "L13 returns L1" in t
                       and "share no mandated group" not in t for t in msgs),
          msgs)
    check("and the broken return itself is still a RETURN_NOT_VERBATIM flag",
          any(f.code == "RETURN_NOT_VERBATIM"
              for fs in list(bi["per_line"].values()) + [bi["whole"]]
              for f in fs), sorted({f.code for fs in bi["per_line"].values()
                                    for f in fs}))

    # THE SECOND SONG'S SHAPE (BB8, same day): a two-line chorus group whose
    # rhyme is only an assonance, returned at once. The copies drew
    # REPEAT_ACROSS_GROUPS on 7~9 and 8~10 and NEAR_COLLISION on 7~10, 8~9
    # and 9~10 -- every one a pair the mandate requires.
    # The final pair shares a stressed vowel but uses two different rhymes.
    bb = [web[n] for n in (6, 5, 41, 26, 11, 2, 1, 13, 1, 13)]
    bm = SC.mandate([[1, 4], [7, 8]], n_lines=10, returns="7,9;8,10")
    brep = R.grade(bb, bm)
    bdecl = {(i, j) for i in range(1, 11) for j in range(i + 1, 11)
             if bm.requirement(i, j) in (SC.REQUIRE_RETURN, SC.LICENSE_REPEAT,
                                         SC.REQUIRE_RHYME)}
    bleft = sorted(tuple(c["lines"]) for c in brep["collisions"]
                   if tuple(c["lines"]) in bdecl)
    check("BB8's shape: no REPEAT, rhyme or NEAR collision on any declared "
          "pair (7~9, 8~10, 7~10, 8~9, 9~10)", bleft == [],
          [(tuple(c["lines"]), c["relations"]) for c in brep["collisions"]])
    check("and the copies of a failing mandated rhyme are echoes of it, "
          "while the original pair is still judged",
          {(7, 9), (8, 10)} <= {tuple(e["lines"])
                                for e in brep["required_echoes"]}
          and any(tuple(v["lines"]) == (7, 8) for v in brep["verdicts"]),
          (sorted(tuple(e["lines"]) for e in brep["required_echoes"]),
           [tuple(v["lines"]) for v in brep["verdicts"]]))

if __name__ == "__main__":
    # DEALT ACROSS CI SHARDS AND TIMED, through the one idiom in
    # `quality/shard.py` (2026-09-05, `MISSING.md` M-244). `TEST_REVISE_SHARD=k/n`
    # runs the sections whose index here is ≡ k-1 (mod n); unset runs them
    # all, byte-identical to the serial block this replaces. The tuple's
    # ORDER is the balance. Runs 47399632276 and 47411876522 measured
    # the sections used by both the two-way mutation and four-way PR deal.
    # Keep the two large group/collision sections in separate residues in
    # both shapes. The heavier two-way sum fell from 722s to 503s when the
    # latter run's section timings were replayed with this order.
    # On 47658234564 the heaviest four-way residue was 385.4s.
    # Exchange same-parity sections to bring that replay to 314.6s
    # while keeping both two-way partitions intact.
    from quality.shard import run_sections
    _SECTIONS = (test_the_per_call_menu_is_screened_by_the_grader,
                 test_the_loop_does_not_write,
               test_the_brief_excludes_the_modal_region,
               test_a_revision_may_not_trade_one_defect_for_another,
               test_the_four_rejections_on_the_songs_own_shape,
               test_a_pair_finding_names_its_own_group,
               test_reject_restructuring,
               test_reject_a_no_op,
               test_stanza_lock_reaches_the_loop_not_only_the_grid_verb,
               test_verify_never_returns_a_score,
               test_no_mandate_is_a_refusal_not_a_pass,
               test_every_way_of_declaring_the_same_mandate_agrees,
               test_the_song_the_loop_could_not_grade,
               test_meter_folds_into_the_same_finding_set,
               test_an_overlapping_cover_is_gradeable,
               test_a_derived_cover_is_independent_at_another_theta,
               test_the_whole_draft_half_reaches_the_report,
               test_x_is_not_a_rhyme_class_in_the_floor_either,
               test_overlapping_spans_reaches_the_loop_not_only_fit,
               test_the_field_is_the_graders_own_field,
               test_an_offer_the_ban_emptied_points_at_the_group_backtrack,
               test_reject_taking_the_modal_candidate,
               test_uncovered_bars_reaches_the_loop_not_only_fit,
               test_the_modal_set_against_a_declared_reference,
               test_the_collision_set_is_partitioned_not_silenced,
               test_why_a_collision_earns_no_field,
               test_the_group_grader_reproduces_check_scheme,
               test_song_function_folds_into_the_same_finding_set,
               test_grade_asks_the_mandate_before_the_switch,
               test_blueprint_declared_says_whether_meter_was_asked,
               test_modal_rhyme_fires_on_a_passing_pair,
               test_return_out_of_range_names_a_case_it_cannot_be_given,
               test_excused_by_overlap_is_a_per_line_condition,
               test_scheme_unreadable_is_not_a_violation,
               test_scope_reaches_the_collision_loop,
               test_the_readability_report_joins_the_revision_loop,
               test_a_declared_return_is_not_slop,
               test_accept_a_real_fix,
               test_findings_are_not_printed_six_times,
               test_substituted_end_word_reaches_the_loop,
               test_what_the_loop_can_say_on_the_declared_mandate,
               test_a_blank_line_is_refused_not_renumbered,
               test_a_holding_requirement_is_not_fixed_by_breaking_it,
               test_the_mandate_block_is_gated_on_the_mandate,
               test_rule_three_asks_whether_a_word_was_taken,
               test_the_forbidden_list_is_two_rules_in_two_fields,
               test_a_return_is_not_rendered_as_a_rhyme,
               test_a_report_says_when_the_named_pair_is_not_the_evidence,
               test_the_field_says_which_door_it_was_read_at,
               test_a_refusal_speaks_for_one_group_not_the_pair,
               test_a_field_is_per_place_not_per_line,
               test_the_findings_own_direction_is_pinned,
               test_the_offer_is_screened_from_the_offered_words_own_side,
               test_the_offer_falls_back_per_call_when_the_conjunction_is_empty,
               test_reject_rewriting_untargeted_lines,
               test_a_holding_pair_with_a_pursued_note_is_not_violated,
               test_the_ban_is_the_same_field_as_the_offer,
               test_a_differ_coda_relation_is_offered_from_the_vowel_band,
               test_the_hook_is_read_from_the_slot_not_the_snapshot,
               test_no_joint_candidate_was_a_coordinate_of_a_literal,
               test_the_verdict_carries_the_judging_spans,
               test_a_slot_offer_names_only_words_the_slot_can_anchor,
               test_a_declared_return_is_not_a_collision,
               test_a_denominator_changes_no_verdict_but_meter_locked)
    sys.exit(run_sections(_SECTIONS, "TEST_REVISE_SHARD", FAILURES,
                          footer="all revision-loop regressions pass"))
