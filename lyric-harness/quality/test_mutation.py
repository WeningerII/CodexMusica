#!/usr/bin/env python3
"""The regression that makes M1 impossible to repeat SILENTLY.

    python3 quality/test_mutation.py            # every mutation, declared subsets
    python3 quality/test_mutation.py --static   # list, anchors, bounded runner controls
    python3 quality/test_mutation.py --core     # M1 and the two controls only
    python3 quality/test_mutation.py --full     # every mutation vs every green test
    python3 quality/test_mutation.py --shard=2/4  # one rotation slice of the list

WHAT THIS FILE ASSERTS
----------------------
That `quality/mutate.py`'s SURVIVING set is empty, or is exactly the allowlist
declared below with a written reason per entry.

BACKLOG 1.1's acceptance condition is "M1 is caught, and the runner's
surviving-mutation list is empty or explicitly declared". M1 is the head/tail
alignment revert: the most consequential fix in the project, changing the
band's verdict on 79.9% of unequal-length anchor pairs on the 152 sonnets, run
against all 23 test files and `battery.py` on 2026-08-11, and SURVIVED. This
file is what fails if that ever becomes true again.

It is a test ABOUT THE TESTS, and it fails for two quite different reasons that
must not be confused:

  SURVIVED   a planted defect ran the whole suite and nothing went red. That is
             a hole, and the fix is a new assertion, never a shorter list.
  STALE      a mutation's anchor text is no longer in the file it targets. That
             is not a hole; the code moved and the LIST needs updating. Reported
             separately for exactly that reason -- collapsing the two would let
             a hole be closed by deleting the mutation that found it.

The THIRD outcome is INDETERMINATE: a detector never finished. This is not a
catch or a hole, but it MUST fail release qualification. A busy machine earns
an explicit incomplete run, never a green assertion about tests it did not run.

WHY THE ALLOWLIST HAS TO CARRY PROSE
------------------------------------
An allowlist of mutation names is a list of defects this project has agreed not
to detect. That is sometimes the right answer -- a mutation can be equivalent,
or can target behaviour the repo has deliberately left undecided -- but it is
never the cheap answer, and a bare name gives the next reader no way to tell
"we decided" from "we gave up". Each entry is a sentence saying which.
"""

import argparse
from dataclasses import replace
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

import mutate  # noqa: E402

# ---------------------------------------------------------------------------
# THE ALLOWLIST. Empty is the target and empty is what it is.
#
# Format: name -> the reason this project accepts that no test detects it.
# A mutation belongs here only if detecting it would be WRONG, not if writing
# the detector would be work.
# ---------------------------------------------------------------------------
ALLOWLIST = {
    "M4": (
        "EQUIVALENT MUTANT, proved rather than assumed. M4 deletes doctrine "
        "25's tripwire from `channel_agreement` -- the `1.0 if (not ca and "
        "not cb)` clause that makes two ABSENT codas AGREE -- and the "
        "behaviour does not move: over 4,000 random CMUdict anchor pairs, "
        "1,206 of which have at least one both-absent aligned coda, "
        "`channel_agreement` differs on 0 and the resulting RELATION SET differs "
        "on 0. The reason is that `cluster_sim` opens with its own `if not a "
        "and not b: return 1.0`, so the band's clause RESTATES a guarantee "
        "the comparator already gives. No test can distinguish the two "
        "programs, because they are the same program.\n"
        "        The finding is not 'this is untested' but 'the tripwire is "
        "one layer DOWN from where the record puts it'. CLAUDE.md doctrine "
        "25 says the both-empty case was 'registered as the tripwire and "
        "checked first', which reads as though the band implements it; the "
        "line that actually implements it is in `cluster_sim`, and THAT is "
        "protected -- mutation M11 turns `cluster_sim([], [])` into 0.0 and "
        "is caught. So the property has a detector and the duplicate does "
        "not need one. The clause should stay: it documents the predicate at "
        "the place a reader looks for it, and it would become load-bearing "
        "again the moment `cluster_sim` changed -- at which point M11 fails "
        "and M4 stops being equivalent."),
}

# THE PREMISED ENTRIES, AND WHAT THE PREMISE BUYS (M-275, 2026-09-11). An
# allowlist entry is an argument, and M4's has a premise the sweep checks by
# ANOTHER mutation: M4 is equivalent BECAUSE `cluster_sim` returns 1.0 for
# two empty clusters, and M11 mutates exactly that line and is caught. An
# entry that names its premise here earns one thing: when its declared
# subset misses, the run does NOT escalate to the full green suite. The
# escalation exists to check a FINDING against everything before it is
# reported, and an equivalent mutant's survival is not a finding -- the full
# pass could only repeat what the entry says, and it costs a second
# whole-tree baseline in whichever shard holds the entry: MEASURED 7,412 s of
# mutation-4's 13,300 s on production-qualification run 34509181078 (its
# six sibling mutations cost ~300 s together), and the kill at 14,400 s on
# run 34534436649 where the baseline alone took 8,348 s. A catch in the
# subset still counts, still marks the entry dead below, and still fails the
# sweep; the premise check below still runs in whichever shard holds the
# premise mutation. An entry WITHOUT a premise here escalates exactly as
# before -- the shortcut is earned by the argument, never by the listing.
ALLOWLIST_PREMISE = {
    "M4": "M11",
}

#: BACKLOG 1.1's acceptance triple: the mutation that survived, and the two
#: controls that were caught on the same day. The controls are here so that a
#: run in which everything passes is distinguishable from a run in which the
#: runner is misconfigured and nothing is really being tested.
CORE = ("M1", "M5", "M9")

# ---------------------------------------------------------------------------
# THE SIZE OF THE INVENTORY, PINNED -- AND WHAT IT DOES AND DOES NOT CATCH.
#
# This pin was proposed 2026-08-14 on the premise that "a test pinning 57 would
# have gone red the moment QS3's anchor drifted". IT WOULD NOT HAVE, and saying
# so is the point of writing the numbers down beside the reason. When a sibling
# lot folded `Mandate.returns_check`'s `if r.verbatim is not True: continue`
# into a comprehension, `MUTATIONS` still held 57 entries -- QS3 was still
# declared, still carried its rationale, and had simply stopped matching any
# text. `len(MUTATIONS)` did not move by one. What moved was the number that
# APPLY, and `test_every_mutation_still_applies` below already asserts that,
# names the mutation and names the file.
#
# So this pin is a SECOND tripwire for a DIFFERENT failure, and the failure is
# the one the repair instructions warn about in every place they appear: a
# stale anchor closed by DELETING the mutation. That is the one repair this
# instrument cannot survive -- a hole closed by removing the probe that found
# it -- and until now the only guard against it was `len(muts) >= 12` against
# an inventory of 57. Forty-five of the fifty-seven could have been deleted,
# including every mutation in `quality/`, and every check in this file passed:
# the layer check needs one mutation per layer, `MUST_MUTATE` needs one per
# file, and both are satisfied by a skeleton. A floor set to a third of the
# distance to the target is not a pin, it is permission.
#
# PER SERIES, not one total, because the two series erode differently. The 33
# `M*` are the 2026-08-11 band/comparator set in `lyric_harness.py` and
# `battery.py`; the ~~24~~ ~~25~~ 26 `Q*` are the quality layer, added 2026-08-13 to close
# doctrine 94's gap, and they are the ones sitting in files five sibling lots
# edit hourly. One total would let the Q block shrink while the M block grew.
#
# A NUMBER THAT MOVES ON PURPOSE. Adding a mutation is progress and retiring
# one with a reason is legitimate; both are supposed to edit this line in the
# same commit that edits the list. That is the entire mechanism -- the
# deliberate repair touches two files, the silent one touches one.
#
# AND THE MECHANISM WORKED, ON THE SITTING THAT WROTE IT. `QR7` was added to
# `quality/mutate.py` on 2026-08-21 and this line was NOT moved in that commit,
# so CI's `test_mutation.py --static` step went red and stayed red across two
# commits saying `declared 58, pinned 57`. That is exactly the report it is
# built to make: the list grew and the pin did not, and no other check in the
# repository would have said so. Moved here on 2026-08-21 with the reason
# attached, which is the half of the ritual the adding commit skipped.
#
# `Q` 24 -> 25 is QR7: it spans BOTH of `revise.py`'s redundant fan-out
# guards -- the per-line `seen` set and `dict.fromkeys` over `f.locations` --
# so removing either alone leaves the other covering it, and only a mutation
# that removes both proves the pair is load-bearing. Caught by
# `test_revise.py` in a bounded 634s subset run.
#
# `Q` 25 -> 26 is QR8 (2026-09-24, `MISSING.md` M-310): the evidence gate on
# tier 2 of the modal ban deleted, so the head refills from global
# frequency. Added in the same commit as this line, which is the ritual.
#
# `M` 33 -> 32 is M21's retirement (2026-12-08): it planted in `battery.py`,
# which was deleted with the sonnet battery. Moved in the same commit.
#
# `M` 32 -> 31 is M28's retirement (2026-12-10): it planted against the
# `cliche_pair` flag, removed with `lyric_harness.CLICHE_PAIRS` by the
# owner's ruling. Moved in the same commit.
#
# `Q` 26 -> 25 is QF1's retirement (2026-12-12): it planted in `floor.py`'s
# `sev()`, which has had no caller since #1063 removed the two flags that
# used it, so nothing could catch it and its shard ran out of its budget in
# every Production qualification from 2026-12-09. Moved in the same commit.
DECLARED_TOTAL = 56
DECLARED_BY_SERIES = {"M": 31, "Q": 25}

#: The layer vocabulary is CLAUDE.md's own triage rule, and a mutation runner
#: that only mutates the layer its author was thinking about measures that
#: author, not the suite.
LAYERS = {"ingestion", "projection", "anchor", "comparator", "band",
          "structure", "value"}

#: THE LAYER CHECK ABOVE PASSED FOR MONTHS WHILE COVERAGE WAS 2 FILES OF 64.
#: Every mutation lived in `lyric_harness.py` or `battery.py`, so all seven
#: layers were "covered" and the entire `quality/` tree -- the slop floor, the
#: revision loop's gate, mandate semantics, the bar grid -- had never had a
#: planted defect run at it. A coverage check keyed on LAYER cannot see a
#: coverage gap keyed on FILE, and doctrine 94's whole subject is the rule
#: nobody thought to point an instrument at. These are the modules that carry
#: shipped DECISIONS rather than reports, and each must be mutated by name.
MUST_MUTATE = {
    "lyric_harness.py",
    os.path.join("quality", "floor.py"),
    os.path.join("quality", "revise.py"),
    os.path.join("quality", "schemes.py"),
    os.path.join("quality", "grid.py"),
    os.path.join("quality", "fit.py"),
}

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


# ---------------------------------------------------------------------------
# Static and bounded runner checks — no mutation sweep
# ---------------------------------------------------------------------------

def contextlib_silence():
    """Swallow stdout inside a `with` -- `baseline()` narrates, and section
    3h's own lines are the ones a reader should see."""
    import contextlib
    import io
    return contextlib.redirect_stdout(io.StringIO())


def test_the_mutation_list_is_well_formed():
    print("\n1. the mutation list itself")
    muts = mutate.MUTATIONS
    names = [m.name for m in muts]
    check("names are unique", len(set(names)) == len(names))
    # See DECLARED_TOTAL above for what this catches (a mutation DELETED) and
    # what it does not (an anchor that DRIFTED -- section 2 owns that).
    series = {k: sum(1 for m in muts if m.name.startswith(k))
              for k in DECLARED_BY_SERIES}
    check(f"the declared inventory is exactly {DECLARED_TOTAL} mutations "
          f"({len(muts)})",
          len(muts) == DECLARED_TOTAL,
          f"declared {len(muts)}, pinned {DECLARED_TOTAL}. If you ADDED a "
          f"mutation or RETIRED one with a reason, move DECLARED_TOTAL in the "
          f"same commit. If you did neither, a mutation has gone missing and "
          f"the fix is to restore it: an anchor closed by deleting its "
          f"mutation is a hole closed by removing the probe that found it.")
    check(f"...and by series: M {DECLARED_BY_SERIES['M']}, "
          f"Q {DECLARED_BY_SERIES['Q']}",
          series == DECLARED_BY_SERIES,
          f"declared {series}, pinned {DECLARED_BY_SERIES}. The Q series is "
          f"the quality layer (doctrine 94's gap, closed 2026-08-13) and it "
          f"lives in files sibling lots edit hourly; one combined total would "
          f"let it shrink while the M series grew."
          if series != DECLARED_BY_SERIES else
          "named neither M* nor Q*: %s"
          % (sorted(m.name for m in muts
                    if m.name[0] not in DECLARED_BY_SERIES) or "none"))
    covered = {m.layer for m in muts}
    check("every layer of CLAUDE.md's triage rule is mutated",
          covered == LAYERS,
          f"covered {sorted(covered)}; missing {sorted(LAYERS - covered)}; "
          f"unknown {sorted(covered - LAYERS)}")
    for layer in sorted(LAYERS):
        n = sum(1 for m in muts if m.layer == layer)
        check(f"  {layer}: {n} mutation(s)", n >= 1)
    check("every mutation carries a rationale of real length",
          all(len(m.rationale) > 80 for m in muts),
          "a planted defect with no stated reason is a puzzle, not a test")

    # The FILE check the layer check above could not make. See MUST_MUTATE.
    files = {m.file for m in muts}
    unmutated = sorted(MUST_MUTATE - files)
    check("every decision-carrying module is mutated by name",
          not unmutated,
          f"never mutated: {unmutated}. A module whose tests have never been "
          f"run against a planted defect is a module whose tests have no "
          f"measured sensitivity (doctrine 94)."
          if unmutated else
          f"{len(files)} file(s) mutated: {sorted(files)}")

    # Recursion guards. This file drives the runner; the runner must not run
    # this file. Two independent guards because one of them is a list.
    rel = os.path.join("quality", "test_mutation.py")
    check("the runner excludes this file from its test inventory",
          rel in mutate.EXCLUDE_TESTS and rel not in mutate.discover_tests())
    check("...and this file also refuses to run inside the runner",
          os.environ.get("LYRIC_MUTATE_ACTIVE") is None,
          "belt and braces: the environment guard fires even if the list "
          "above is edited")

    # Declared subsets must name real files, or the subset silently shrinks to
    # nothing and every mutation 'survives its subset' and escalates.
    tests = set(mutate.discover_tests())
    for m in muts:
        missing = [t for t in m.subset if t not in tests]
        check(f"{m.name}'s declared subset names existing tests",
              not missing, f"missing {missing}")


def test_every_mutation_still_applies():
    """The tripwire that fires on a drifted anchor, and the SECOND one.

    `quality/mutate.py --dry-run` asks this same question of the same predicate
    and exits non-zero on it. This is the independent carrier, in a different
    file: `--dry-run`'s answer reaches the record through
    `quality/counters.py`'s `mutations declared` row, and that row can be
    silenced by `counters.py --write`, which commits the refusal and exits 0.
    An assertion cannot be cleared by writing a file, so the two are not
    redundant -- they fail in different places and only one of them has a
    remedy that makes it stop asking.

    `mutate.survey_anchors` is the shared predicate rather than a fourth
    private copy of `src.count(old) != 1`; the three copies that existed before
    2026-08-14 had already begun to differ in what they reported.
    """
    print("\n2. every mutation still applies cleanly (STALE != SURVIVED)")
    bad = mutate.survey_anchors(mutate.MUTATIONS)
    check(f"all {len(mutate.MUTATIONS)} anchors name exactly one site in the "
          f"file they target",
          not bad,
          "; ".join(f"{n} [{k}] in {f}: {why}" for n, k, f, why in bad)
          if bad else
          "a drifted anchor is a finding about this LIST, not a hole in the "
          "suite. Re-anchor it, or retire the mutation WITH A REASON -- do "
          "not delete it silently, because the mutation is the only record "
          "that the defect was ever detectable.")


def test_M1_is_declared_verbatim():
    print("\n3. M1 is the head/tail alignment revert, verbatim")
    m = next((x for x in mutate.MUTATIONS if x.name == "M1"), None)
    check("M1 exists", m is not None)
    if not m:
        return
    check("M1 reverts the TAIL slice to a HEAD slice",
          "[-n:]" in m.old and "[:n]" in m.new and m.layer == "band",
          f"{m.old.strip()}  ->  {m.new.strip()}")
    check("M1 targets the shipped comparator",
          m.file == "lyric_harness.py")


def test_the_premised_allowlist_withholds_escalation_and_nothing_else():
    """3g. THE SECOND BASELINE (M-275). A mutation whose declared subset
    misses it escalates to the full green suite, and for an allowlisted
    EQUIVALENT mutant that is a whole-tree baseline paid again for an answer
    the allowlist already gives. `ALLOWLIST_PREMISE` names the entries that
    carry a premise the sweep checks by another mutation, and only they are
    run subset-only. Pinned here in microseconds, over `plan_for` (pure), so
    the rule is never reasoned about instead of exercised (doctrine 48).
    """
    print("\n3g. the premised allowlist withholds escalation, and nothing else")
    names = {m.name for m in mutate.MUTATIONS}
    check("every premised entry is an allowlist entry -- the shortcut is "
          "earned by the argument, never by the listing",
          set(ALLOWLIST_PREMISE) <= set(ALLOWLIST),
          str(set(ALLOWLIST_PREMISE) - set(ALLOWLIST)))
    check("every premise names a declared mutation, distinct from its entry",
          all(p in names and p != e for e, p in ALLOWLIST_PREMISE.items()),
          str(ALLOWLIST_PREMISE))
    m4 = next(m for m in mutate.MUTATIONS if m.name == "M4")
    green = list(dict.fromkeys(m4.subset)) + ["quality/test_zzz_other.py",
                                                "quality/test_zzz_more.py"]
    withheld = mutate.plan_for(m4, green, "subset", escalate=False)
    offered = mutate.plan_for(m4, green, "subset", escalate=True)
    check("escalate=False runs the declared subset and NOTHING after it",
          [l for l, _ in withheld] == ["subset"]
          and withheld[0][1] == list(dict.fromkeys(m4.subset)), str(withheld))
    check("escalate=True runs the subset and then the REST of the green suite",
          [l for l, _ in offered] == ["subset", "escalated-full"]
          and offered[1][1] == ["quality/test_zzz_other.py",
                                "quality/test_zzz_more.py"], str(offered))
    check("full mode is one batch either way -- the flag has no purchase there",
          mutate.plan_for(m4, green, "full", escalate=False)
          == mutate.plan_for(m4, green, "full", escalate=True)
          == [("full", green)])
    check("a subset that the baseline dropped is not on the plan under either flag",
          mutate.plan_for(m4, ["quality/test_zzz_other.py"], "subset",
                          escalate=False) == [("subset", [])])
    # The population, so the section says how many entries take the shortcut
    # rather than only that the shortcut exists (doctrine 20).
    print(f"      {len(ALLOWLIST_PREMISE)} premised entr"
          f"{'y' if len(ALLOWLIST_PREMISE) == 1 else 'ies'} of "
          f"{len(ALLOWLIST)} allowlisted run subset-only: "
          + ", ".join(f"{e} (premise {p})" for e, p in ALLOWLIST_PREMISE.items()))


def test_the_baseline_is_the_declared_suites_and_the_cache_is_a_ledger():
    """3h. THE WHOLE-TREE BASELINE IS NOT PAID UP FRONT (M-276). Pinned over
    `needed_tests` (pure) and over `baseline`'s cache with the test runner
    stubbed, so the two rules that take 8,506 s out of a 9,288 s shard are
    exercised in milliseconds and never merely reasoned about (doctrine 48):
    a sweep baselines the union of its mutations' declared subsets and
    nothing else; a cache file holds what has been measured and a later
    call runs only what it does not hold.
    """
    import json
    import tempfile
    from unittest.mock import patch
    print("\n3h. the baseline is the declared suites; the cache is a ledger")
    tests = mutate.discover_tests()
    muts = list(mutate.MUTATIONS)
    needed = mutate.needed_tests(muts, tests, "subset")
    declared = set().union(*(m.subset for m in muts))
    check("subset mode needs exactly the union of the declared subsets, in "
          "inventory order",
          needed == [t for t in tests if t in declared], str(needed))
    check("that union is a fraction of the inventory -- the saving is real",
          0 < len(needed) < len(tests) // 2,
          f"{len(needed)} of {len(tests)}")
    check("full mode needs the whole inventory",
          mutate.needed_tests(muts, tests, "full") == list(tests))
    # Every shard deal, so the claim covers the run the workflow makes.
    names = [m.name for m in muts]
    by_name = {m.name: m for m in muts}
    n = 16  # the workflow's K (scripts/production_qualification.py, M-282)
    worst = max(len(mutate.needed_tests([by_name[x] for x in names[i::n]],
                                        tests, "subset")) for i in range(n))
    check(f"no shard of {n} needs more than a quarter of the inventory up front",
          worst * 4 <= len(tests), f"largest shard needs {worst} of {len(tests)}")
    print(f"      whole sweep needs {len(needed)} of {len(tests)}; the largest "
          f"of {n} shards needs {worst}")

    # The ledger. `run_test` and the shadow build are stubbed; what is under
    # test is which files a call RUNS and what the file holds afterwards.
    ran = []
    def fake_run_test(tree, rel_path, timeout=None):
        ran.append(rel_path)
        return ("PASS", 0.0, "")
    with tempfile.TemporaryDirectory() as d, \
            patch.object(mutate, "run_test", fake_run_test), \
            patch.object(mutate, "build_shadow", lambda base: d), \
            patch.object(mutate, "shadow_root", lambda tree: os.path.join(d, "none")), \
            patch.object(mutate, "source_fingerprint", lambda: "fp-static"), \
            contextlib_silence():
        cache = os.path.join(d, "baseline.json")
        first = mutate.baseline(["a.py", "b.py"], 1, cache)
        ran_first = list(ran); ran.clear()
        second = mutate.baseline(["b.py", "c.py"], 1, cache)
        ran_second = list(ran); ran.clear()
        third = mutate.baseline(["a.py", "c.py"], 1, cache)
        ran_third = list(ran); ran.clear()
        held = json.load(open(cache))["results"]
        forced = mutate.baseline(["a.py"], 1, cache, force=True)
        ran_forced = list(ran); ran.clear()
        held_after_force = json.load(open(cache))["results"]
    check("a cold call runs what it is asked for",
          sorted(ran_first) == ["a.py", "b.py"] and set(first) == {"a.py", "b.py"},
          str(ran_first))
    check("a later call runs ONLY what the ledger does not hold",
          ran_second == ["c.py"] and set(second) == {"b.py", "c.py"},
          str(ran_second))
    check("a call the ledger covers runs nothing and answers over exactly "
          "what was asked", ran_third == [] and set(third) == {"a.py", "c.py"},
          str(ran_third))
    check("the ledger holds everything measured so far",
          set(held) == {"a.py", "b.py", "c.py"}, str(sorted(held)))
    check("force discards the ledger and re-measures -- a rebaseline is a "
          "rebaseline", ran_forced == ["a.py"] and set(held_after_force) == {"a.py"},
          f"{ran_forced} {sorted(held_after_force)}")


def test_baseline_reporting_and_confirmed_health():
    """M-30: run real children, including both timeout/failed-check transitions.

    The short bound belongs only to these sleeping controls. Production
    limits are untouched. The same cached receipt must keep the exclusions
    visible without running a child again.
    """
    import contextlib
    import io
    import json
    import tempfile
    from pathlib import Path
    from unittest.mock import patch
    print("\n3i. M-30 baseline scope, exclusions and confirmation receipts")
    with tempfile.TemporaryDirectory() as d:
        scripts = {
            "pass.py": "print('passed')\n",
            "fail.py": "print('1 FAILING: real check'); raise SystemExit(1)\n",
            "error.py": "raise RuntimeError('crashed control')\n",
            "timeout.py": "import time; time.sleep(5)\n",
        }
        for kind, body in (("fail", "self.assertEqual(1, 2)"),
                           ("error", "raise ValueError('unittest error')")):
            scripts[f"unittest_{kind}.py"] = (
                "import unittest\nclass Control(unittest.TestCase):\n"
                f" def test_{kind}(self): {body}\n"
                "unittest.main()\n")
        scripts["unittest_mixed.py"] = (
            "import unittest\nclass Control(unittest.TestCase):\n"
            " def test_fail(self): self.fail('failed check')\n"
            " def test_error(self): raise ValueError('test error')\n"
            "unittest.main()\n")
        counter = ("from pathlib import Path\nimport time\n"
                   "p = Path(__file__).with_suffix('.count')\n"
                   "n = int(p.read_text()) if p.exists() else 0\n"
                   "p.write_text(str(n + 1))\n")
        scripts["timeout_then_fail.py"] = counter + (
            "if n == 0: time.sleep(5)\n"
            "import sys\nprint('incidental stderr', file=sys.stderr)\n"
            "print('1 FAILING: confirmed check'); raise SystemExit(1)\n")
        scripts["fail_then_timeout.py"] = counter + (
            "if n > 0: time.sleep(5)\n"
            "print('1 FAILING: initial check'); raise SystemExit(1)\n")
        for name, src in scripts.items():
            Path(d, name).write_text(src)
        cache = str(Path(d, "baseline.json"))
        cold, warm, final = io.StringIO(), io.StringIO(), io.StringIO()
        with patch.object(mutate, "build_shadow", return_value=d), \
                patch.object(mutate, "shadow_root", return_value=str(Path(d, "none"))), \
                patch.object(mutate, "source_fingerprint", return_value="m30-control"), \
                patch.object(mutate, "SUITE_TIMEOUT", {}):
            with contextlib.redirect_stdout(cold):
                rows = mutate.baseline(list(scripts), 1, cache, timeout=0.5)
            with patch.object(mutate, "run_test", side_effect=AssertionError("cached child")), \
                    contextlib.redirect_stdout(warm):
                cached = mutate.baseline(list(scripts), 1, cache, timeout=0.5)
            with contextlib.redirect_stdout(final):
                mutate.report([], cached, 0, "subset", inventory=13)
        check("M-30: isolated health replaces the initial status in both directions",
              {t: r["status"] for t, r in rows.items()} == {
                  "pass.py": "PASS", "fail.py": "FAIL", "error.py": "ERROR",
                  "unittest_fail.py": "FAIL", "unittest_error.py": "ERROR",
                  "unittest_mixed.py": "ERROR",
                  "timeout.py": "TIMEOUT", "timeout_then_fail.py": "FAIL",
                  "fail_then_timeout.py": "TIMEOUT"})
        check("M-30: a confirmed check reports its roll-up, not incidental stderr",
              rows["timeout_then_fail.py"]["detail"] == "1 FAILING: confirmed check")
        check("M-30: unittest assertion tracebacks are failed checks, errors stay errors",
              rows["unittest_fail.py"]["status"] == "FAIL"
              and "FAIL: test_fail" in rows["unittest_fail.py"]["detail"]
              and rows["unittest_error.py"]["status"] == "ERROR"
              and "ERROR: test_error" in rows["unittest_error.py"]["detail"]
              and rows["unittest_mixed.py"]["status"] == "ERROR"
              and "failures=1, errors=1" in rows["unittest_mixed.py"]["detail"])
        check("M-30: every initial and isolated attempt retains its status and cost",
              [a["status"] for a in rows["timeout_then_fail.py"].get("attempts", [])]
              == ["TIMEOUT", "FAIL"]
              and [a["status"] for a in rows["fail_then_timeout.py"].get("attempts", [])]
              == ["FAIL", "TIMEOUT", "TIMEOUT", "TIMEOUT"]
              and all(a["seconds"] >= 0 for r in rows.values() for a in r.get("attempts", []))
              and all(r.get("bound_seconds") == 0.5 for r in rows.values()))
        check("M-30: cache preserves the complete receipt and runs no child",
              cached == rows == json.loads(Path(cache).read_text())["results"])
        for label, output in (("cold", cold), ("cached", warm), ("final", final)):
            out = output.getvalue()
            check(f"M-30: {label} report separates failed checks, crashes and timeouts",
                  "1 PASS, 3 FAIL, 3 ERROR, 2 TIMEOUT" in out
                  and "EXCLUDED FAIL: 3 already-red checks" in out
                  and "EXCLUDED ERROR: 3 crashed" in out
                  and "EXCLUDED TIMEOUT: 2 UNRUNNABLE" in out)
        check("M-30: unmeasured suites are disclosed separately from exclusions",
              "NOT MEASURED: 4 test file(s)" in final.getvalue()
              and "the whole suite" not in final.getvalue())
        import runpy
        cli = io.StringIO()
        with patch.object(mutate, "baseline", return_value=rows), \
                patch.object(mutate, "discover_tests", return_value=list(rows)), \
                patch.object(mutate, "_scratch_base", return_value=d), \
                patch.object(mutate, "source_fingerprint", return_value="live-tree-changed"), \
                patch.object(sys, "argv", [__file__, "--baseline-only"]), \
                contextlib.redirect_stdout(cli):
            try:
                runpy.run_path(__file__, run_name="__main__")
            except SystemExit as e:
                rc = e.code
        check("M-30: baseline-only CLI keeps the exclusions and its memo-only scope",
              rc == 0 and "1 PASS, 3 FAIL, 3 ERROR, 2 TIMEOUT" in cli.getvalue()
              and "no mutation sweep was run" in cli.getvalue()
              and "fingerprint m30-control" in cli.getvalue()
              and "live-tree-changed" not in cli.getvalue())

    # A scheduler wait is not time spent running the suite. Use a controlled
    # clock rather than a machine-speed threshold, with the real run_test path.
    import subprocess
    from types import SimpleNamespace
    clock = [0.0]
    def acquire():
        clock[0] += 90
    def child(*args, **kwargs):
        clock[0] += 2
        return subprocess.CompletedProcess(args, 0, b"", b"")
    gate = SimpleNamespace(acquire_shared=acquire, release_shared=lambda: None)
    with patch.object(mutate, "GATE", gate), \
            patch.object(mutate.time, "time", side_effect=lambda: clock[0]), \
            patch.object(mutate.time, "monotonic", side_effect=lambda: clock[0]), \
            patch.object(mutate.subprocess, "run", side_effect=child):
        status, seconds, _ = mutate.run_test("unused", "test.py")
    check("M-30: reported execution cost excludes the runner's gate wait",
          status == "PASS" and seconds == 2, str(seconds))


def test_the_three_way_outcome():
    """3b. SURVIVED IS EARNED, NOT DEFAULTED (added 2026-08-22).

    `survived` was `not caught and not refused`, and `refused` can only hold a
    suite that RAN and then timed out. A suite the BASELINE dropped never runs,
    so it could never enter `refused` — and a mutation whose declared catcher
    was dropped came back SURVIVED, which this file's own report prints under
    the heading *"each one is a hole in the suite"*. A hole manufactured by a
    time bound.

    IT WAS LIVE, NOT HYPOTHETICAL, WHEN WRITTEN: `quality/test_capacity.py`
    ran in 430s against the then-420s default and WAS dropped from every
    baseline on this machine (M-30's own case; that suite carries a 1000s
    table entry now, and the 420 spelling itself is gone — M-178, the
    argparse default deferring to `mutate.DEFAULT_TIMEOUT`'s one
    definition). What kept it harmless is that 0 of the 58 mutations lose
    their WHOLE declared subset to that bound — escalation to the full green
    suite covers the other 7 — so nothing is misreported today, and the reason
    is escalation rather than luck. A staging that slows one more suite makes
    the population non-empty with nothing connecting the two facts.

    THE DECISION IS A PURE FUNCTION NOW so this section costs microseconds.
    It lived inside `run_mutation`, which forks the whole suite once per
    mutation — the only way to exercise the rule was an hour-long sweep, and a
    rule that expensive to test is one that gets reasoned about instead
    (doctrine 48, inside the module written to find exactly that).
    """
    print("\n3b. the three-way outcome — SURVIVED is earned, not defaulted")
    O = mutate.outcome
    check("caught: neither survived nor indeterminate",
          O({"t": "red"}, {}, []) == (False, False))
    check("nothing caught it and every declared catcher ANSWERED -> SURVIVED, "
          "which is the only shape that earns the word 'hole'",
          O({}, {}, []) == (True, False))
    check("a catcher that ran and timed out -> INDETERMINATE",
          O({}, {"q": "TIMEOUT"}, []) == (False, True))
    check("a catcher the BASELINE DROPPED -> INDETERMINATE, not a hole — the "
          "clause that was missing",
          O({}, {}, ["quality/test_capacity.py"]) == (False, True))
    check("both at once is still one verdict, not two",
          O({}, {"q": "TIMEOUT"}, ["quality/test_capacity.py"])
          == (False, True))
    check("a catch OUTRANKS both — a mutation that was detected is detected "
          "however noisy the run was",
          O({"t": "red"}, {"q": "TIMEOUT"}, ["quality/x.py"]) == (False, False))
    # AND THE EXCLUSIVITY, over every combination rather than the six above:
    # nothing may be both, and exactly one of the three must hold.
    bad = []
    for c in ({}, {"t": "red"}):
        for r in ({}, {"q": "TIMEOUT"}):
            for m in ([], ["quality/test_capacity.py"]):
                sv, ind = O(c, r, m)
                if sv and ind:
                    bad.append((bool(c), bool(r), bool(m)))
                if not (bool(c) or sv or ind):
                    bad.append(("none-of-three", bool(r), bool(m)))
    check("over all 8 combinations exactly one of caught/survived/"
          "indeterminate holds", not bad, str(bad))

    # THE POPULATION, MEASURED — so the section reports the risk's size
    # rather than only its shape (doctrine 20: a guard over an empty
    # population must say the population is empty).
    slow = "quality/test_capacity.py"
    touch = [m for m in mutate.MUTATIONS if m.subset and slow in m.subset]
    whole = [m for m in mutate.MUTATIONS
             if m.subset and set(m.subset) <= {slow}]
    print(f"          {len(touch)} mutation(s) declare {slow} in a subset; "
          f"{len(whole)} would lose their WHOLE subset to it")
    check("no mutation currently loses its whole declared subset to the "
          "slowest suite — recorded, because it is what makes the missing "
          "clause harmless TODAY rather than always",
          not whole, str([m.name for m in whole]))


def test_the_reported_cause_is_the_suites_own():
    """3c. A FAILING SUITE'S CAUSE IS ITS OWN VERDICT, NOT STRAY STDERR.

    `run_test` reported `stderr or stdout` as the tail, so ANY line a suite's
    subprocesses wrote to stderr became the stated reason it was red.
    MEASURED 2026-08-22 on this repo's own baseline: `verify_entries.py`'s
    best-effort `git rev-parse` probe did not redirect stderr, so outside a
    checkout every run of it printed `fatal: not a git repository` while
    exiting perfectly normally — and that line was reported as WHY
    `quality/test_verify_entries.py` had failed, sending a reader after a git
    problem that was not the failure. Both ends are fixed: the probe captures
    its stderr, and the tail prefers the suite's own `N FAILING:` roll-up.
    """
    print("\n3c. a failing suite's reported cause is its own verdict")
    import shutil
    import tempfile
    d = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(d, "quality"))
        probe = os.path.join(d, "quality", "test_zz_cause.py")
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("import sys\n"
                     "sys.stderr.write('fatal: a red herring\\n')\n"
                     "print('  FAIL  the real reason')\n"
                     "print('1 FAILING: the real reason')\n"
                     "sys.exit(1)\n")
        st, _dt, tail = mutate.run_test(d, "quality/test_zz_cause.py",
                                        timeout=60)
        check("a red suite is FAIL", st == "FAIL", st)
        check("its reported cause is its OWN roll-up, not the stray stderr",
              "the real reason" in tail and "red herring" not in tail, tail)

        # THE CONTROL: a suite that CRASHES prints no roll-up, and there
        # stderr IS the evidence — the fix must not blind the ERROR path.
        crash = os.path.join(d, "quality", "test_zz_crash.py")
        with open(crash, "w", encoding="utf-8") as fh:
            fh.write("import quality_module_that_is_not_there\n")
        st2, _d2, tail2 = mutate.run_test(d, "quality/test_zz_crash.py",
                                          timeout=60)
        check("a crash is still ERROR and still reports its traceback",
              st2 == "ERROR" and "ModuleNotFoundError" in tail2, tail2[:70])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def qualification_order(names):
    """Keep long QR suites away from other slow detectors."""
    names = list(names)
    # Runs 47280837642 and 47389710727: the slow baselines combine
    # revise/loop with mut_oracle, grid or song_function. Exchange those
    # mutations with quick mutations on shards that already cover most of
    # the same detectors. Each exchange preserves the partition size.
    # Run 47431911233 also put QT4's 286s grid baseline beside QR5.
    # Shard 3 already runs the grid and finished in 7m32s.
    #
    # M21 retired 2026-12-08 with `battery.py`. A mutation's shard is its
    # place in this list modulo the shard count, so the place M21 left would
    # move every mutation declared after it one shard over: QR1-QR8 would
    # slide off the split shards (7-14) and leave shard 14 with no revise
    # detector, which `qualification_parts` refuses. QT4, declared last,
    # takes M21's place and its exchange with M2; after QT4's own exchange
    # below, QF2 runs in shard 2 where M21 ran and every other mutation keeps
    # the shard it had.
    if "M20" in names and "QT4" in names:
        names.insert(names.index("M20") + 1, names.pop(names.index("QT4")))
    for expensive, cheap in (("QT4", "M2"), ("M22", "M3"), ("M23", "M5"),
                             ("M24", "M13"), ("QG4", "M4"), ("QT1", "M14"),
                             ("QT2", "M1"), ("QT3", "M6"), ("QT4", "QF2")):
        if expensive in names and cheap in names:
            i, j = names.index(expensive), names.index(cheap)
            names[i], names[j] = names[j], names[i]
    # M28 retired 2026-12-10 with `CLICHE_PAIRS`. The place it left (between
    # M27 and M29) would move every mutation after it one shard over, as
    # M21's did. The last mutation in this order (M6, after QT3's exchange)
    # takes M28's place, so M6 runs in the shard M28 ran in and every other
    # mutation keeps the shard it had.
    if ("M28" not in names and "M27" in names and "M29" in names
            and names.index("M29") == names.index("M27") + 1):
        last = names.pop()
        names.insert(names.index("M29"), last)
    # QF1 retired 2026-12-12 (`sev()` in `floor.py` has no caller left). In
    # this order it sat between M29 and QT4 (QT4 stands where QF2 was
    # declared, after their exchange). The place it left would move every
    # mutation after it one shard over, as M21's and M28's did. The last
    # mutation in this order (M1, after QT2's exchange) takes QF1's place, so
    # M1 runs in shard 2 where QF1 ran and every other mutation keeps the
    # shard it had.
    if ("QF1" not in names and "M29" in names and "QT4" in names
            and names.index("QT4") == names.index("M29") + 1
            and names[-1] == "M1"):
        names.insert(names.index("QT4"), names.pop())
    return names


def test_the_shards_partition_the_list():
    """3e. EVERY SHARD SET IS A PARTITION — nothing dropped, nothing twice.

    `--shard=I/N` exists so the nightly can pay the sweep in slices, and the
    whole value of that is the claim "shards 1..N together are the whole
    sweep". That claim is arithmetic, so it is CHECKED rather than asserted in
    a comment — and it is checked here, in the static half, so `record` proves
    it on every push for 0.0 s rather than only where the sweep runs.

    THE FAILURE THIS FORBIDS IS SILENT. A stride that dropped one mutation per
    round would leave that mutation unasked FOREVER while every night reported
    a clean shard, which is precisely the shape doctrine 20 names: a check
    that cannot run reading exactly like one that passed.
    """
    print("\n3e. the shard sets partition the declared list")
    names = [m.name for m in mutate.MUTATIONS]
    qualified = qualification_order(names)
    check("qualification's cost ordering retains every mutation exactly once",
          sorted(qualified) == sorted(names), str(len(qualified)))
    for n in range(1, len(names) + 1):
        union = []
        for i in range(1, n + 1):
            union.extend(names[i - 1::n])
        if sorted(union) != sorted(names):
            check(f"N={n}: shards 1..N are exactly the declared list",
                  False, f"{len(union)} member(s) against {len(names)}")
            return
    check(f"for EVERY N from 1 to {len(names)}, shards 1..N together are "
          f"exactly the {len(names)} declared mutation(s), each once — the "
          f"stride is swept, not spot-checked, so no N can be the one that "
          f"drops a member", True, f"N=1..{len(names)}")
    # AND THE SLICES ARE BALANCED BY COUNT, which is what makes the stride
    # worth preferring over contiguous chunking.
    #
    # ~~so a per-shard time bound means the same thing on every shard~~ —
    # STRUCK 2026-08-26, REFUTED BY CI. Equal COUNTS are not equal TIME, and
    # the two shards of the nightly's own N=2 measured **171m41s (shard 2/2,
    # run #909, exit 0)** against **>200m (shard 1/2, run #966, killed at the
    # bound)** on lists differing by at most one member. A mutation's cost is
    # the cost of the SUITES its detectors live in, and those run from
    # milliseconds to minutes, so the stride balances the cheap coordinate and
    # says nothing about the expensive one. The count claim is still worth
    # pinning; what is gone is the sentence that read a time guarantee off it.
    n = 4
    sizes = [len(names[i - 1::n]) for i in range(1, n + 1)]
    check(f"the round-robin stride balances BY COUNT: at N={n} the slice "
          f"sizes are {sizes}, max-min <= 1 — a claim about how many "
          f"mutations a shard asks, NOT about how long it takes (measured "
          f"171m41s against >200m on two equal-count shards)",
          max(sizes) - min(sizes) <= 1, str(sizes))


def _files_a_node_launch_loads(repo):
    """-> (launched, loaded): what the harness's `node` launches load.

    `launched` maps each JavaScript file a harness Python file both names
    and can launch (the Python file starts an argument list with `node`) to
    the harness files naming it. `loaded` maps every file such a script
    loads -- itself included -- to the launched script it is loaded for.

    A load is a relative path written out in the script's own text: a
    static or dynamic `import`, an `export ... from`, a `require(...)`, or
    a `new URL('<path>', ...)` read. Each loaded script is followed in turn.
    Only paths that exist at head are kept, so text that merely looks like
    a load asks for nothing. A dependency tree (`SKIP_NAMES`) is left out,
    as the shadow leaves it out.

    WHAT THIS CANNOT SEE: a path a script builds from pieces, a launch
    through a shell string, and a file Python itself opens. It also asks
    for more than is needed when a file is named beside a launch but only
    read as text. A red from it names the file and the script, so the
    answer is either a `SIBLING_RULES` entry or a narrower rule here.
    """
    import re
    launches = re.compile(r"""\[\s*["']node["']\s*,""")
    named = re.compile(r"""["'](?:[^"'\s]*/)?([^"'\s/]+\.m?js)["']""")
    loads = re.compile(
        r"""(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\s*\(\s*|"""
        r"""\bnew\s+URL\s*\(\s*)["'](\.{1,2}/[^"']+)["']""")
    scripts = (".js", ".mjs")
    # `.claude` is left out with the harness: locally it carries a working
    # area that is not part of the repository (see SIBLING_RULES).
    not_at_root = {mutate.HARNESS_DIRNAME, ".claude"}
    by_name = {}
    for directory, names, files in os.walk(repo):
        names[:] = sorted(n for n in names if n not in mutate.SKIP_NAMES
                          and not (directory == repo and n in not_at_root))
        for name in files:
            if name.endswith(scripts):
                by_name.setdefault(name, []).append(os.path.relpath(
                    os.path.join(directory, name), repo))
    launched = {}
    for directory, names, files in os.walk(mutate.ROOT):
        names[:] = sorted(n for n in names if n not in mutate.SKIP_NAMES)
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            path = os.path.join(directory, name)
            try:
                with open(path, encoding="utf-8") as stream:
                    text = stream.read()
            except (OSError, UnicodeDecodeError):
                continue
            if not launches.search(text):
                continue
            for match in named.finditer(text):
                for script in by_name.get(match.group(1), ()):
                    who = launched.setdefault(script, [])
                    rel = os.path.relpath(path, mutate.ROOT)
                    if rel not in who:
                        who.append(rel)
    loaded = {}
    queue = [(script, script) for script in sorted(launched)]
    while queue:
        path, origin = queue.pop()
        if path in loaded:
            continue
        loaded[path] = origin
        full = os.path.join(repo, path)
        if not (path.endswith(scripts) and os.path.isfile(full)):
            continue
        with open(full, encoding="utf-8", errors="replace") as stream:
            text = stream.read()
        for match in loads.finditer(text):
            target = os.path.normpath(
                os.path.join(os.path.dirname(path), match.group(1)))
            if (target.startswith("..")
                    or set(target.split(os.sep)) & mutate.SKIP_NAMES
                    or not os.path.exists(os.path.join(repo, target))):
                continue
            queue.append((target, origin))
    return launched, loaded


def test_the_shadow_reaches_what_the_suites_read():
    """3f. THE SHADOW HAS THE REPO'S SHAPE (`MISSING.md` M-176).

    The shadow was a copy of lyric-harness ALONE, and three suites were red at
    every mutation baseline for reaching what the real tree really has one
    directory up: `test_verbs.py` §24 opens `../.github/workflows/ci.yml`
    (FileNotFoundError -> ERROR), `test_render_form.py` §6 reads
    `../.claude/settings.json` and the hook script beside it (2 FAILING), and
    `verify_entries.py`'s live prose sweep resolves `mcp/lyric_tools.js`
    against the repo root (1 FAILING). A baseline red excludes its suite from
    every mutation, so the reach quietly cost the sweep three detectors a
    night — reported as suite failures when every one was a fact about the
    COPY. Measured 2026-08-30 on run #1165's own shard: all three red in the
    shadow, all three green at head, one cause.

    This drives the REAL `build_shadow` (0.2s, 24 MB measured) and runs the
    sub-second suites inside it; `test_verbs` is not run here (its own
    bound is 3000s) — the ci.yml existence check below is the coordinate its
    §24 reads.

    IT HAPPENED AGAIN, ONE DIRECTORY FURTHER OUT — 2026-09-18, and this
    check did not catch it because it was a LIST. `quality/test_shard.py`
    gained a qualification-table cross-check on 2026-09-10 (M-266) that
    reaches `<repo>/scripts` twice: `import production_qualification`
    through the import path, and `node ... './scripts/verify_qualification
    .mjs'` with cwd at the repo root. `scripts` was not in `SIBLING_RULES`,
    so the suite was ERROR in every mutation baseline for eight days while
    reading PASS at head — and it is the suite whose §6 pins the duplicate-
    run contract. Found by M-30's full 107-suite census, not by review.

    M-176's fix repaired the instance and left the CLASS open: the tuple
    below records the paths three suites read in August, so a fourth reach
    added in September was invisible to it. That is the sentence this
    repository keeps writing about its own censuses — a list that is short
    looks exactly like a list that is complete.

    A DERIVED REPLACEMENT WAS TRIED AND REFUSED, and the measurement is the
    reason rather than the taste. Grepping the suites for quoted or
    slash-delimited repo-root directory names returns
    `.claude .git .github assets data node_modules scripts` — it invents
    four (`data/` and `assets/` are HARNESS-internal names that collide with
    repo-root ones, `.git` and `node_modules` are incidental) and, worse,
    it MISSES `mcp`, whose reach lives in `verify_entries.py` rather than in
    any `test_*.py`. A false negative here drops a detector silently, which
    is the failure direction this whole section exists to stop, so the
    derivation is not shipped. The list stays declared, and what is added
    instead is EXECUTION: `test_shard.py` now RUNS inside the shadow, where
    an import and a subprocess are exercised rather than asserted about.
    THE CLASS REMAINS OPEN and `MISSING.md` M-30 says so.

    A THIRD TIME, 2026-11-27, AND THIS ONE STOPPED A RELEASE. The harness
    resolves a catalog form by launching `node scripts/song_forms.mjs`,
    which imports from `<repo>/src` and reads `<repo>/data/song-forms.json`.
    Neither directory was in the shadow, so every suite that touches a
    catalog form was red at the mutation baseline while reading PASS at
    head. On 2026-11-27 `test_grid.py` gained such a check. Of the two
    suites QG1 declares it is the one that catches QG1, so QG1 escalated to
    the whole tree and its shard ran out of its 7,200 s budget in
    production qualification (measured on the hosted runner: 121 min,
    against 9.9 min on the last passing run). `test_sound_inventory.py`
    and `test_taxonomy.py` open a file in the same two directories
    themselves and were red in the shadow for it.

    Three things are added. The two files those suites open join the
    declared list. `test_meter_honesty.py` RUNS inside the shadow: of the
    suites timed there it is the cheapest that resolves a catalog form
    (6.6 s, measured), and it is red with either directory missing. And
    one kind of reach is now DERIVED, because it can be read off the
    source without the earlier attempt's fault:
    `_files_a_node_launch_loads` follows what each script the harness
    launches loads, and every such file must be in the shadow. Measured on
    2026-11-27: 4 launched scripts load 21 files; 17 of them are absent
    without the two directories, 16 without `src` alone and 1 without
    `data` alone. What it cannot see is in its own docstring, and for
    those reaches the class is still open.
    """
    print("\n3f. the shadow reaches what the suites read (M-176)")
    import shutil
    import subprocess
    base = mutate._scratch_base()
    tree = mutate.build_shadow(base)
    try:
        reaches = ("../.github/workflows/ci.yml", "../.claude/settings.json",
                   "../.claude/render_form_hook.sh", "../mcp/lyric_tools.js",
                   "../mcp/test.mjs",
                   # scripts/ joined 2026-09-18 -- see SIBLING_RULES. Both
                   # halves of `test_shard.py`'s qualification cross-check
                   # are named, because it reads one through Python's import
                   # path and the other through a node subprocess, and only
                   # the first raised.
                   "../scripts/production_qualification.py",
                   "../scripts/verify_qualification.mjs",
                   # src/ and data/ joined 2026-11-27 -- see SIBLING_RULES.
                   # `test_sound_inventory.py` opens the first and
                   # `test_taxonomy.py` the second.
                   "../src/pages/lyrics.js",
                   "../data/song-forms.json")
        missing = [r for r in reaches
                   if not os.path.exists(os.path.normpath(
                       os.path.join(tree, r)))]
        check("every repo-root path the reaching suites read resolves from "
              "the shadow harness dir", not missing,
              f"missing: {missing or 'none'} of {len(reaches)}")
        hook = os.path.normpath(
            os.path.join(tree, "../.claude/render_form_hook.sh"))
        check("and the Stop hook keeps its executable bit through the mirror",
              os.path.exists(hook) and os.access(hook, os.X_OK), hook)
        lexical = subprocess.run([sys.executable, "-c", """
import lyric_harness as LH
from quality.release_assets import manifest, verify_asset
for asset in manifest(LH.HERE + '/data/runtime_assets.json')['assets']:
    if asset['base'] == 'root':
        verify_asset(asset['id'], root=LH.HERE)
LH.fetch_data(download=False)
print('every declared root asset verifies; lexical baseline staged offline')
"""], cwd=tree, capture_output=True, text=True, timeout=60)
        check("declared root assets stay regular and exact inside a real shadow",
              lexical.returncode == 0,
              (lexical.stdout + lexical.stderr).strip())
        probe = subprocess.run([sys.executable, "-c", """
from pathlib import Path
from quality.lyric_reader import ROOT, lyric_items, calibration_items
p = ROOT / 'corpus/song/eng_british_william_blake.txt'
assert p.resolve().is_relative_to(ROOT), 'corpus escaped the shadow'
raw = sum(t == 'The Garden Of Love' for t, _, _ in lyric_items(p))
selected = sum(t == 'The Garden Of Love' for t, _, _ in calibration_items(p))
assert (raw, selected) == (2, 1), (raw, selected)
print('source printings 2, declared work votes 1')
"""], cwd=tree, capture_output=True, text=True, timeout=60)
        check("M-30: a real shadow preserves corpus paths and declared edition votes",
              probe.returncode == 0, (probe.stdout + probe.stderr).strip())
        # RUNNING THE SUITE IS THE EVIDENCE; a path-existence assertion is
        # only a proxy for it. `test_shard.py` joined this list 2026-09-18:
        # its reach is resolved by an IMPORT and by a node subprocess with
        # cwd at the repo root, neither of which an os.path.exists above can
        # exercise. It costs 0.9s in the shadow.
        # `test_meter_honesty.py` joined 2026-11-27: its catalog check has
        # the harness launch node on `scripts/song_forms.mjs`, which loads
        # from `<repo>/src` and `<repo>/data`. It costs 6.6s in the shadow.
        for t in (os.path.join("quality", "test_render_form.py"),
                  os.path.join("quality", "test_verify_entries.py"),
                  os.path.join("quality", "test_shard.py"),
                  os.path.join("quality", "test_meter_honesty.py")):
            st, dt, tail = mutate.run_test(tree, t, timeout=600)
            check(f"{t} is GREEN inside the shadow, as at head",
                  st == "PASS", f"{st} in {dt}s: {tail[:120]}")
        # The wrapper is what cleanup takes: deleting only the harness copy
        # would strand the siblings for sweep_scratch to find an hour later.
        check("shadow_root names the disposable wrapper, one level up",
              mutate.shadow_root(tree) == os.path.dirname(tree) and
              os.path.basename(mutate.shadow_root(tree)).startswith("mutant-"),
              mutate.shadow_root(tree))
        # EVERY DECLARED SIBLING ARRIVES, so a rule that silently does
        # nothing cannot read as a rule that works -- the same argument the
        # comparator pin makes about a gate that always says HOLDS.
        repo = os.path.dirname(mutate.ROOT)
        declared = [n for n, _ in mutate.SIBLING_RULES
                    if os.path.isdir(os.path.join(repo, n))]
        absent = [n for n in declared
                  if not os.path.exists(
                      os.path.join(mutate.shadow_root(tree), n))]
        check("every SIBLING_RULES directory present at the repo root is "
              "present in the shadow", not absent,
              f"declared {declared}, absent {absent or 'none'}")
        # WHAT A LAUNCHED SCRIPT LOADS IS READ OFF THE SOURCE, so the next
        # script to import from an unmirrored directory fails here and not
        # in a release. The premise keeps an empty derivation from passing.
        launched, loaded = _files_a_node_launch_loads(repo)
        check("PREMISE: the harness's own node launch is among those "
              "derived, and it loads more than itself",
              any("lyric_harness.py" in who for who in launched.values())
              and len(loaded) > len(launched),
              f"{len(launched)} launched script(s) load {len(loaded)} "
              f"file(s): {sorted(launched)}")
        unmirrored = sorted(f for f in loaded if not os.path.exists(
            os.path.join(mutate.shadow_root(tree), f)))
        check("every file a node launch from the harness loads is in the "
              "shadow", not unmirrored,
              f"{len(unmirrored)} of {len(loaded)} absent: " + (", ".join(
                  f"{f} (loaded for {loaded[f]})" for f in unmirrored[:6])
                  + (" ..." if len(unmirrored) > 6 else "")
                  if unmirrored else "none"))
        # The copy policy must also isolate writes. A planted defect may write
        # its own input, but cannot poison the original or the frozen snapshot.
        import hashlib
        from pathlib import Path
        cmu = os.path.join(tree, "cmudict.dict")
        original = os.path.join(mutate.ROOT, "cmudict.dict")
        frozen = os.path.join(mutate._SNAPSHOT["path"],
                              mutate.HARNESS_DIRNAME, "cmudict.dict")
        expected = hashlib.sha256(Path(original).read_bytes()).hexdigest()
        regular = not os.path.islink(cmu) and not os.path.islink(frozen)
        if regular:
            with open(cmu, "ab") as stream:
                stream.write(b'\nshadow write isolation probe\n')
        check("a shadow asset write cannot change the source or next mutant",
              regular and all(hashlib.sha256(Path(path).read_bytes()).hexdigest() == expected
                  for path in (original, frozen)))
    finally:
        shutil.rmtree(mutate.shadow_root(tree), ignore_errors=True)


def test_the_bounds_are_declared_and_reachable():
    """3d. THE BOUND IS A PER-SUITE TABLE, AND IT MAY ONLY RAISE.

    One global 420s excluded the four most expensive suites in the repository
    and the summary called all four already-red (`MISSING.md` M-30). Raised
    2026-08-22 on measurement rather than by feel: `suite_sweep.py` timed the
    whole tree, the four outliers got bounds at ~2x their serial runtime, and
    the global default moved 420 -> 600 into the real gap between
    `test_revise.py` (309s) and `test_loop.py` (428s).

    A TABLE AND NOT ONE BIG NUMBER: raising the global ceiling to cover
    `test_verbs` would give a genuinely hung two-second suite half an hour to
    hang in, which is the one thing a bound exists to prevent.
    """
    print("\n3d. the bounds are declared per suite, and only ever raise")
    check("every SUITE_TIMEOUT key names a file that exists — a bound on a "
          "renamed suite is a declared coordinate pointing at nothing",
          all(os.path.exists(os.path.join(HERE, "..", k))
              for k in mutate.SUITE_TIMEOUT),
          str([k for k in mutate.SUITE_TIMEOUT
               if not os.path.exists(os.path.join(HERE, "..", k))]))
    check("every entry RAISES above the default, or it is doing nothing",
          all(v > mutate.DEFAULT_TIMEOUT
              for v in mutate.SUITE_TIMEOUT.values()),
          str({k: v for k, v in mutate.SUITE_TIMEOUT.items()
               if v <= mutate.DEFAULT_TIMEOUT}))
    # THE SEMANTICS, which are the part a caller has to be able to predict:
    # `--timeout N` means AT LEAST N FOR EVERYTHING, and a table nobody read
    # can never quietly lower it.
    slow = os.path.join("quality", "test_verbs.py")
    fast = os.path.join("quality", "test_band.py")
    check("a listed suite gets its own, larger bound",
          mutate.bound_for(slow) == mutate.SUITE_TIMEOUT[slow])
    check("an unlisted suite gets the default",
          mutate.bound_for(fast) == mutate.DEFAULT_TIMEOUT)
    check("`--timeout` raises the floor for an unlisted suite",
          mutate.bound_for(fast, 900) == 900)
    check("...and NEVER lowers a listed one below its declared bound",
          mutate.bound_for(slow, 100) == mutate.SUITE_TIMEOUT[slow],
          "%ds" % mutate.bound_for(slow, 100))
    check("a `--timeout` above every entry raises those too",
          mutate.bound_for(slow, 9000) == 9000)

    # AND THE TABLE MUST GO STALE LOUDLY. `suite_sweep` measures the tree; if
    # a suite outgrows its ceiling the mutation sweep silently drops it again,
    # which is the whole of M-30. This does not RE-TIME the tree — that costs
    # an hour — it pins that the suites measured over the default are
    # exactly the ones that carry an entry, so another outgrowing it is a
    # visible edit here rather than a silent exclusion there.
    #
    # AND THE TRIPWIRE FIRED (M-178): `test_plan` and `test_revise` joined
    # 2026-08-30, each measured 767s of CPU — run #1165's shard had reported
    # both UNRUNNABLE at 420s, every isolated re-run timing out too, so the
    # planner's and the loop's own regression suites were out of the sweep.
    # `test_revise` was the 309s example the 600 default was sized against;
    # it grew 2.5x under §40-45 and nothing re-asked the measurement until
    # the shard died over it.
    # ~~"test_discriminate"~~ left 2026-11-29 with its experiment.
    MEASURED_OVER_DEFAULT = {"test_verbs",
                             "test_capacity", "test_loop",
                             "test_plan", "test_revise"}
    listed = {os.path.basename(k)[:-3] for k in mutate.SUITE_TIMEOUT}
    check("the listed suites are exactly the ones measured above the default "
          "(four on 2026-08-22, two more on 2026-08-30) — another is an edit "
          "here, not a silent drop there",
          listed == MEASURED_OVER_DEFAULT, str(listed ^ MEASURED_OVER_DEFAULT))


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------

class SingleInstance:
    """Only one mutation sweep at a time, per scratch base.

    This file is named `test_*.py`, so `for f in quality/test_*.py` runs it,
    and every sibling session has such a loop. Each invocation forks a whole
    mutation sweep. Measured: two sibling invocations plus one audit put load
    average 14 on four cores and nothing finished. A second instance therefore
    stands down rather than piling on -- and it exits 0, because "another
    process is already asserting this" is not a failure of the assertion.

    The lock is a directory (atomic to create) carrying the holder's pid, and a
    stale one whose process is gone is reclaimed.
    """

    def __init__(self, base=None):
        # The lock is GLOBAL, not per scratch base. Measured: a sibling
        # session with MUTATE_SCRATCH unset gets its own base under /tmp, so a
        # per-base lock let two sweeps run against the same four cores while
        # each believed it was alone. What is being shared is the MACHINE.
        import tempfile
        self.path = os.path.join(tempfile.gettempdir(), "lyric-mutate.lock")
        self.held = False

    def __enter__(self):
        for _ in range(2):
            try:
                os.mkdir(self.path)
                with open(os.path.join(self.path, "pid"), "w") as fh:
                    fh.write(str(os.getpid()))
                self.held = True
                return self
            except FileExistsError:
                try:
                    pid = int(open(os.path.join(self.path, "pid")).read())
                    os.kill(pid, 0)          # holder alive -> stand down
                    return self
                except (OSError, ValueError):
                    import shutil as _sh      # stale: reclaim and retry once
                    _sh.rmtree(self.path, ignore_errors=True)
        return self

    def __exit__(self, *exc):
        if self.held:
            import shutil as _sh
            _sh.rmtree(self.path, ignore_errors=True)
        return False


REVISION_DETECTOR = "quality/test_revise.py"


def selected_mutations(only, detector_part=None):
    mutations = [m for m in mutate.MUTATIONS if not only or m.name in only]
    if detector_part is None:
        return mutations
    if detector_part not in ("revise", "other"):
        raise ValueError("Unknown qualification detector partition")
    result = []
    for mutation in mutations:
        subset = tuple(test for test in mutation.subset
                       if (test == REVISION_DETECTOR) == (detector_part == "revise"))
        if subset:
            result.append(replace(mutation, subset=subset))
    return result


def run_suite(mode, only, jobs, mutation_jobs, confirm_all, timeout=None,
              qualification=False, detector_part=None):
    base = mutate._scratch_base()
    mutate.sweep_scratch(base)
    muts = selected_mutations(set(only) if only else None, detector_part)
    tests = mutate.discover_tests()
    t0 = time.time()
    before = mutate.root_hashes()
    # THE BASELINE IS A PHASE AND IT IS BOUNDED TOO — ADDED 2026-08-26 AFTER
    # THE FIRST VERSION OF THIS DISCLOSURE MISSED THE CASE IT WAS WRITTEN FOR.
    # The `k of n` line below sits inside `as_completed`, so it says nothing
    # until the FIRST MUTATION RESOLVES. A kill that lands in the unmutated
    # baseline therefore produced a log with no bound at all — which is the
    # exact archaeology this disclosure exists to end, surviving in the one
    # phase nobody checked. MEASURED, not hypothesised: a local run killed at
    # 1500s cleared the static sections (98 checks) and died with its last
    # line `baseline: running 77 checks unmutated (...)`, carrying no elapsed
    # figure and no phase count.
    # So the phase ANNOUNCES ITSELF and then reports its own cost. Two lines,
    # both flushed: a truncated log now names WHICH PHASE it died in, and a
    # completed baseline hands the next person the baseline's share of the
    # shard budget, which is what sizing N actually turns on.
    # THE BASELINE IS THE DECLARED SUITES, NOT THE TREE (M-276). Every shard
    # of production-qualification run 34534436649 measured all 99 test files
    # unmutated before running its seven or eight mutations: 8,506 s of
    # shard 1's 9,288 s, against 782 s for the mutations themselves. A
    # mutation runs its declared subset first and escalates only when that
    # misses, so the sweep needs the union of the declared subsets up front
    # and nothing else; `LazyBaseline.full` measures the rest at the moment
    # a mutation escalates, once, however many ask. Over a clean sweep the
    # whole-tree baseline is never paid.
    needed = mutate.needed_tests(muts, tests, mode)
    if qualification:
        # Start the poles first. In run 47280837642 the baseline sent
        # these long suites to workers behind short alphabetic entries.
        # Unknown suites retain inventory order after the measured poles.
        slowest = ("loop", "revise", "audit_regressions", "mut_oracle", "grid")
        cost_rank = {f"quality/test_{name}.py": i for i, name in enumerate(slowest)}
        needed.sort(key=lambda test: cost_rank.get(test, len(slowest)))

    def detector_workers(suites):
        # Each revision detector starts two child processes. Let the pair
        # use the four CPUs before starting more detectors. On the exact
        # shard 11 baseline the same six tests took 605s at width 4 and 505s
        # at width 2 on a four-CPU host.
        if qualification and {"quality/test_loop.py", "quality/test_revise.py"}.issubset(suites):
            return min(jobs, 2)
        return jobs

    lazy = mutate.LazyBaseline(tests, detector_workers(needed),
                               os.path.join(base, "baseline.json"),
                               confirm_all=confirm_all, timeout=timeout)
    print(f"   ... phase 1 of 2: unmutated baseline over {len(needed)} of "
          f"{len(tests)} test file(s) -- the suites these {len(muts)} "
          f"mutation(s) declare; the other {len(tests) - len(needed)} only "
          f"if one escalates -- 0 of {len(muts)} mutation(s) started",
          flush=True)
    bl = lazy.ensure(needed)
    print(f"   ... phase 1 of 2 done ({time.time() - t0:.0f}s elapsed); "
          f"phase 2 is {len(muts)} mutation(s)", flush=True)
    green = [t for t, r in bl.items() if r["status"] == "PASS"]
    results = []
    import concurrent.futures as futures
    with futures.ThreadPoolExecutor(max_workers=mutation_jobs) as ex:
        fs = {ex.submit(mutate.run_mutation, m, green, detector_workers(m.subset), mode, base,
                        confirm_all, timeout,
                        detector_part is None and m.name not in ALLOWLIST_PREMISE,
                        lazy.full): m
              for m in muts}
        # A PROGRESS LINE, FLUSHED, SO A KILLED RUN STILL BOUNDS ITSELF.
        # `timeout Nm` leaves no verdict and no wall clock — the sweep banks
        # nothing, correctly (doctrine 20), but until 2026-08-26 it also SAID
        # nothing about how far it got, so the only way to learn that shard
        # 1/2 needed more than 200m was to read a sibling shard's runtime out
        # of a different CI run and subtract. Reconstructing a shard's size
        # from another shard's log is the archaeology this line ends.
        # ~~a truncated log now carries `k of n` and the elapsed seconds at
        # the kill~~ — STRUCK THE SAME DAY IT WAS WRITTEN, because it was
        # true of this LOOP and false of the RUN. This line cannot fire until
        # the first mutation RESOLVES, and the unmutated baseline runs first
        # and is the expensive phase: a local run killed at 1500s never
        # reached here at all, so the log it left carried no bound and the
        # sentence above described a disclosure the run had not made. The
        # baseline announces itself and reports its cost up in `run_suite`
        # now; between the two, every kill lands inside a phase that has
        # already named itself. The claim this comment may make is about the
        # MUTATION phase only.
        for f in futures.as_completed(fs):
            results.append(f.result())
            print(f"   ... {len(results)} of {len(muts)} mutation(s) resolved "
                  f"({time.time() - t0:.0f}s elapsed)", flush=True)
    order = {m.name: i for i, m in enumerate(muts)}
    results.sort(key=lambda r: order[r["name"]])
    elapsed = time.time() - t0
    bl = lazy.known()
    print(f"   ... phase 2 of 2 done ({elapsed:.0f}s elapsed); the baseline "
          f"covered {len(bl)} of {len(tests)} test file(s), "
          f"{lazy.escalations} escalation(s)", flush=True)
    survivors = mutate.report(results, bl, elapsed, mode,
                              inventory=len(tests))
    problems, changed, stale_now = mutate.verify_pristine(
        muts, before, mutate.root_hashes())
    if mutate._SNAPSHOT.get("path"):
        import shutil
        shutil.rmtree(mutate._SNAPSHOT["path"], ignore_errors=True)
        mutate._SNAPSHOT.pop("path", None)
    return results, bl, survivors, problems, changed, stale_now, elapsed


def test_the_run(mode, only, jobs, mutation_jobs, confirm_all, timeout=None,
                 qualification=False, component=None):
    measured = None
    evidence = os.environ.get("QUALIFICATION_DETECTOR_EVIDENCE")
    if (qualification and component and evidence and mode == "subset"
            and not confirm_all and timeout is None):
        from qualification_parts import _joined
        try:
            measured = _joined(component, evidence, only)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            print(f"Detector partitions require a complete local comparison: {error}", flush=True)
    if qualification and component:
        print(f"Qualification execution route: {'full' if measured is None else 'split'}", flush=True)
    if measured is None:
        measured = run_suite(mode, only, jobs, mutation_jobs, confirm_all,
                             timeout, qualification)
    results, bl, survivors, problems, changed, stale_now, elapsed = measured

    print(f"\n4. the verdict   ({elapsed:.1f}s wall clock, {mode} mode)")

    stale = [r["name"] for r in results if r.get("stale")] + stale_now
    check("no mutation is STALE", not stale,
          f"{stale} -- the code moved under the list. Fix the anchors; this "
          f"is not a hole in the suite.")

    indet = [r["name"] for r in results if r.get("indeterminate")]
    check("every mutation reached a conclusive verdict", not indet,
          f"INDETERMINATE: {indet}; rerun incomplete detectors before release")

    # ------------------------------------------------------------------
    # A SURVIVOR WHOSE OWN DETECTOR WAS EXCLUDED IS "CANNOT TELL", NOT "NO
    # DETECTOR EXISTS". Doctrines 20 and 28: inconclusive by construction is
    # not a null, and the report must distinguish "none" from "cannot tell".
    #
    # THIS FIRED FOR REAL ON 2026-08-14 and the report was wrong in the
    # dangerous direction. The `nightly` job installed numpy and scikit-learn
    # and not nltk, so nine test files went RED AT BASELINE there and green in
    # `suites` on the same commit. `baseline()` excluded the nine -- correctly;
    # a test that fails either way distinguishes nothing -- and the nine
    # included test_floor.py, test_revise.py and test_fit.py. The sweep then
    # reported 14 SURVIVED in floor.py, revise.py and fit.py: the three files
    # whose detectors had just been removed. Every one of the 14 is caught by
    # a test that exists. The verdict was an artifact of a missing pip install
    # wearing the costume of a coverage hole, and the failure text sent the
    # reader to "write a new assertion in quality/test_mut*.py" -- to write
    # tests that were already there and already worked.
    #
    # The mapping below is the repo's file-naming convention, quality/X.py ->
    # quality/test_X.py, and it is a DECLARED heuristic rather than a proof.
    # It is used only to move a survivor from "hole" to "cannot tell", never
    # the other way, so a wrong guess costs a demotion to inconclusive and
    # never a false clean bill. When the detector set is whole -- `red` empty,
    # which is every run this file was written against -- the partition is
    # empty and this assertion grades exactly as it did before.
    def _detector_of(path):
        d, b = os.path.split(path)
        return os.path.join(d, "test_" + b) if not b.startswith("test_") else path

    red = [t for t, r in bl.items() if r["status"] != "PASS"]
    _red = set(red)
    _file_of = {r["name"]: r["file"] for r in results}
    unexpected = [n for n in survivors if n not in ALLOWLIST]
    blocked = [n for n in unexpected
               if _detector_of(_file_of.get(n, "")) in _red]
    unexpected = [n for n in unexpected if n not in set(blocked)]
    if blocked:
        # Doctrine 79: three counts, reported apart and never summed. These are
        # neither caught nor holes, and rolling them into either number is the
        # error this block exists to stop.
        print(f"  NOTE  {len(blocked)} survivor(s) INCONCLUSIVE — the mutated "
              f"file's own detector was RED at baseline and excluded from the "
              f"detector set, so 'survived' here cannot be distinguished from "
              f"'nothing was asked': " + ", ".join(
                  f"{n} ({_file_of.get(n, '?')}, detector "
                  f"{_detector_of(_file_of.get(n, ''))} excluded)"
                  for n in blocked))
        print("        Fix the baseline first, then re-run. Until then this "
              "is a fact about the environment, not about the suite.")
    check("no survivor lost its baseline detector", not blocked, str(blocked))
    check("the surviving set is empty, or exactly the declared allowlist",
          not unexpected,
          # The FILE is named alongside the layer, because a hole is routed by
          # the module whose behaviour went undetected, not by the triage word.
          "SURVIVED and not allowlisted: " + ", ".join(
              f"{n} ({next(r['layer'] for r in results if r['name'] == n)} in "
              f"{next(r['file'] for r in results if r['name'] == n)})"
              for n in unexpected) +
          ". Each one is a defect this suite cannot detect. The fix is a new "
          "assertion in quality/test_mut*.py -- adding the name to ALLOWLIST "
          "is a decision to ship undetectable, and needs the sentence that "
          "says why." if unexpected else
          f"{sum(bool(r.get('caught_by')) and not r.get('stale') and not r.get('indeterminate') for r in results)} of {len(results)} "
          f"mutations caught; allowlist has {len(ALLOWLIST)} entr"
          f"{'y' if len(ALLOWLIST) == 1 else 'ies'}")

    dead = [n for n in ALLOWLIST if n not in survivors
            and any(r["name"] == n for r in results)]
    check("the allowlist has no dead entries", not dead,
          f"{dead} are allowlisted but ARE now caught. Remove them: an "
          f"allowlist that outlives its reason is a licence nobody re-read.")

    # An allowlist entry is an argument, and an argument has premises. M4 is
    # excused only because `cluster_sim` already returns 1.0 for two empty
    # clusters, which makes the band's duplicate clause unobservable. That
    # premise is itself a mutation -- M11 -- and if M11 ever stops being
    # caught, the property has NO detector anywhere and M4's excuse is void.
    # Generalised over ALLOWLIST_PREMISE (M-275): the premise is checked in
    # whichever run holds the premise mutation, which under a sharded deal
    # is not the run that holds the entry -- so the check keys on the
    # premise's presence, not the entry's.
    for entry, premise in ALLOWLIST_PREMISE.items():
        if entry not in ALLOWLIST:
            continue
        pr = next((r for r in results if r["name"] == premise), None)
        if pr is not None:
            check(f"{entry}'s allowlist premise still holds: {premise} is caught",
                  bool(pr.get("caught_by")) and not pr.get("indeterminate") and not pr.get("stale"),
                  f"{entry} is excused as an equivalent mutant BECAUSE the "
                  f"property it duplicates is carried one layer down, and "
                  f"{premise} is the mutation of THAT layer. If {premise} "
                  "survives, that layer is unprotected too and the property "
                  "-- for M4, the both-absent predicate, a quarter of the "
                  "sonnets' mandated pairs -- has no detector at any level.")

    # M1 by name, because it is the acceptance condition of BACKLOG 1.1 and a
    # generic assertion over a list is easy to satisfy by shortening the list.
    m1 = next((r for r in results if r["name"] == "M1"), None)
    if m1 is not None:
        check("M1 -- reverting the head/tail alignment fix -- is CAUGHT",
              bool(m1.get("caught_by")) and not m1.get("indeterminate") and not m1.get("stale"),
              "caught by " + ", ".join(sorted(
                  os.path.basename(t) for t in m1["caught_by"]))
              if m1["caught_by"] else
              "NOTHING CAUGHT IT. This is the exact state of 2026-08-11 and "
              "the reason this file exists.")

    # The controls. If these ever stop being caught, the runner is broken and
    # every 'caught' above is worthless.
    for name, why in (("M5", "the coda channel forced True"),
                      ("M9", "theta_rhyme 0.75 -> 0.50")):
        r = next((x for x in results if x["name"] == name), None)
        if r is not None:
            check(f"CONTROL {name} ({why}) is caught",
                  bool(r.get("caught_by")) and not r.get("indeterminate") and not r.get("stale"),
                  "a control that stops being caught means the runner stopped "
                  "running, not that the code got safer")

    check("the working tree is exactly as it was found", not problems,
          "; ".join(problems) if problems else
          "every mutation's original text is intact and no mutant text is "
          "present. Mutations are applied only to shadow copies.")
    if changed:
        print(f"          note: {len(changed)} root .py file(s) changed during "
              f"the run -- a sibling session's edit, not this runner: "
              f"{', '.join(changed)}")

    # ------------------------------------------------------------------
    # Reported, never asserted. Both facts below are blind spots in the
    # instrument, and neither is this file's to fix -- turning them into
    # failures would make `test_mutation.py` permanently red for something
    # another cell owns, which is how a useful signal gets muted.
    # ------------------------------------------------------------------
    print("\n5. blind spots, REPORTED (these are not assertions)")
    # The baseline may contain only a shard's declared subsets (M-276).
    # Do not relabel unavailable evidence as red or call that subset the tree.
    mutate.report_baseline(bl, inventory=len(mutate.discover_tests()))
    # ~~The `battery.py caught N` note~~: deleted 2026-12-08 with the battery.
    return results


def test_release_oracle_rejects_incomplete_evidence():
    """Fault injection at the sweep boundary; no costly mutation subprocesses."""
    import contextlib
    import io
    from unittest.mock import patch
    rows = [dict(name=name, file="quality/align.py", layer="anchor",
                 survived=False, indeterminate=True, caught_by={}, stale=False)
            for name in CORE]
    baseline = {"quality/test_detector.py": {"status": "PASS"}}
    assertions = []
    with patch.dict(globals(), run_suite=lambda *a, **kw:
                    (rows, baseline, [], [], [], [], 0.0),
                    check=lambda name, condition, detail="":
                    assertions.append((name, bool(condition)))), \
            contextlib.redirect_stdout(io.StringIO()):
        test_the_run("subset", list(CORE), 1, 1, False)
    failures = [name for name, success in assertions if not success]
    check("an all-INDETERMINATE sweep cannot pass release", bool(failures), str(failures))
    check("the standalone sweep also refuses incomplete evidence",
          mutate.sweep_exit(rows, baseline, [], []) == 2)
    check("every positive control demands an actual catch",
          sum("CAUGHT" in name or "CONTROL" in name for name in failures) == len(CORE),
          str(failures))


def test_the_shared_baseline_is_accepted_by_the_sweep_that_reads_it():
    """A producer whose config differs is a no-op nobody is told about.

    `mutate.baseline` accepts a cached file only when BOTH the fingerprint and
    the config {jobs, confirm_all, timeout} match; when they differ it does not
    complain, it recomputes. So a `--baseline-only` job whose defaults had
    drifted from the sweep's would cost a whole extra whole-tree baseline and
    still report success -- the expensive failure is SILENT, which is why it
    gets a check rather than a comment.

    Read from `_parser()`, never restated: an earlier draft of this test
    declared its own `--jobs` to compare against and then counted occurrences
    in the source, which found two and failed -- one of them its own. A guard
    that measures itself is measuring the wrong population.
    """
    producer = _parser().parse_args(["--baseline-only"])
    consumer = _parser().parse_args(["--shard=2/4"])
    fields = ("jobs", "confirm_all", "timeout")
    produced = {k: getattr(producer, k) for k in fields}
    consumed = {k: getattr(consumer, k) for k in fields}
    check("the shared baseline's config is the config the sweep looks up",
          produced == consumed, f"produced {produced} vs consumed {consumed}")
    check("--baseline-only does not change the sweep's own knobs",
          producer.mutation_jobs == consumer.mutation_jobs)


def test_a_red_baseline_reports_without_scoring_and_still_blocks_a_blind_survivor():
    """The blind-spot section must not fail a shard for the runner's state.

    Section 5 says in its own heading that its facts are not assertions, and
    one of them was calling `check`. `bl` covers all ~98 discovered suites,
    not the shard's own detectors, so any one of them red or timed out failed
    every shard -- which is what production-qualification run 34404281269 did
    to mutation-1, -2 and -3 while their own mutations were being caught.

    BOTH DIRECTIONS, because demoting a check is exactly the change that can
    quietly disarm a real one. A red baseline alone must NOT score; the same
    red baseline WITH a survivor whose own detector it excluded must still
    fail, because there the redness is hiding a hole rather than describing a
    runner.
    """
    import contextlib
    import io
    from unittest.mock import patch

    def run(rows, baseline, survivors):
        assertions = []
        with patch.dict(globals(), run_suite=lambda *a, **kw:
                        (rows, baseline, survivors, [], [], [], 0.0),
                        check=lambda name, condition, detail="":
                        assertions.append((name, bool(condition)))), \
                contextlib.redirect_stdout(io.StringIO()):
            test_the_run("subset", [rows[0]["name"]], 1, 1, False)
        return [name for name, ok in assertions if not ok]

    caught = [dict(name="M1", file="quality/align.py", layer="anchor",
                   survived=False, indeterminate=False, stale=False,
                   caught_by={"quality/test_align.py": "RED"})]
    red_baseline = {"quality/test_align.py": {"status": "PASS"},
                    "quality/test_unrelated.py": {"status": "FAIL"}}

    failed = run(caught, red_baseline, [])
    check("a red baseline elsewhere in the tree does not fail a clean shard",
          "every baseline detector completed successfully" not in failed,
          str(failed))
    check("and nothing else fails on it either", not failed, str(failed))

    # The half that must still bite: the survivor's OWN detector is the red one.
    blind = [dict(name="M1", file="quality/align.py", layer="anchor",
                  survived=True, indeterminate=False, stale=False, caught_by={})]
    own_detector_red = {"quality/test_align.py": {"status": "FAIL"}}
    failed = run(blind, own_detector_red, ["M1"])
    check("a survivor whose own detector was excluded still fails the shard",
          "no survivor lost its baseline detector" in failed, str(failed))


def test_baseline_fingerprint_includes_data_and_runtime():
    import tempfile
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as directory:
        data = os.path.join(directory, "labels.json")
        with open(data, "w") as stream:
            stream.write('{"value": 1}')
        with patch.object(mutate, "ROOT", directory), \
                patch.object(mutate, "SIBLING_RULES", ()), \
                patch.dict(os.environ, {"NLTK_DATA": "", "LYRIC_STAGED_DATA": ""}):
            first = mutate.source_fingerprint()
            with open(data, "w") as stream:
                stream.write('{"value": 2}')
            changed = mutate.source_fingerprint()
            with patch.dict(os.environ, {"PYTHONHASHSEED": "19"}):
                runtime = mutate.source_fingerprint()
    check("data-only changes invalidate the mutation baseline", first != changed)
    check("runtime changes invalidate the mutation baseline", changed != runtime)
    # The portable fingerprint (production qualification's cross-runner
    # identity) ignores only the kernel/libc string; data still moves it.
    with tempfile.TemporaryDirectory() as directory:
        data = os.path.join(directory, "labels.json")
        with open(data, "w") as stream:
            stream.write('{"value": 1}')
        with patch.object(mutate, "ROOT", directory), \
                patch.object(mutate, "SIBLING_RULES", ()), \
                patch.dict(os.environ, {"NLTK_DATA": "", "LYRIC_STAGED_DATA": ""}):
            import platform
            with patch.object(platform, "platform", return_value="Linux-6.8.0-azure"):
                full_a = mutate.source_fingerprint()
                port_a = mutate.source_fingerprint(portable=True)
            with patch.object(platform, "platform", return_value="Linux-6.11.0-azure"):
                full_b = mutate.source_fingerprint()
                port_b = mutate.source_fingerprint(portable=True)
            with open(data, "w") as stream:
                stream.write('{"value": 2}')
            port_c = mutate.source_fingerprint(portable=True)
    check("a different kernel moves the full fingerprint", full_a != full_b)
    check("a different kernel leaves the portable fingerprint", port_a == port_b)
    check("a data change still moves the portable fingerprint", port_b != port_c)
    with patch.object(mutate, "ROOT", directory), \
            patch.object(mutate, "SIBLING_RULES", ()), \
            patch.dict(os.environ, {"NLTK_DATA": "", "LYRIC_STAGED_DATA": ""}):
        with patch.object(platform, "libc_ver", return_value=("glibc", "2.39")):
            libc_a = mutate.source_fingerprint(portable=True)
        with patch.object(platform, "libc_ver", return_value=("glibc", "2.41")):
            libc_b = mutate.source_fingerprint(portable=True)
    check("a different libc still moves the portable fingerprint", libc_a != libc_b)
    # Python build, package versions and environment stay in the portable
    # fingerprint: only the kernel release is left out (3PO, #519).
    import importlib.metadata
    with patch.object(mutate, "ROOT", directory), \
            patch.object(mutate, "SIBLING_RULES", ()), \
            patch.dict(os.environ, {"NLTK_DATA": "", "LYRIC_STAGED_DATA": ""}):
        base = mutate.source_fingerprint(portable=True)
        with patch.object(sys, "version", sys.version + " (other build)"):
            python = mutate.source_fingerprint(portable=True)
        real = importlib.metadata.version
        with patch.object(importlib.metadata, "version",
                          lambda name: "0.0" if name == "numpy" else real(name)):
            package = mutate.source_fingerprint(portable=True)
        with patch.dict(os.environ, {"PYTHONHASHSEED": "19"}):
            environment = mutate.source_fingerprint(portable=True)
    check("a different Python build moves the portable fingerprint", python != base)
    check("a different package version moves the portable fingerprint", package != base)
    check("a different environment moves the portable fingerprint", environment != base)


def _parser():
    """THE ONE PLACE THE SWEEP'S OPTIONS ARE DECLARED.

    Lifted out of `__main__` so `--baseline-only` and the sweep read
    the SAME defaults. `mutate.baseline` accepts a cached file only
    when its stored config {jobs, confirm_all, timeout} matches the
    caller's, and it does not complain when they differ -- it just
    recomputes. A second copy of these defaults would therefore not
    fail; it would quietly cost a whole extra whole-tree baseline.
    So there is one copy, and a check below reads it rather than
    restating it.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--static", action="store_true",
                    help="sections 1-3 only: list, source and bounded runner "
                         "controls; no mutation sweep")
    ap.add_argument("--core", action="store_true",
                    help=f"only {', '.join(CORE)} -- the acceptance triple")
    ap.add_argument("--full", action="store_true",
                    help="every mutation against every green test")
    # THE SLICE, ADDED 2026-08-24 BECAUSE THE SWEEP OUTGREW ITS NIGHT.
    # MEASURED on the runner, from the Actions API and not from memory: the
    # 2026-08-23 nightly ran this file in 7,627 s (2 h 07 m) and PASSED; the
    # 2026-08-24 nightly was still inside it at 12,949 s (3 h 36 m) when the
    # job's own `timeout-minutes` cancelled the whole thing. Eleven test
    # suites were added between those two runs -- `suites` names "the 54
    # cheap suites" on the first and "the 65" on the second -- and this file
    # re-runs the suite once per mutation, so its cost tracks the suite's and
    # will keep doing so.
    #
    # WHAT THE CANCELLATION COST WAS NOT THE SWEEP. Three later steps never
    # ran, and the `actions/cache` post step that banks the song-profile memo
    # was skipped, so that night's 150-minute slice was computed and thrown
    # away -- the deadlock the nightly's own comment warns about, one level
    # up: "If the JOB hits `timeout-minutes` it is cancelled and the cache's
    # post step can be skipped."
    #
    # A SHARD IS A COMPLETE ANSWER ABOUT ITS OWN MEMBERS, which a truncated
    # sweep is not: every mutation is verified independently, so `MUTATIONS
    # [i-1::n]` is a real verdict on those and says nothing about the rest.
    # The stride is round-robin rather than contiguous ON PURPOSE -- the list
    # is grouped by target file, so a contiguous block would put a whole
    # module's mutations in one shard and leave it unasked for n-1 nights.
    # The verdict line below says which shard ran; it may not say "every
    # declared mutation is caught" when it has only asked a quarter of them
    # (doctrine 20).
    ap.add_argument("--shard", metavar="I/N",
                    help="run mutation slice I of N (1-based, round-robin "
                         "over the declared list). Full coverage takes N "
                         "runs; the verdict names the slice it asked about")
    ap.add_argument("--qualification", action="store_true",
                    help="use the production qualification shard ordering")
    # COMPUTE THE BASELINE AND STOP. `run_suite` baselines
    # `mutate.discover_tests()` -- the WHOLE tree, ~~98~~ 113 files (re-counted
    # 2026-09-26; 98 was the tree of the day this was written) -- whatever slice
    # the shard was asked for, and the comment inside it says why that matters:
    # "the unmutated baseline runs first and is the expensive phase", and a
    # completed one "hands the next person the baseline's share of the shard
    # budget, which is what sizing N actually turns on". Four shards therefore
    # paid the identical whole-tree baseline four times, and no shard count
    # could ever get the wall below one of them.
    #
    # MEASURED: production-qualification run 34404281269 killed
    # qualification-mutation-4 at 12,001 s against its 12,000 s budget --
    # exit 124, the only one of the four that was a timeout.
    #
    # THIS MODE EXISTS SO THE CONFIG CANNOT DRIFT. `mutate.baseline` accepts a
    # cached file only when `fingerprint` AND `config` both match, where config
    # is {jobs, confirm_all, timeout}. Spelling those in a workflow's YAML
    # would be retyping a value the argparse below already declares, and the
    # failure mode of getting it wrong is SILENT: the shard simply recomputes
    # what it was handed. So the producer runs this file, with these defaults.
    ap.add_argument("--baseline-only", action="store_true",
                    help="compute the unmutated baseline into MUTATE_SCRATCH "
                         "and exit; the sweep shards then read it instead of "
                         "each recomputing the whole tree")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2)))
    ap.add_argument("--mutation-jobs", type=int, default=2)
    ap.add_argument("--confirm-all", action="store_true")
    ap.add_argument("--timeout", type=int, default=None,
                    help="seconds one test file may take. A timeout is a "
                         "REFUSAL here, not a catch, so a tight limit on a "
                         "loaded machine buys INDETERMINATE results rather "
                         "than wrong ones -- raise it instead of trusting "
                         "them")
    return ap


if __name__ == "__main__":
    if os.environ.get("LYRIC_MUTATE_ACTIVE"):
        print("test_mutation.py: refusing to run inside a mutation run "
              "(recursion guard)")
        sys.exit(0)
    ap = _parser()
    a = ap.parse_args()

    # THE SLICE IS RESOLVED BEFORE ANYTHING RUNS, so a malformed one costs a
    # refusal and not two hours. `--shard` and `--core` name two different
    # subsets and reading both would leave nobody able to say which produced
    # the answer -- the same refusal `plan` makes for `--seed` with `--sweep`.
    shard = None
    if a.shard:
        if a.core:
            print("test_mutation.py: --shard and --core name two different "
                  "subsets; pass one")
            sys.exit(2)
        try:
            _i, _n = (int(x) for x in str(a.shard).split("/"))
        except ValueError:
            print(f"test_mutation.py: --shard={a.shard!r} is not I/N")
            sys.exit(2)
        if _n < 1 or not 1 <= _i <= _n:
            print(f"test_mutation.py: --shard={a.shard!r} is out of range — "
                  f"I/N with N >= 1 and 1 <= I <= N")
            sys.exit(2)
        shard = (_i, _n)
    if a.qualification and (not shard or a.static or a.baseline_only):
        ap.error("--qualification requires an executing --shard")

    if a.baseline_only:
        base = mutate._scratch_base()
        os.makedirs(base, exist_ok=True)
        path = os.path.join(base, "baseline.json")
        started = time.time()
        tests = mutate.discover_tests()
        print(f"baseline-only: {len(tests)} test file(s) -> {path}", flush=True)
        bl = mutate.baseline(tests, a.jobs, path, force=True,
                             confirm_all=a.confirm_all, timeout=a.timeout)
        # The memo identifies the measured snapshot. Rehashing the live tree
        # here could label hours of work with files edited during that run.
        with open(path) as stream:
            measured_fingerprint = json.load(stream)["fingerprint"]
        print(f"baseline-only: completed in {time.time() - started:.1f}s; "
              f"fingerprint {measured_fingerprint}")
        mutate.report_baseline(bl, inventory=len(tests))
        # This command produces a memo; it does not qualify any mutation.
        print("baseline-only: memo produced; no mutation sweep was run")
        sys.exit(0)

    test_the_mutation_list_is_well_formed()
    test_every_mutation_still_applies()
    test_M1_is_declared_verbatim()
    test_the_three_way_outcome()
    test_release_oracle_rejects_incomplete_evidence()
    test_a_red_baseline_reports_without_scoring_and_still_blocks_a_blind_survivor()
    test_the_shared_baseline_is_accepted_by_the_sweep_that_reads_it()
    test_baseline_fingerprint_includes_data_and_runtime()
    test_the_reported_cause_is_the_suites_own()
    test_the_bounds_are_declared_and_reachable()
    test_the_shards_partition_the_list()
    test_the_shadow_reaches_what_the_suites_read()
    test_the_premised_allowlist_withholds_escalation_and_nothing_else()
    test_the_baseline_is_the_declared_suites_and_the_cache_is_a_ledger()
    test_baseline_reporting_and_confirmed_health()
    if a.static:
        # 3f built a snapshot this exit path would otherwise strand on a
        # shared disk (the sweep path's own cleanup sits after section 4).
        if mutate._SNAPSHOT.get("path"):
            shutil.rmtree(mutate._SNAPSHOT["path"], ignore_errors=True)
            mutate._SNAPSHOT.pop("path", None)
        # THE TRIPWIRE WAS WELDED TO THE SWEEP, WHICH IS WHY NOBODY RAN IT.
        # Sections 1-3 read the list/source and run bounded runner controls;
        # section 4 forks the whole test suite once per mutation and
        # cost 4,984 s for nineteen mutations on 2026-08-13. Until 2026-08-14
        # there was no way to ask for the first without paying for the second,
        # so the assertion that would have caught QS3's drift the day it
        # happened was, in practice, unreachable -- `--core` does not help,
        # because it still computes the full green baseline before running its
        # three mutations. That is doctrine 48's shape inside the adversary
        # that exists to find it: a check nobody can afford to run gets run
        # exactly as often as somebody remembers to spend an afternoon on it.
        print("=" * 78)
        if FAILURES:
            print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
            sys.exit(1)
        print("the mutation list is well formed and every anchor still "
              "applies — the SWEEP was not run (--static)")
        sys.exit(0)
    with SingleInstance(mutate._scratch_base()) as lock:
        if not lock.held:
            print("\n4. the verdict")
            check("this run executed its mutation sweep", False, "another sweep holds the lock")
            print("  SKIP  another mutation sweep is already running in this "
                  "scratch base")
            print("        The static checks above ran and passed. Piling a "
                  "second sweep on top measures the scheduler, not the suite "
                  "-- and this file is `test_*.py`, so every sibling's "
                  "`for f in quality/test_*.py` invokes it.")
        else:
            only = CORE if a.core else None
            if shard:
                i, n = shard
                names = [m.name for m in mutate.MUTATIONS]
                if a.qualification:
                    names = qualification_order(names)
                only = names[i - 1::n]
                print(f"\n   SHARD {i}/{n} — {len(only)} of {len(names)} "
                      f"declared mutation(s) this run, round-robin over the "
                      f"{'qualification' if a.qualification else 'declared'} "
                      f"order: {', '.join(only)}")
                print(f"        The other {len(names) - len(only)} are NOT "
                      f"asked here and this run says nothing about them; "
                      f"shards 1..{n} together are the whole sweep.")
            test_the_run("full" if a.full else "subset", only,
                         a.jobs, a.mutation_jobs, a.confirm_all, a.timeout,
                         a.qualification,
                         component=f"mutation-{shard[0]}" if a.qualification else None)

    print("=" * 78)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    if shard:
        # NOT "every declared mutation is caught" — this run asked a slice,
        # and a line that overclaims is worse than one that reports less.
        print(f"adversary 4 holds ON SHARD {shard[0]}/{shard[1]}: every "
              f"mutation in this slice is caught or explicitly allowlisted. The slice is the claim.")
    elif a.core:
        print(f"adversary 4 holds ON CORE: {', '.join(CORE)}. "
              "The other declared mutations were not run.")
    else:
        print("adversary 4 holds: every declared mutation is caught or explicitly allowlisted")
