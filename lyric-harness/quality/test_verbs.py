#!/usr/bin/env python3
"""Every verb the CLI dispatches, RUN — and the wiring map checked against it.

WHY THIS FILE EXISTS

On 2026-08-10 this project found that 11,540 lines of tested production code
could not be run by any user-facing path, and closed it with the `wiring` verb
and a set of CLI verbs. On 2026-08-11 the same gap had reopened underneath
eight cells of new work: `quality/fit.py` answered the only question anyone
has ever asked about this song that the harness could not — do the words fit
the bars — and had no verb; `grid.Section.function` and everything on top of
it (the hook, `bridge_contrast`, `compare_returns`, `RETURN_SLOT_DRIFT`,
`TITLE_NOT_IN_HOOK`) had no verb; `schemes.parse_refrain` made the villanelle
writable and no verb could write it. `wiring` reported eleven rows and none of
them was wrong, which is the worst state for a map to be in: it answered.

Doctrine 48 says a principle that lives only in prose gets followed exactly as
often as someone remembers it. This round it had to be remembered eight times
and was remembered zero. So the map is DATA now (`lyric_harness.VERB_LAYERS`),
the usage text is data (`lyric_harness.USAGE`), the dispatch is read out of the
AST (`_dispatched_verbs`), and the three are cross-checked here and by `wiring`
itself. A verb added without a row and a `--help` line is a FAILING TEST rather
than a thing somebody notices in two days.

WHAT IS ASSERTED, AND IN WHAT ORDER

  1. the three sets agree: dispatched == mapped, and every dispatched verb has
     a `--help` line
  2. `fit` — the chorus overflows at Subdivision(2) and the 7/8 verses do not,
     which is the first thing this harness has ever said about whether a song
     is singable
  3. `fit` with no subdivision REFUSES the slot questions rather than assuming
     a sixteenth-note grid
  4. `function` — an undeclared function refuses, three counts and not one; a
     declared one answers; a function outside the vocabulary RAISES rather
     than falling back to verse
  5. `refrain` — the A-1 notation, the twelve REPEAT pairs a villanelle
     requires, and a drifted refrain caught by a NAMED kind
  6. `brief` with no mandate REFUSES with exit 2 instead of a traceback, and
     the three mandate spellings a letter string cannot express work --
     including `--returns=`, which a verbatim chorus needed and had no way
     to reach before 2026-08-12
  7. every dispatched verb runs without a traceback — including `song`, which
     raised `KeyError` on this repo's own `blueprint.json` for as long as that
     file has been in the bar-grid shape, while `wiring` called it wired
     because import reachability is not invocation reachability. `song` was
     REBUILT 2026-08-12 off the dead schema `KeyError` came from, onto the
     same bar-grid/Reviser pipeline `brief` runs, and is tested here against
     a real blueprint instead of the root fixture pair that caused it
 10. `candidates` REFUSES an unreadable query instead of raising
     `KeyError: 'anchor_syllables'`. §7 above ran this verb the whole time
     and could not have found it: §7's case is `candidates desire 5`, and
     `desire` is in CMUdict. The word the verb actually died on is
     `hypotenuse` — the canary this repo's own known gap 1 names
 11. `relations` actually RUNS the doctrine 56 search-burden disclosure its
     own output paragraph promises. It called `search_burden(st)` — ONE
     argument to a two-argument function — inside `except Exception`, so the
     TypeError rendered as the clause simply not being printed, on every
     input, since the line was written. §7 ran `relations` too, and a
     swallowed TypeError is not a traceback
 12. the MECHANISM behind 11: broad `except Exception` handlers in the spine
     are counted, so adding one is a visible decision rather than a thing a
     later session discovers three fixes downstream
 13. a blueprint whose line count does not match the draft REFUSES on ALL
     FOUR verbs that can be handed one. `song` had a private copy of the
     handler and refused; `brief --blueprint=`, `verify` and `revise` reach
     the identical `Reviser._meter_findings` and printed a raw traceback at
     exit 1 — one user mistake, two answers, decided by which verb was
     typed. §7 could not find it: every blueprint case there hands a verb a
     blueprint that already matches its draft. The refusal now names WHICH
     FILE declared what (doctrine 79), which is the half only the command
     line knows — `quality/revise.py` carries both counts and neither path
 15. the REPORT is rendered, not summarised. A real 16-line run printed 91
     findings over 208 lines of which 48 were three codes each firing on all
     sixteen — one fact (the declared grid is too tight) stated three ways,
     sixteen times, with the run's three actual craft flags buried at output
     lines 45, 61 and 177. What is pinned is that the rollup LOSES NOTHING:
     the per-code counts are re-derived from the RENDERED output and must
     match, `rollup_findings`/`line_range` are exercised directly on both
     sides of their declared threshold, and the flag inventory leads
 16. `song` EXITS 3 with a flag standing. It exited 0 with nineteen, so no
     pipeline could gate on the whole-song verb. 2 was unavailable (every
     verb here already uses it for exactly one thing — the harness did not
     answer) and 1 was unavailable (an uncaught exception is Python's own
     1). NOTES never move it, which is the case that PROVES doctrine 96
     rather than asserting it
 17. `revise --propose=stub|replay:PATH|call:MODULE:FACTORY` — WHO WRITES
     THE LINE. `revise_loop` has taken `propose=` since it was written and
     nothing on the command line could hand it one, so the only reachable
     proposer was a single-word splice. `stub` stays the DEFAULT because
     THIS FILE runs `revise` in CI and a default that reaches out of the
     process is not a default. `replay:PATH` drives the same loop over
     recorded text. `call:MODULE:FACTORY` is a CALLER-DECLARED seam with no
     default and no fallback module: this repo's first page says the model
     proposes and these tools grade, so the proposing half is not this
     repo's to ship and this file may not pick one by omission. What is
     pinned is the CONTRACT and every way of failing it — each a printed
     refusal at exit 2 — exercised against an "adapter" this suite writes
     into a temp dir, so the whole section runs inside the process

 18. two sections MAY SHARE A NAME, and verse/chorus/bridge/chorus is the
     commonest song form there is. `song`'s STRUCTURE cross-check counted
     `l.section == s.name`, so each chorus was charged with BOTH choruses'
     lines and `chorus: 4 lyric line(s), blueprint places 8` printed TWICE;
     `quality/fit.py`'s `overlap_findings` bucketed on the same name while
     `Placement.start` is section-RELATIVE, so all EIGHT chorus lines were
     reported as intersecting their own return. Ten findings, one cause, on a
     song with no defect in it. §7 cannot find this either: nothing raises,
     nothing exits non-zero — the verb answers, fluently, about a defect that
     is not there

Run: python3 quality/test_verbs.py
"""

import ast
import atexit
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)

import lyric_harness as lh  # noqa: E402
from quality.fixtures import drawn_blueprints as _DB  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402

# THE EXAMPLE SONG IS DRAWN (2026-12-08, the owner's rule "seeds, not typed
# lines"; the planted-word sweep). ~~EXAMPLE_BP = fixtures/song.blueprint.
# json~~ and ~~EXAMPLE_TXT = fixtures/song.txt~~ were typed.
# `fixtures/drawn_blueprints.song()` keeps that file's structure -- 7/8 bars
# that do not overflow at two slots a pulse, 4/4 bars that do, a chorus
# that returns word for word, one string no dictionary reads in the
# bridge -- and draws every word from the song collection by the run's seed
# (`LYRIC_DRAW_SEED`). It is written once per run to a folder of its own.
_EXAMPLE_DIR = tempfile.mkdtemp(prefix="test_verbs_example_")
atexit.register(shutil.rmtree, _EXAMPLE_DIR, True)
_EXAMPLE = _DB.song()
EXAMPLE_BP, EXAMPLE_TXT = _DB.write(_EXAMPLE, _EXAMPLE_DIR, "song")
#: The chorus's first line, which the typed song's `--hook` named.
EXAMPLE_HOOK = next(line["text"] for line in _EXAMPLE["lines"]
                    if line["section"] == "chorus")
FAILURES = []
# Each native call must fit the connector worker wall; section budgets are
# separate because one section can make several calls.
CLI_TIMEOUT_SECONDS = 600


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def run(*args, expect_rc=None, env=None):
    """The verb, as a user runs it. -> (rc, stdout, stderr).

    A subprocess and not an import, deliberately: what is under test is
    REACHABILITY FROM THE COMMAND LINE, and calling the module's function
    directly would pass in exactly the state this file exists to detect.

    `env` overlays the caller's environment (it does not replace it — a bare
    environment would lose PATH and the interpreter would not start). §17
    uses it for exactly one thing: a `PYTHONPATH` pointing at a temp dir, so
    the module `--propose=call:MODULE:FACTORY` names is one this suite WROTE
    and whose factory returns a pure function. Nothing in this file reaches
    outside the process, and nothing in it may ever set a credential.
    """
    e = None
    if env:
        e = dict(os.environ)
        e.update(env)
    # This legacy battery's files are printed sources, including section and
    # provenance headers. Declare that reading explicitly after A-3; the
    # default literal-input contract is exercised through CLI and MCP by
    # test_high_report, including text that looks like those headers.
    p = subprocess.run([sys.executable, "lyric_harness.py", "--input-format=source", *args],
                       cwd=ROOT, capture_output=True, text=True, timeout=CLI_TIMEOUT_SECONDS,
                       env=e)
    if expect_rc is not None and p.returncode != expect_rc:
        print(f"          (rc {p.returncode}, expected {expect_rc})")
    return p.returncode, p.stdout, p.stderr


def _machine_result(text):
    """Read the final CLI result record, independently of narrative wording."""
    prefix = "lyric result: "
    rows = [json.loads(line.strip()[len(prefix):])
            for line in text.splitlines() if line.strip().startswith(prefix)]
    return rows[-1] if rows else {}


def _graded_song(row):
    """Match song's exit to actual requested coverage and standing flags."""
    rc, text, _ = row
    result = _machine_result(text)
    coverage = result.get("coverage", {})
    if result.get("status") != "graded" or result.get("command") != "song" or not result.get("final_draft"):
        return False
    if coverage.get("certified") is False:
        return rc == 2 and bool(coverage.get("refused_obligations"))
    if coverage.get("certified") is not True:
        return False
    flags = any(f.get("severity") == "flag" for f in result.get("findings", []))
    return rc == (3 if flags else 0)


# ---------------------------------------------------------------------------

def test_the_map_is_not_stale():
    print("\n1. the map, the dispatch and --help are the same set")
    disp = lh._dispatched_verbs()
    mapped = lh._mapped_verbs()
    check("every dispatched verb is on the VERB_LAYERS map",
          disp <= mapped,
          f"unmapped: {sorted(disp - mapped) or 'none'}")
    check("every mapped verb is actually dispatched",
          mapped <= disp,
          f"phantom rows: {sorted(mapped - disp) or 'none'}")
    import re
    undoc = sorted(v for v in disp
                   if not re.search(rf"^\s*{re.escape(v)}\b", lh.USAGE, re.M))
    check("every dispatched verb has a --help line",
          not undoc, f"undiscoverable: {undoc or 'none'}")

    # The four layers this round shipped. Named individually rather than
    # counted, because a count passes when the wrong row is added.
    rows = {v: (mod, what) for v, mod, what in lh.VERB_LAYERS}
    for verb, mod in (("fit", "quality/fit.py"),
                      ("function", "quality/grid.py"),
                      ("refrain", "quality/schemes.py")):
        check(f"{verb!r} is on the map, answered by {mod}",
              rows.get(verb, ("", ""))[0] == mod, str(rows.get(verb)))

    # MISSING.md G-3 — "meter templates are unconnected to the bar grid",
    # pinned rather than cited. Three facts, each of which the CONNECTING
    # commit would break: the template checker still answers from the SPINE
    # and not from quality/grid.py or quality/fit.py; its signature takes a
    # template and nothing bar-shaped; and no module under quality/ calls it
    # at all. Wire a template to the grid and at least one of these fails.
    import inspect as _inspect
    meter_src = _inspect.getsource(lh.check_meter)
    quality_callers = sorted(
        os.path.basename(f) for f in glob.glob(os.path.join(HERE, "*.py"))
        if not os.path.basename(f).startswith("test_")
        and "check_meter" in open(f, encoding="utf-8").read())
    check("the stress-template checker and the bar grid share no coordinate "
          "and no caller (MISSING.md G-3)",
          rows.get("meter (template)", ("", ""))[0] == "lyric_harness.py"
          and str(_inspect.signature(lh.check_meter))
          == "(lex, lines, template=None)"
          and not any(k in meter_src for k in
                      ("quality.grid", "quality.fit", "blueprint", "cycle",
                       "subdivision"))
          and quality_callers == [],
          f"row {rows.get('meter (template)')}, "
          f"sig {_inspect.signature(lh.check_meter)}, "
          f"quality/ callers {quality_callers or 'none'}")

    rc, out, _ = run("wiring")
    check("`wiring` prints the coverage cross-check and it is clean",
          rc == 0 and "TABLE COVERAGE" in out
          and "every dispatched verb is on the map and in --help" in out)
    check("`wiring` reports no STRANDED module",
          "STRANDED  none" in out)
    check("the four new layers appear in `wiring`'s own output",
          all(m in out for m in ("quality/fit.py", "quality/grid.py",
                                 "quality/schemes.py")))

    # The mechanism has to be able to FAIL, or it is decoration. A row that
    # names a verb nobody dispatches is exactly the stale-map shape, and the
    # checker must see it.
    saved = lh.VERB_LAYERS
    try:
        lh.VERB_LAYERS = saved + (("middle8", "quality/grid.py", "invented"),)
        check("a phantom row is DETECTED, so the check can fail",
              "middle8" in lh._mapped_verbs() - lh._dispatched_verbs())
    finally:
        lh.VERB_LAYERS = saved


def _fit_unsat_column(out):
    """-> {section: UNSAT count} off a `fit` report, by COLUMN not by line.

    Extracted from §2 so §3 can stop indexing `splitlines()[3]`; see the note
    at that call site for what a positional assertion into a report costs the
    first time a disclosure line is added above the table.
    """
    rows = {}
    for line in out.splitlines():
        f = line.split()
        if len(f) >= 12 and f[0] in ("verse1", "verse2", "pre", "chorus",
                                     "bridge", "chorus2", "outro"):
            rows[f[0]] = f
    # column order: section meter group bars lines units per_bar UNSAT ...
    return {k: int(v[7].rstrip("*")) for k, v in rows.items()}


def test_fit_answers_whether_the_words_fit_the_bars():
    print("\n2. `fit` — the chorus overflows and the 7/8 verses do not")
    rc, out, err = run("fit", EXAMPLE_BP, "--subdivision", "2")
    check("`fit` runs and says which module answered",
          rc == 0 and "module: quality/fit.py" in out, err.strip()[-200:])
    check("the declared subdivision is echoed as a DECLARED coordinate",
          "2 slot(s) per pulse, DECLARED" in out)

    unsat = _fit_unsat_column(out)
    check("the 4/4 choruses report UNSATISFIABLE lines at Subdivision(2)",
          unsat.get("chorus", 0) > 0 and unsat.get("chorus2", 0) > 0,
          f"chorus {unsat.get('chorus')}, chorus2 {unsat.get('chorus2')}")
    check("the 7/8 verses report NONE — the eighth-note pulse is finer",
          unsat.get("verse1") == 0 and unsat.get("verse2") == 0,
          f"verse1 {unsat.get('verse1')}, verse2 {unsat.get('verse2')}")
    check("the overflow is named SLOTS_EXCEEDED and marked UNSATISFIABLE",
          "SLOTS_EXCEEDED" in run("fit", EXAMPLE_BP, "--subdivision", "2",
                                  "-v")[1])
    check("a lower-bound count is flagged rather than reported flat "
          "(doctrine 79)",
          "LOWER BOUND" in out and "COUNT_IS_A_LOWER_BOUND" in out)
    check("the boundary is printed with the answer, not filed elsewhere",
          "WHAT THIS LAYER CANNOT BE ASKED" in out
          and "tempo alone does not establish singability" in out)


def test_fit_refuses_the_undeclared_subdivision():
    print("\n3. `fit` with no subdivision refuses rather than assuming one")
    rc, out, _ = run("fit", EXAMPLE_BP)
    check("it says NONE DECLARED instead of picking a grid",
          rc == 0 and "NONE DECLARED" in out)
    check("the slot questions are refused by name",
          "NO_SUBDIVISION" in out,
          "the refusal causes line carries it")
    # READ THE COLUMN, NOT A LINE NUMBER. This was
    # `out.split("TOTAL")[0].splitlines()[3]` — the fourth line of the
    # report, which happened to be `verse1`'s row on the day it was written
    # and became the COLUMN HEADER the moment a disclosure line was added
    # above the table (the `isochrony:` line, 2026-08-14). A positional index
    # into a human report is an assertion about the layout, not about the
    # measurement, and it fails in the one direction that teaches nothing.
    unsat = _fit_unsat_column(out)
    check("the SAME blueprint reports 0 UNSAT with nothing declared — the "
          "overflow is a fact about the DECLARATION, not about the words",
          unsat and set(unsat.values()) == {0}, f"UNSAT by section: {unsat}")


def test_function_is_not_section_name():
    print("\n4. `function` — a name is not a function")
    # A copy with every declaration STRIPPED, rather than the shipped file:
    # the point under test is that an UNDECLARED function refuses, and if a
    # later cell declares functions on the shipped fixture this assertion
    # must keep testing the refusal instead of quietly starting to test
    # something else.
    bp = json.load(open(EXAMPLE_BP))
    bp.pop("title", None)
    bp.pop("hooks", None)
    for s in bp["sections"]:
        s.pop("function", None)
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     delete=False) as fh:
        json.dump(bp, fh)
        bare = fh.name
    try:
        rc, out, _ = run("function", bare)
        check("with nothing declared, every check REFUSES and none is "
              "answered",
              rc == 0 and "asked 3  answered 0  refused 3" in out,
              [l for l in out.splitlines() if "asked" in l][:1])
        check("it refuses on 'chorus' even though a section is CALLED chorus",
              "FUNCTION_UNDECLARED" in out
              and "a name is not a function" in out)
        check("three counts, never one (doctrine 79)",
              "asked" in out and "answered" in out and "refused" in out)
    finally:
        os.unlink(bare)

    rc, out, _ = run(
        "function", EXAMPLE_BP,
        "--function=verse1:verse,pre:prechorus,chorus:chorus,verse2:verse,"
        "bridge:bridge,chorus2:chorus,outro:outro",
        # ~~"--title=Ledger"~~ (typed; 2026-12-08, the owner's rule "seeds,
        # not typed lines"): a drawn word the hook does not hold, as Ledger.
        "--title=" + CL.draw_words(1, "test_verbs/§4 title", where=lambda w:
                                   w not in CL.words_of(EXAMPLE_HOOK)
                                   )[0]["word"].capitalize(),
        f"--hook={EXAMPLE_HOOK}",
        "--rhyme-key=cmudict")
    check("declared at the CLI, the form is readable",
          "verse -> prechorus -> chorus -> verse -> bridge -> chorus -> outro"
          in out)
    check("the CLI declaration is LABELLED as one, not passed off as the "
          "blueprint's",
          "DECLARED AT THE CLI" in out)
    # THE BLOCK ITSELF, NOT A WORD THAT APPEARS IN PROSE ABOUT IT —
    # 2026-08-15. This read `"RHYME_PRESERVING_REWRITE" in out or "VERBATIM"
    # in out`, and the first disjunct is satisfied by a STATIC explanatory
    # sentence belonging to a different finding, about the VERSE. Measured:
    # rendering no comparison at all (`for fn, rets in {}.items()`) left all
    # twelve checks of this section green. Import reachability is not
    # invocation reachability, one more time, in the only CLI-rendering
    # assertion this comparison has.
    check("the two chorus returns are compared and get a NAMED kind",
          "-- chorus: chorus -> chorus2" in out
          and "return: VERBATIM" in out
          and "invariant lines" in out,
          "the comparison must be RENDERED, not merely mentioned in prose")
    check("the title/hook question is asked and answered",
          "TITLE_NOT_IN_HOOK" in out)
    check("a single prechorus is CANNOT TELL, not clean (doctrine 28)",
          "SINGLE_INSTANCE" in out)
    check("the rhyme key is declared with the flag it produced",
          "IDENTITY key" in out)

    # TWO WAYS TO DECLARE A FUNCTION, AND THEY ARE NOT THE SAME KIND OF
    # MISTAKE — REPINNED 2026-08-14. This case used to assert an
    # `UnknownFunction` TRACEBACK on stderr at exit 1, and it was asserting
    # the wrong half of a real distinction: the value here was typed on THIS
    # COMMAND LINE, which makes it a flag refusal exactly like
    # `--fallback=bogus`, and `--fallback` has printed a named refusal at
    # exit 2 since 2026-08-12. The claim the check exists to make — that it
    # does NOT fall back to verse, and that the vocabulary is named — is
    # unchanged and is asserted below; what changed is that a caller in a
    # pipeline can now tell this refusal from a crash.
    # RESTATED 2026-08-18: this case's "outside the vocabulary" example was
    # `middle8`, and the vocabulary MOVED under it on purpose — the bridge
    # row's gloss had argued "a middle-8 is a bridge" since it was written,
    # and `FunctionSpec.aliases` made the claim resolvable. So `middle8` is
    # the POSITIVE control now (pinning the alias), and the refusal case
    # uses a name no tradition claims.
    # RESTATED AGAIN 2026-08-28 (M-57): `middle8` stopped being an alias and
    # became a SPECIALISATION with a differentia (`bars == 8`), so declaring
    # it on this fixture's 2-bar chorus now REFUSES quoting the claim —
    # which is the repaired door, not a regression: this check's rc==0 pass
    # was the measured defect (the door accepting the specialisation and
    # storing the genus). The resolves-control the check exists for moves to
    # `departure-section`, a TRUE synonym with no differentia to fail.
    rc, out, err = run("function", EXAMPLE_BP, "--function=chorus:middle8")
    check("`middle8` on a 2-bar section REFUSES quoting its differentia — "
          "the door keeps the claim now (M-57), where this check's old "
          "rc==0 was the measured defect",
          rc == 2 and "bars == 8" in out and "middle-eight" in out
          and "Traceback" not in err,
          (out.strip().splitlines() or [""])[0][:120])
    rc, out, err = run("function", EXAMPLE_BP,
                       "--function=chorus:departure-section")
    check("a TRUE synonym still RESOLVES — the bridge row's own alias, the "
          "claim this check has pinned since 2026-08-18",
          rc == 0 and "Traceback" not in err,
          (out.strip().splitlines() or [""])[0][:120])
    rc, out, err = run("function", EXAMPLE_BP, "--function=chorus:vibes")
    check("a CLI-declared function outside the vocabulary REFUSES at exit 2, "
          "naming the flag and the vocabulary, rather than tracebacking",
          rc == 2 and "REFUSED" in out and "--function=chorus:vibes" in out
          and "is not a declared section function" in out
          and "Traceback" not in err,
          (out.strip().splitlines() or [""])[0][:140])
    check("and it still does NOT fall back to verse",
          "does NOT fall back to `verse`" in out)

    # THE OTHER HALF, AND IT MUST NOT MOVE. `_blueprint_or_refuse`'s own
    # docstring says `grid.UnknownFunction` is deliberately NOT caught: a
    # blueprint whose own section declares "middle8" has a defect in a
    # DECLARED coordinate of the FILE, which is a different thing from a
    # file this reader could not read, and the two must not reach the
    # operator wearing the same word. Converting the CLI flag above is only
    # correct if this stays a raise, so it is pinned here rather than
    # assumed.
    bad = json.load(open(EXAMPLE_BP))
    bad["sections"][0]["function"] = "vibes"
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     delete=False) as fh:
        json.dump(bad, fh)
        badpath = fh.name
    try:
        rc, out, err = run("function", badpath)
        check("a BLUEPRINT-declared function outside the vocabulary still "
              "RAISES — it is a defect in the file's own coordinate, not a "
              "flag the command line got wrong",
              rc == 1 and "UnknownFunction" in err,
              (err.strip().splitlines() or [""])[-1][:120])
    finally:
        os.unlink(badpath)


def test_refrain_writes_the_villanelle():
    print("\n5. `refrain` — capital means VERBATIM")
    rc, out, _ = run("refrain", "villanelle")
    check("the named form parses to 19 lines",
          rc == 0 and "(19 lines)" in out, out.splitlines()[2:3])
    check("both refrains are found, at the lines the form requires",
          "'A1': [1, 6, 12, 18]" in out and "'A2': [3, 9, 15, 19]" in out)
    check("the identity requirement is 12 REPEAT pairs",
          "REPEAT pairs the notation REQUIRES: 12" in out)
    check("the verb says why REPEAT is the requirement here and a violation "
          "elsewhere (doctrine 3)",
          "doctrine 3" in out)

    # A refrain that drifted by one word: the commonest way the form fails,
    # and the one a rhyme checker cannot see because the rhyme still holds.
    # ~~A1 = "Do not go gentle into that good night"~~ and ~~A2 = "Rage,
    # rage against the dying of the light"~~ (a published poem), ~~"Do not
    # go GENTLY into that good night"~~ and ~~f"filler line {i}"~~ (typed;
    # 2026-12-08, "seeds, not typed lines"): drawn lines, and the drift is
    # A1 with its second word swapped for a drawn word, end word kept.
    A1, A2, *fillers = CL.lines(13, "test_verbs/§5 refrain", where=CL.filter_from(
        words="5-10", plain=True))
    drift = A1.split()
    drift[1] = CL.draw_words(1, "test_verbs/§5 refrain/drift", where=lambda w:
                             w not in A1.lower())[0]["word"]
    body = [None] * 19
    for i in (1, 12, 18):                    # A1 returns, verbatim
        body[i - 1] = A1
    for i in (3, 9, 15, 19):                 # A2 returns, verbatim
        body[i - 1] = A2
    body[6 - 1] = " ".join(drift)            # L6 drifted
    body = [b if b is not None else fillers.pop() for b in body]
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
        fh.write("\n".join(body) + "\n")
        path = fh.name
    try:
        rc, out, _ = run("refrain", "villanelle", path)
        check("the drifted refrain is caught",
              "L1" in out and "L6" in out and "must return VERBATIM" in out,
              out.strip().splitlines()[-1][:120] if out.strip() else "")
        check("and it is a NAMED kind of variation, not a boolean "
              "(doctrine 24)",
              any(k in out for k in ("LEXICAL", "REWRITE", "SUBSTITUTION",
                                     "RESTATEMENT", "VARIED", "RETURN")))
        check("the refrains that DID return verbatim are not flagged",
              "L1 == L12" not in out.split("checked against")[-1])
    finally:
        os.unlink(path)


_SHAPES = {}


def _shaped_lines():
    """-> {"pivot": [x, y, z], "quatrain": [l1, l2, l3, l4]}, drawn once a
    process from lines of eight syllables whose words have one reading.
    PIVOT, chosen by the edge test `Reviser.mandate_from_graph` builds the
    derived cover from (its pair matrix, admitted at the declaration's cuts,
    or a REPEAT) and never by what `brief` prints: x and y are joined, y and
    z are joined, x and z are not, and neither join is a rhyme
    (`RHYME_RELATIONS`). So y stands in two maximal cliques and a declared
    rhyme fails in both. THIS DRAW READS THE ENGINE'S OWN PAIR SCORES, which
    the file's other draws do not: the checks it serves are about how
    `brief` reports an overlapping cover, not about which pairs join. QUATRAIN, chosen
    by the dictionary and the sound tables: l1/l3 and l2/l4 are `_far`."""
    if not _SHAPES:
        from quality import revise as RV
        reviser = RV.Reviser()
        d = reviser.decl
        pool = [_DB._bare(l) for l in CL.lines(
            80, "test_verbs/§6 shaped lines", where=_DB._where(8))]
        _, _, records, matrix = reviser._matrix(pool)
        at = {l: i for i, l in enumerate(pool)}

        def joined(a, b):
            i, j = sorted((at[a], at[b]))
            if records[i]["final_unreadable"] or records[j]["final_unreadable"]:
                return False
            sc = matrix[i][j]
            return (lh.admits(sc, d.theta_rhyme, relations=frozenset(d.admit),
                              cuts=d.theta_by_relation)
                    or "REPEAT" in sc["relations"])

        def joined_not_rhymed(a, b):
            i, j = sorted((at[a], at[b]))
            return (joined(a, b) and not set(matrix[i][j]["relations"])
                    & lh.RHYME_RELATIONS)
        x, y, z = next(
            (x, y, z) for y in pool
            for x in pool if x != y and joined_not_rhymed(x, y)
            for z in pool if z not in (x, y) and joined_not_rhymed(y, z)
            and not joined(x, z))
        one = [l for l in pool if l not in (x, y, z)
               and CL.syllables(CL.words_of(l)[-1]) == 1]
        l1, l3 = next((a, b) for i, a in enumerate(one)
                      for b in one[i + 1:] if _far(a, b))
        one = [l for l in one if l not in (l1, l3)]
        l2, l4 = next((a, b) for i, a in enumerate(one)
                      for b in one[i + 1:] if _far(a, b))
        _SHAPES.update(pivot=[x, y, z], quatrain=[l1, l2, l3, l4])
    return _SHAPES


def test_brief_refuses_instead_of_tracebacking():
    print("\n6. `brief` / `verify` — the refusal, and the two spellings a "
          "letter string cannot express")
    rc, out, err = run("brief", EXAMPLE_TXT)
    # The refusal TEXT quotes the string it replaces, so the assertion is on
    # the first line rather than on the absence of the phrase.
    check("no mandate REFUSES rather than reporting nothing flagged "
          "(doctrine 20)",
          out.strip().startswith("REFUSED — this verb was given nothing"),
          out.strip().splitlines()[0][:100] if out.strip() else "(empty)")
    check("the refusal exits 2 — a pipeline must tell it from a pass",
          rc == 2, f"rc={rc}")
    check("and it is a printed refusal, not six frames of traceback",
          "Traceback" not in err)

    rc, out, _ = run("brief", EXAMPLE_TXT, "--groups=2,4")
    # AND THE EVIDENCE REPOINTED — 2026-08-22, the SECOND time this pair of
    # checks was found passing on the wrong thing. After the parenthesising
    # below, `"group A" in out` was still satisfied by exactly one string in
    # the whole report: the SCHEME_VIOLATION message about group A. So the
    # check proved the group had been mandated by showing it had FAILED, and
    # when the default admit set widened to all four relations (that pair is
    # ASSONANCE at 0.974 and now satisfies) the violation went away and took
    # the only mention of the group with it. Both checks went red on a draft
    # that had got BETTER. The defect was never in the checks' intent — it
    # was that `brief` had no disclosure of its own mandate, so a clean
    # graded group and an unasked question printed identically. `_say_derived`
    # now prints `MANDATE:` for a declared cover as well as a derived one,
    # which is what these two assertions were always trying to observe.
    #
    # PARENTHESISED, AND THE DEAD CLAUSE DROPPED — 2026-08-15. This read
    # `rc == 0 and "group B" in out or "group A" in out`, which Python groups
    # as `(rc == 0 and ...) or ("group A" in out)`, so the exit code was
    # enforced by nothing: measured True at rc 0, 1, 2, 3 and 4 alike. And
    # `--groups=2,4` declares ONE group, so `group B` can never appear —
    # the conjunct carrying the exit code was permanently false and the
    # check passed entirely on the `or` fallback.
    check("--groups= mandates a group the song has no letter for",
          rc == 0 and "group A" in out, out[:200])
    rc, out2, _ = run("brief", EXAMPLE_TXT, "--groups=2,4;1,3")
    check("and a SECOND declared group is labelled and graded too",
          rc == 0 and "group A" in out2 and "group B" in out2,
          "one group cannot demonstrate that the labels track the "
          "declaration")

    # ONE COVER, TWO BRANCHES, ONE DISCLOSURE — `MISSING.md` M-108,
    # 2026-08-25, found by BANKING a song whose mandate carries no returns.
    # `--groups=` ALONE hands a bare list of line-lists down `_say_derived`
    # and anything else (`--returns=`, `--structures=`, `--relations=`)
    # grows a real `Mandate` first, so the two branches were two spellings
    # of one header: the decorated one stated `N group(s) over L lines, P
    # mandated pair(s)` and the plain one — the spelling a writer actually
    # types — stated the group count and stopped. The withheld number is the
    # numerator of doctrine 79's own triple and the only one of the three a
    # report can state BEFORE grading, and `quality/song_log.py`'s declared
    # `song` parser reads all four of its mandate facts off that line, so a
    # groups-only song banked ZERO of them and the row was not refused for
    # it (18 other facts carried it) — a fact not asked, filed as a fact not
    # emitted.
    #
    # THE FIXTURE IS THE SAME COVER BOTH TIMES, which is what makes this an
    # invariant rather than two measurements: `--structures=` annotates the
    # groups it is handed and adds none, so the cover under both branches is
    # byte-identical and only the ROUTE differs. Comparing `--groups=` with
    # `--groups= --returns=` would compare two different covers that happen
    # to agree.
    _mline = lambda t: next((l.strip() for l in t.splitlines()
                             if l.strip().startswith("MANDATE:")), "")
    _rcA, _bare, _ = run("brief", EXAMPLE_TXT, "--groups=2,4;1,3")
    _rcB, _deco, _ = run("brief", EXAMPLE_TXT, "--groups=2,4;1,3",
                         "--structures=A:kalevala-alliteration")
    _a, _b = _mline(_bare), _mline(_deco)
    check("the premise — both routes print a MANDATE line at all, so this "
          "check cannot pass by comparing two empty strings",
          _rcA == 0 and _rcB == 0 and bool(_a) and bool(_b),
          f"bare={_a!r} decorated={_b!r}")
    # `source=` is the one field that MUST differ: it names the route, and
    # the two routes are genuinely different origins. Everything to its left
    # is a fact about the COVER and cannot depend on which branch read it.
    check("`--groups=` ALONE discloses its own mandated PAIR COUNT — the "
          "plainest call is not the silent one (doctrine 20/79, M-108)",
          "mandated pair(s)" in _a, _a or "(no MANDATE line)")
    check("and the cover's counts are BRANCH-INVARIANT: one cover read two "
          "ways states the same groups, lines and pairs, differing only in "
          "the `source=` that names the route",
          _a.split(", source=")[0] == _b.split(", source=")[0],
          f"bare      {_a}\n          decorated {_b}")

    rc, out, _ = run("brief", EXAMPLE_TXT, "--cliques")
    check("--cliques grades the song's OWN structure",
          rc == 0 and "source=derived" in out)
    check("and says out loud that it is NOT INDEPENDENT of the grader "
          "(doctrine 14)",
          "NOT INDEPENDENT" in out)

    # THE PIVOT, DRAWN (2026-12-08, "seeds, not typed lines"; it was a
    # constructed fixture on an AY~EY~IH vowel chain). L2 is joined to L1
    # and to L3 and they are not joined to each other (`_shaped_lines`), so
    # the maximal cliques {L1, L2} and {L2, L3} overlap on L2 -- the
    # non-transitive shape that makes a single letter impossible.
    pivot_body = "\n".join(_shaped_lines()["pivot"]) + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".txt",
                                     delete=False) as fh:
        fh.write(pivot_body)
        pivot_path = fh.name
    try:
        rc2, out2, _ = run("brief", pivot_path, "--cliques")
        check("the overlap is reported as having no letter scheme "
              "(doctrine 2)",
              rc2 == 0 and "NO LETTER SCHEME EXISTS" in out2, out2[:300])
        # REPINNED 2026-11-22 (owner's ruling): ~~the pivot was briefed off
        # `--cliques` alone~~. All three lines open on "I", and the floor's
        # same-first-word flag (ANAPHORA_OVERLOAD, removed with that check)
        # was the only flag on L2, so it was what put the pivot in the
        # brief at all. Without it no line is flagged and nothing is
        # briefed. The groups are still the derived cliques; the pivot is
        # now briefed off a declared relation the AY~EY~IH chain does not
        # satisfy (`class:RHYME`), so L2 carries a real SCHEME_VIOLATION in
        # each of its two groups.
        rc3, out3, _ = run("brief", pivot_path, "--cliques",
                           "--relation=class:RHYME")
        check("a pivot is briefed on EVERY group it is in, which is the "
              "thing a letter scheme cannot say",
              rc3 == 0 and "is a PIVOT" in out3
              and "must answer group A" in out3
              and "must answer group B" in out3,
              out3[:300])
    finally:
        os.unlink(pivot_path)

    check("the old `must rhyme with L(5, 'mailboxes')` tuple-print is gone",
          "must rhyme with L(" not in out)
    # REPOINTED 2026-08-22 from the `--cliques` output to a DECLARED cover.
    # `mandate_from_graph` reads its edges through `admits()`, so widening the
    # default admit set to all four relations widened the DERIVED cover too —
    # MEASURED on this fixture: 3 groups / 3 mandated pairs -> 8 groups / 35.
    # That is the correct consequence and not a defect (doctrine 1: one
    # definition per question — if a near relation satisfies a mandate then
    # two lines standing in one ARE related, and the song's own structure
    # should say so), but it means the derived brief no longer happens to
    # contain a candidate the modal table forbids. The exclusion itself is
    # untouched, which is what this check is about, so it is asked of a cover
    # that does not move when the door does.
    # REPOINTED AGAIN 2026-09-02 — the FLOOR PROFILE moved it this time.
    # `fixtures/song.txt` is 16 lines and ~130 tokens; until M-193 it was
    # graded by the SONNET profile (list order), whose `predictability_max`
    # put a PREDICTABLE_RHYME note on L1~L3 and so earned the line a field.
    # M-193's line-count tie-break hands a 16-line sheet to the `short`
    # profile, which carries no predictability threshold until stage B
    # adopts one, so the note is gone and with it the field — and a line
    # with no field has no exclusion to print (MEASURED: forcing the sonnet
    # profile back brings both the note and the FORBIDDEN block back). The
    # exclusion is asked of a DECLARED VIOLATION now — dawn/silt under ABAB,
    # no scalar rhyme. The 2026 production reading fence now leaves the
    # broad default unresolved for these lines, so the fixture explicitly
    # asks class:RHYME and retains that unresolved default as a negative
    # control. This tests modal exclusion without inventing a judged pair.
    # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): the broad
    # default no longer leaves these lines unresolved. Both pairs are judged
    # (2 of 2, certified): dawn/silt HOLDS under one reading (the `internal
    # rhyme` schema), and again/rebuilt FAILS under every reading, so it is a
    # judged SCHEME_VIOLATION. superseded: certified False, rhyme:1:3:0 and
    # rhyme:2:4:1 refused, no SCHEME_VIOLATION. The CONTROL's subject needs a
    # genuinely unresolved pair, so it is now asked of a copy whose L1 end
    # word no dictionary reads (`qzzxv`).
    # ~~dawn/silt, again/rebuilt~~ (a typed quatrain; 2026-12-08): drawn,
    # with L1/L3 and L2/L4 far pairs (`_shaped_lines`), so both pairs fail
    # at their end words under every relation the broad default admits.
    _quatrain = _shaped_lines()["quatrain"]
    with tempfile.NamedTemporaryFile("w", suffix=".txt",
                                     delete=False) as fh:
        fh.write("\n".join(_quatrain) + "\n")
        mod_path = fh.name
    # ~~qzzxv~~ (a typed non-word; 2026-12-08): a drawn one, no dictionary's.
    _nw = CL.nonword("test_verbs/§6 unread end word")
    if _nw[:-1] in CL.cmudict():
        raise AssertionError(f"PREMISE: the non-word {_nw!r} is read")
    _unread = [" ".join(_quatrain[0].split()[:-1] + [_nw])] + _quatrain[1:]
    with tempfile.NamedTemporaryFile("w", suffix=".txt",
                                     delete=False) as fh:
        fh.write("\n".join(_unread) + "\n")
        unread_path = fh.name
    try:
        _, default_out, _ = run("brief", mod_path, "ABAB")
        _, unread_out, _ = run("brief", unread_path, "ABAB")
    finally:
        os.unlink(mod_path)
        os.unlink(unread_path)
    default_report = _machine_result(default_out)
    unread_report = _machine_result(unread_out)
    _dcov = default_report.get("coverage", {})
    # 2026-10-02, THE BOUND WORDS (`MISSING.md` M-317, owner ruling):
    # dawn/silt held only through `internal rhyme` elsewhere in the lines;
    # at its end words it shares nothing, so BOTH pairs are judged
    # violations. superseded: dawn/silt held.
    check("the broad default JUDGES both pairs at their end words: "
          "L1~L3 and L2~L4 are both judged violations",
          _dcov.get("certified") is True
          and _dcov.get("pairs_judged") == 2 and _dcov.get("pairs_refused") == 0
          and _dcov.get("refused_obligations") == []
          and any(f["code"] == "SCHEME_VIOLATION" and f["locations"] == [1, 3]
                  for f in default_report.get("findings", []))
          and any(f["code"] == "SCHEME_VIOLATION" and f["locations"] == [2, 4]
                  for f in default_report.get("findings", [])),
          str((_dcov.get("certified"), _dcov.get("refused_obligations"))))
    # The unread pair L1~L3 is refused and charged no violation, while the
    # JUDGED pair beside it (L2~L4, failing under every reading) is charged
    # one -- the contrast the control is named for, on one draft.
    check("CONTROL: an unresolved default pair cannot stand in for a judged violation",
          unread_report.get("coverage", {}).get("certified") is False
          and "rhyme:1:3:0" in unread_report.get("coverage", {}).get("refused_obligations", [])
          and any(f["code"] == "SCHEME_UNREADABLE" and f["locations"] == [1, 3]
                  for f in unread_report.get("findings", []))
          and not any(f["code"] == "SCHEME_VIOLATION" and f["locations"] == [1, 3]
                      for f in unread_report.get("findings", []))
          and any(f["code"] == "SCHEME_VIOLATION" and f["locations"] == [2, 4]
                  for f in unread_report.get("findings", [])),
          str(unread_report.get("coverage", {}).get("refused_obligations")))
    # NO WORD LISTS (2026-10-27, D6 on #519): the check that a judged rhyme
    # violation is briefed with no FORBIDDEN or offered list was REMOVED
    # 2026-12-08 (owner: delete what drawn input already covers). §55 checks
    # the same brief output on drawn lines.

    # `--returns=` -- FIXED 2026-08-12, found by using the harness on a real
    # draft rather than by reading the code. `--groups=` builds a bare
    # Cover, which defaults every pair to
    # REQUIRE_RHYME: identity FORBIDDEN, REPEAT a violation. A song with a
    # verbatim chorus, declared that way, had its own returning hook charged
    # SCHEME_VIOLATION for being exactly identical -- the one thing it was
    # SUPPOSED to be. `quality.schemes.mandate`'s own `returns=` parameter
    # has held REQUIRE_RETURN correctly (identity REQUIRED, REPEAT is the
    # requirement, doctrine 3's second half) since it was written; nothing
    # on this command line could ever reach it, on ANY of `brief`/`verify`/
    # `revise`/`song` -- `Reviser.mandate()` is `SC.mandate(spec,
    # n_lines=...)` and forwards no `returns=` of its own.
    # ~~"The wire hums low before the dawn" / "A second line with nothing
    # shared" / "We are the static on the line" / "A third and different
    # line entirely" / "We are the static on the line"~~, and the changed L5 ~~"A flame is
    # trembling on the line"~~ (typed; 2026-12-08, "seeds, not typed
    # lines"): drawn. L3 and the changed L5 are two different drawn lines
    # ending on ONE word (`draw_keyed_pairs` keyed on the end word), so the
    # control changes the returned words and keeps the end word.
    _plain = CL.filter_from(words="5-9", plain=True, is_readable=True)
    (_ret, _changed), = CL.draw_keyed_pairs(
        1, "test_verbs/§6 returns/same end word",
        lambda l: CL.words_of(l)[-1], where=_plain)
    _l1, _l2, _l4 = CL.lines(3, "test_verbs/§6 returns/lines", where=_plain)
    refrain_body = "\n".join([_l1, _l2, _ret, _l4, _ret]) + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".txt",
                                     delete=False) as fh:
        fh.write(refrain_body)
        refrain_path = fh.name
    try:
        rc3, out3, _ = run("brief", refrain_path, "--groups=3,5")
        # REPOINTED 2026-10-27 (end-of-day plan, #519 6448819660): ~~--groups=
        # on an IDENTICAL pair charges it a violation~~ — identical words
        # that satisfy a type (`repetition`) are not charged; a declared
        # `--returns=` violation still is.
        check("--groups= on an IDENTICAL pair is not charged: the identical "
              "words satisfy a type (repetition)",
              rc3 == 0 and "SCHEME_VIOLATION" not in out3, out3[:200])
        rc4, out4, _ = run("brief", refrain_path, "--returns=3,5")
        result4 = _machine_result(out4)
        check("--returns= on the SAME pair judges the full-line return without inventing a rhyme group",
              rc4 == 0 and result4.get("coverage", {}).get("pairs_mandated") == 0
              and "DECLARED RETURNS: 1 full-line obligation(s)" in out4
              and "L3~L5: SATISFIED — required verbatim return" in out4
              and {"id": "return:3:5", "layer": "return", "status": "answered"}
                  in result4.get("coverage", {}).get("obligations", [])
              and not any(f["code"] in {"SCHEME_VIOLATION", "RETURN_NOT_VERBATIM"}
                          for f in result4.get("findings", [])), out4[:200])
        changed = refrain_body.splitlines()
        changed[4] = _changed
        with open(refrain_path, "w") as fh:
            fh.write("\n".join(changed) + "\n")
        rc_bad, out_bad, _ = run("brief", refrain_path, "--returns=3,5")
        check("CONTROL: changing the returned words while keeping the end word flags the full-line violation",
              rc_bad == 0 and "L3~L5: VIOLATED — required verbatim return changed" in out_bad
              and any(f["code"] == "RETURN_NOT_VERBATIM"
                                 and f["severity"] == "flag" and f["locations"] == [3, 5]
                                 for f in _machine_result(out_bad).get("findings", [])))
    finally:
        os.unlink(refrain_path)

    rc, out, err = run("verify", EXAMPLE_TXT, EXAMPLE_TXT)
    check("`verify` takes the same refusal, and the same exit code",
          rc == 2 and "REFUSED" in out and "Traceback" not in err)


def _every_verb_fixture():
    """-> (cases, quat, bp): one argv per dispatched verb, over a fresh tmpdir.

    ONE ROSTER, READ BY TWO SECTIONS (2026-09-01, M-188). §7 runs it with
    the staged resources present and §47 runs it with them hidden, and the
    "covers every verb main() dispatches" check in §7 is what keeps the list
    complete -- §47 inherits that completeness by reading the same dict
    rather than carrying a second copy that would go stale on its own.
    """
    # ~~"The river took the bridge at dawn" / "and no one saw the water
    # again" / "the cattle waded through the silt" / "past every fence the
    # county rebuilt"~~, ~~"The river"~~ / ~~"the river"~~ (title, hook),
    # ~~"fire"~~ / ~~"desire"~~, ~~"the cattle waded"~~, ~~"the battle
    # faded"~~ and ~~"a wholly new line"~~ (typed; 2026-12-08, the owner's
    # rule "seeds, not typed lines"): drawn. Every row is dispatch-only; the `meter` line keeps 8
    # syllables, one per mark of its `./` x 4 template.
    tag = "test_verbs/§7 every verb"
    plain = CL.filter_from(words="5-9", plain=True, is_readable=True)
    q = CL.lines(4, f"{tag}/quatrain", where=plain)
    (one, two), = CL.draw_word_pairs(1, f"{tag}/rhyme", "rhyme")
    some, short = CL.lines(2, f"{tag}/lines", where=plain), CL.lines(
        3, f"{tag}/short", where=CL.filter_from(words="3-4", plain=True,
                                                is_readable=True))
    meter_line, = CL.lines(1, f"{tag}/meter", where=CL.filter_from(
        syllable_span="8-8", plain=True))
    hook = " ".join(CL.words_of(q[0])[:2])
    d = tempfile.mkdtemp()
    quat = os.path.join(d, "q.txt")
    with open(quat, "w") as fh:
        fh.write("\n".join(q) + "\n")
    bp = os.path.join(d, "bp.json")
    with open(bp, "w") as fh:
        json.dump({
            "title": hook.capitalize(), "hooks": [hook],
            "sections": [
                {"name": "a", "bars": 4, "start_bar": 1, "function": "verse",
                 "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}},
                {"name": "b", "bars": 4, "start_bar": 5, "function": "verse",
                 "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
            "lines": [
                {"text": q[0], "bar": 1,
                 "beat": 1, "duration": 4, "section": "a"},
                {"text": q[1], "bar": 2,
                 "beat": 1, "duration": 4, "section": "a"},
                {"text": q[2], "bar": 5,
                 "beat": 1, "duration": 4, "section": "b"},
                {"text": q[3], "bar": 6,
                 "beat": 1, "duration": 4, "section": "b"}]}, fh)

    cases = {
        "declaration": ["declaration"],
        # Coordinate comparison executes the real raw-piece normalizer and
        # needs no grading resources; section 47 uses this same invocation.
        "normalize-numbering": ["normalize-numbering", quat,
                                "--groups=1.T2,2.end", "--returns=3.line,4.line",
                                "--numbering=v2"],
        "score": ["score", one, "--", two],
        "candidates": ["candidates", two, "5"],
        "meter": ["meter", "./" * 4, meter_line],
        "scheme": ["scheme", "ABAB", *[CL.words_of(l)[-1] for l in q]],
        "song": ["song", EXAMPLE_BP, EXAMPLE_TXT],
        "chains": ["chains", quat],
        "graph": ["graph", quat],
        "internal": ["internal", some[0]],
        "density": ["density", quat],
        "weight": ["weight", short[0]],
        "qafiya": ["qafiya", quat],
        "cynghanedd": ["cynghanedd", "--lang=eng", short[0]],
        "prasa": ["prasa", "2", short[1], short[2]],
        "wiring": ["wiring"],
        "types": ["types", one, "--", two],
        # Pair ban screening (2026-08-18, the no-private-instruments
        # rule). Behavioural coverage lives in quality/test_screen.py —
        # this row is the dispatch-reachability claim only.
        "screen": ["screen", one, two],
        # Derived rhyme capacity (2026-08-18, density stage 1). Behavioural
        # coverage lives in quality/test_capacity.py — dispatch only here.
        "capacity": ["capacity", "--top=3"],
        "partition": ["partition", quat],
        "cycle": ["cycle", "7/8", "3+2+2"],
        "relations": ["relations", quat],
        "grid": ["grid", bp],
        "fit": ["fit", bp, "--subdivision", "2"],
        "function": ["function", bp],
        "refrain": ["refrain", "villanelle"],
        "brief": ["brief", quat, "ABAB"],
        "verify": ["verify", quat, quat, "ABAB"],
        "revise": ["revise", quat, "ABAB"],
        "readability": ["readability", quat],
        # The planning phase (2026-08-17). Behavioural coverage lives in
        # quality/test_plan.py — this row is the dispatch-reachability claim
        # only, same as every other verb's.
        "plan": ["plan", "--seed=7", "--lines=22"],
        # The seam (2026-08-28, M-154). Behavioural coverage is §44 below —
        # this row reaches the dispatch through the verb's own cheapest
        # honest answer, the no-seed refusal, because a full run here would
        # double §44's loop cost for a claim about reachability alone.
        "finish": ["finish", quat],
        # The pre-flight (M-302/M-303): dispatch reachability on the same bare
        # quatrain, which REFUSES for want of a --seed exactly as `finish`
        # does above -- the roster's job is "did not raise", and §60 carries
        # the verb's behaviour. Joined 2026-09-19, one CI run after the verb
        # itself: run 2266's §7 named it uncovered, which is this roster's
        # own census doing its job.
        "tryline": ["tryline", quat, "1", some[1]],
        # The human door (2026-09-01, M-195). Behavioural coverage is §49 —
        # this row is the dispatch-reachability claim on a bare quatrain,
        # which REFUSES its sectioning (no mark, no blank block: the M-72
        # rule) and exits 3, a work order rather than a failure.
        "recover": ["recover", quat],
    }
    return cases, quat, bp


def test_every_verb_runs():
    print("\n7. every dispatched verb runs, and none of them tracebacks")
    cases, quat, bp = _every_verb_fixture()
    missing = sorted(lh._dispatched_verbs() - set(cases))
    check("this test covers every verb main() dispatches",
          not missing, f"uncovered: {missing or 'none'}")
    bad = []
    # 3 JOINED (0, 2) HERE 2026-08-14 and it is `song`'s alone: 0 answered
    # clean, 2 REFUSED, 3 answered with a FLAG standing (§16 below argues the
    # code and pins all three). This set is "did not raise", so it has to
    # carry every code the dispatch can deliberately return -- and it must
    # NOT carry 1, because an uncaught exception is Python's own 1 and that
    # is the whole thing this line is checking for.
    for verb, argv in sorted(cases.items()):
        rc, out, err = run(*argv)
        if verb == "normalize-numbering":
            record = _machine_result(out)
            check("coordinate comparison executes and emits canonical declarations without grading",
                  rc == 0 and record.get("status") == "normalized"
                  and record.get("canonical_declarations") == {
                      "pronunciations": [], "numbering": "v2",
                      "groups": "1.T2,2.end", "returns": "3.line,4.line"})
        if "Traceback" in err or rc not in (0, 2, 3):
            bad.append(f"{verb} (rc {rc})")
    check(f"none of the {len(cases)} verbs raises",
          not bad, f"raised: {bad or 'none'}")
    # The specific one that did, and for how long: `blueprint.json` was
    # rewritten to the bar-grid shape and the OLD `check_song` read a
    # per-section `lines` count that shape deliberately does not have.
    # `wiring` called `song` wired the whole time, because it checks IMPORT
    # reachability and a KeyError is not an import. `song` was REBUILT
    # 2026-08-12 onto the same bar-grid/Reviser pipeline `brief` uses (see
    # `lyric_harness._print_brief_report`), so it no longer touches the old
    # schema at all.
    #
    # THE ROOT `blueprint.json` IS GONE -- DELETED 2026-08-14, and this
    # comment used to justify keeping it: "a THIRD, never-migrated schema ...
    # left alone here since migrating a dead schema nothing reads teaches
    # nothing a fresh fixture wouldn't". That argument rested on the file
    # being INERT and the file was not inert. `README.md` named it as the
    # documented FIRST command to run against the song layer, so the one
    # blueprint a new reader was told to open was the one blueprint no reader
    # in this repo can read -- and it crashed with an `AttributeError` naming
    # neither the file nor the field. Migrating it in place would have made a
    # SECOND demonstration blueprint that no suite exercises, which is how it
    # drifted through three schemas in the first place; the README now names
    # the fixture pair THIS function already runs, so the documented command
    # and the tested command are one command. The specimen survives as
    # `quality/fixtures/string_meter.blueprint.json`, where it is a defect
    # under test rather than a trap under a canonical name (§7b below,
    # `quality/test_grid.py` §11b, `quality/test_fit.py`).
    rc, out, err = run("song", EXAMPLE_BP, EXAMPLE_TXT)
    check("`song` on a real bar-grid blueprint runs the brief-report "
          "pipeline without a traceback, and REFUSES for want of a mandate "
          "rather than passing vacuously",
          "Traceback" not in err and "no mandate was declared" in out)


def test_the_four_blueprint_verbs_cannot_answer_differently():
    print("\n7b. one unreadable `meter`, four verbs, ONE answer — FIXED "
          "2026-08-14")
    # THE MEASUREMENT THIS REPLACES, taken at head before the fix, on the file
    # that was then this repo's root `blueprint.json`:
    #
    #   song     -> AttributeError: 'str' object has no attribute 'get'   rc 1
    #                 (quality/grid.py:480, via GR.song_from_blueprint)
    #   fit      -> AttributeError: 'str' object has no attribute 'get'   rc 1
    #                 (quality/fit.py:1404, via _cycle_of)
    #   grid     -> AttributeError: 'str' object has no attribute 'get'   rc 1
    #                 (lyric_harness.py:3423, via _grid_song)
    #   function -> AttributeError: 'str' object has no attribute 'get'   rc 1
    #                 (lyric_harness.py:3423, via _grid_song)
    #
    # Three separate frames raising the same opaque sentence, none of which
    # names the file, the section, or the field. `AttributeError` is outside
    # the `ValueError` family `main()` routes to `REFUSED — ...`/exit 2, so
    # every one of them was a traceback at exit 1: indistinguishable, to a
    # caller in a pipeline, from the harness being broken.
    #
    # WHAT IS PINNED HERE IS AGREEMENT, not just non-crashing. A refusal that
    # says one thing under `song` and another under `grid` is a worse defect
    # than a shared crash, because the operator then has to decide which verb
    # to believe about one file.
    bad = os.path.join(HERE, "fixtures", "string_meter.blueprint.json")
    seen = {}
    for verb, argv in (("grid", ["grid", bad]),
                       ("fit", ["fit", bad, "--subdivision", "2"]),
                       ("function", ["function", bad]),
                       ("song", ["song", bad, EXAMPLE_TXT, "ABAB"])):
        rc, out, err = run(*argv)
        first = next((l for l in out.splitlines() if "REFUSED" in l), "")
        seen[verb] = (rc, "Traceback" in err, first.strip())
    check("all four REFUSE at exit 2 — a refusal is not a pass and not a "
          "crash, and a caller in a pipeline has to be able to tell all "
          "three apart",
          all(v[0] == 2 and not v[1] and v[2] for v in seen.values()),
          {k: (v[0], v[1]) for k, v in seen.items()})
    check("and all four print the IDENTICAL refusal line — the property the "
          "shared `meter.section_meter` predicate exists to establish",
          len({v[2] for v in seen.values()}) == 1,
          sorted({v[2][:90] for v in seen.values()}))
    line = seen["song"][2]
    check("the refusal names the section, quotes the value it found, names "
          "its type, and shows the shape wanted",
          "'intro'" in line and '"4/4"' in line and "a string" in line
          and '"beats": 4' in line, line[:200])
    check("it does NOT claim the section declares no time signature — the "
          "section declares one on that very line, and a refusal that "
          "states a falsehood sends a writer to add a key that is already "
          "there",
          "no time signature" not in line, line[:200])
    check("the advice it gives is reachable: it asks for an edit to the "
          "file, and names no flag — `grep -n 'assume_meter\\|AssumedMeter' "
          "lyric_harness.py` returns nothing, so a message naming one would "
          "be a refusal with no exit",
          "assume_meter" not in line and "AssumedMeter" not in line
          and "rewrite that one field" in line)
    # The other half of the same property: a VALID blueprint is unchanged.
    rc, out, err = run("grid", EXAMPLE_BP)
    check("a blueprint whose meter IS an object still runs — the type check "
          "is a new refusal on a new input, not a new refusal on old ones",
          rc == 0 and "REFUSED" not in out and "Traceback" not in err)


def test_fallback_reaches_every_verb_ahead_of_the_verb_name():
    print("\n9. --fallback=high|low — a GLOBAL coordinate, reachable ahead of "
          "any verb, FIXED 2026-08-12")
    # Before this, quality.g2p.Fallback existed, was wired into
    # Lexicon.transcribe_word, and was tested at the Python API -- and there
    # was no way to reach it from the command line at all: `lex = Lexicon()`
    # at the top of main() never passed fallback=, for any verb.
    # ~~"viewest", "biggest"~~ (typed; 2026-12-08, "seeds, not typed
    # lines"): the last word of a drawn sung line that the dictionary does
    # not list and only the derived layers (`--fallback=high`: morphology,
    # elision) read, a drawn NON-WORD that only the letter layer
    # (`--fallback=low`) reads, and a drawn dictionary word to score them
    # against.
    _plain, _high = lh.Lexicon(), lh.Lexicon(fallback="high")

    def _derived_only(line):
        ws = CL.words_of(line)
        return (bool(ws) and ws[-1].isalpha() and ws[-1] not in CL.cmudict()
                and _plain.transcribe_word(ws[-1])[1]
                and not _high.transcribe_word(ws[-1])[1])
    _derived = CL.words_of(CL.lines(1, "test_verbs/§9 derived word",
                                    where=_derived_only)[0])[-1]
    _unlisted = CL.nonword("test_verbs/§9 unlisted word", length=7)
    _listed = CL.draw_words(1, "test_verbs/§9 listed word",
                            where=lambda w: w in CL.cmudict())[0]["word"]
    rc, out, _ = run("score", _derived, "--", _listed)
    check("without --fallback, a dictionary-derivable word still refuses",
          "WARNING out-of-vocabulary" in out and "NO_ANCHOR" in out,
          out.strip().splitlines()[0][:80])

    rc, out, _ = run("--fallback=high", "score", _derived, "--", _listed)
    check("with --fallback=high, ahead of the verb name, it reads",
          rc == 0 and "WARNING out-of-vocabulary" not in out
          and "NO_ANCHOR" not in out, out.strip()[:200])

    rc, out, _ = run("--fallback=high", "score", _unlisted, "--", _listed)
    check("--fallback=high stops short of the letter layer: a non-word "
          "still refuses",
          "WARNING out-of-vocabulary" in out and "NO_ANCHOR" in out,
          out.strip().splitlines()[0][:80])

    rc, out, _ = run("--fallback=low", "score", _unlisted, "--", _listed)
    check("with --fallback=low, the letter layer reads it",
          rc == 0 and "WARNING out-of-vocabulary" not in out
          and "NO_ANCHOR" not in out, out.strip()[:200])

    # ~~"cat", "hat"~~ (typed, 2026-12-08): any two words; the refusal is
    # about the fallback name.
    (_w1, _w2), = CL.draw_word_pairs(1, "test_verbs/§9 bogus fallback")
    rc, out, _ = run("--fallback=bogus", "score", _w1, "--", _w2)
    check("an undeclared value REFUSES with exit 2, not a KeyError traceback",
          rc == 2 and "'high' or 'low'" in out, out.strip()[:120])

    rc, out, err = run("--fallback=high", "brief", EXAMPLE_TXT, "--cliques",
                       f"--blueprint={EXAMPLE_BP}")
    check("the global flag and a verb-specific flag coexist on one line",
          rc == 0 and "Traceback" not in err, err.strip()[-200:] if err else "")


def test_readability_prints_what_the_fallback_invented():
    print("\n14. `readability` — WITH `--fallback`, what the falling refusal "
          "rate COST; WITHOUT it, nothing at all")
    # §9 above proves `--fallback` REACHES every verb. It does not ask what
    # the verb then SAYS about it, and on `readability` the answer was
    # nothing: the verb printed two counts (read / REFUSED over line ends)
    # and the flag's whole visible effect was the REFUSED count going down.
    # A reader watching a refusal rate fall from 16.74% to 3.47% on
    # corpus/song/eng_hall_william_barnes.txt is watching 8,784 LETTER-layer
    # readings arrive — phones no dictionary entry supplied, measured in
    # quality/test_g2p.py §10 as answering Shakespeare's own real refusals
    # wrong 50.0% of the time against 5.1% for the derived layers. Doctrine
    # 79's three counts are the only rendering in which the fall and its
    # price are both visible, and `quality/g2p.py` has had
    # `lexicon_three_counts`/`format_three_counts` to produce them.
    #
    # BOTH DIRECTIONS ARE PINNED, and the second is the one that matters as
    # much: this is an ADDITIVE fix, so with no `--fallback` the verb must
    # print exactly what it printed before — proved byte-identical against
    # HEAD on two corpus files, and pinned here as the strings simply not
    # being there. A gate that ever fired unconditionally would put a
    # `fallback 0` column and a word-token rate under every run of a verb
    # that was asked no such question (doctrine 20: a layer that was not
    # asked must not report as though it had been).
    import re
    d = tempfile.mkdtemp()
    txt = os.path.join(d, "fallback.txt")
    # One word per layer the counts itemise, so the middle column is
    # non-empty and the LETTER row specifically has something in it:
    # `viewest` is morphology, `o'er` is elision, `hypotenuse` is known gap
    # 1's own canary and reads at NO layer but `letter`. `to-night` is the
    # population case — `line_readability` calls that line end READABLE
    # because its LAST PIECE `night` reads, while `transcribe_word` refuses
    # the token whole, which is why the counts below the line-end pair are
    # not subtractable from it.
    # ~~"the angle of the hypotenuse" / "that thou viewest o'er the hill" /
    # "we walked the stubble field to-night" / "and every gate was still"~~
    # (typed; 2026-12-08, "seeds, not typed lines"): four drawn lines, the
    # first ending on a drawn NON-WORD where `hypotenuse` stood -- the one
    # line end the checks need refused without --fallback and read by the
    # letter layer with it. The other layers' words are named by no check.
    _l = CL.lines(4, "test_verbs/§14 readability", where=CL.filter_from(
        words="4-9", plain=True, is_readable=True))
    _w = CL.nonword("test_verbs/§14 readability/end", length=7)
    if _w in CL.cmudict() or _w[:-1] in CL.cmudict():
        raise AssertionError(f"PREMISE: the non-word {_w!r} is read")
    _l[0] = " ".join(_l[0].split()[:-1] + [_w])
    with open(txt, "w") as fh:
        fh.write("\n".join(_l) + "\n")

    def refused_line_ends(out):
        for l in out.splitlines():
            if "countable line ends" in l and "REFUSED" in l:
                return int(l.split("REFUSED")[1].split()[0])
        return None

    rc, off, _ = run("readability", txt)
    check("WITHOUT --fallback the verb is unchanged — no three counts, no "
          "word-token population, nothing about a layer nobody declared",
          rc == 0 and "three counts" not in off
          and "word tokens" not in off and "DO NOT SUBTRACT" not in off,
          (off.strip().splitlines() or ["(nothing)"])[-1][:110])
    check("and it still prints the two line-end counts it always printed",
          "countable line ends" in off and "by cause:" in off,
          (off.strip().splitlines() or ["(nothing)"])[-1][:110])

    rc, on, err = run("--fallback=low", "readability", txt)
    check("WITH --fallback=low the three counts appear, labelled WORD "
          "TOKENS and never summed (doctrine 79)",
          rc == 0 and "Traceback" not in err
          and "three counts (word tokens" in on
          and re.search(r"dictionary \d+\s+fallback \d+\s+REFUSED \d+", on),
          (on.strip().splitlines() or ["(nothing)"])[-1][:110])
    check("the middle column is ITEMISED BY LAYER and the letter layer is "
          "in it — the reading whose phones nothing attested",
          re.search(r"fallback=low, by layer:.*letter \d+", on)
          and "LETTER layer" in on
          and "no dictionary entry supplied" in on,
          (on.strip().splitlines() or ["(nothing)"])[-1][:110])
    check("the two populations are declared INCOMPATIBLE, in the output and "
          "not only in a comment, so a reader cannot subtract one from the "
          "other",
          "DO NOT SUBTRACT" in on and "LINE ENDS" in on
          and "WORD TOKEN" in on and "LAST PIECE" in on,
          (on.strip().splitlines() or ["(nothing)"])[-1][:110])

    # THE FINDING IN MINIATURE, on four lines: the flag lowers the printed
    # refusal count, and the block underneath names what bought the drop.
    # Asserted together rather than separately — either alone is a fact
    # about a string, and it is the PAIRING that is the reason this block
    # exists.
    a, b = refused_line_ends(off), refused_line_ends(on)
    letter = re.search(r"by layer:.*?letter (\d+)", on)
    check("the flag lowers the REFUSED line-end count AND the three counts "
          "name the letter-layer readings that paid for it",
          a is not None and b is not None and b < a
          and letter and int(letter.group(1)) > 0,
          f"line ends REFUSED {a} -> {b}; letter layer "
          f"{letter.group(1) if letter else 'ABSENT'}")


def test_the_fifteen_original_verbs_are_untouched():
    print("\n8. the additive claim — the spine still answers as it did")
    # ~~"fire", "desire"~~ (typed, 2026-12-08): a drawn pair that rhymes by
    # the dictionary.
    (_r1, _r2), = CL.draw_word_pairs(1, "test_verbs/§8 score rhyme",
                                     relation="rhyme")
    rc, out, _ = run("score", _r1, "--", _r2)
    check("`score` still reports fire/desire at 1.0",
          "1.0" in out, out.strip().splitlines()[0][:80])
    rc, out, _ = run("cycle", "7/8", "3+2+2")
    check("`cycle` still reads exact rationals",
          "7/8" in out and "pulse groups" in out)
    rc, out, _ = run("grid", EXAMPLE_BP)
    check("`grid` still runs after the loader was factored out from under it",
          rc == 0 and "sections 7  bars 16  lines 16" in out)
    check("`grid` reads the same uniformity and stanza-lock layer as before",
          "uniformity:" in out and "phrase profile:" in out)


def test_candidates_refuses_an_unreadable_query():
    print("\n10. `candidates` REFUSES an unreadable query instead of "
          "raising KeyError — FIXED 2026-08-13")
    # `CandidateEngine.candidates` returned TWO dict shapes: the success one
    # carrying `anchor_syllables`/`candidates`, and a no-anchor one carrying
    # only `error`/`oov`. The verb read `res['anchor_syllables']`
    # unconditionally, so EVERY out-of-vocabulary query -- the ones a writer
    # reaches a rhyme-candidate verb with in the first place -- died with
    # `KeyError: 'anchor_syllables'` six frames down. It was shipped, listed
    # in CLAUDE.md's command list, and covered by §7 above only because §7's
    # own case (`candidates desire 5`) happens to be a CMUdict word.
    #
    # The canary is not arbitrary: `hypotenuse` is the word this repo's OWN
    # known gap 1 names, so the verb crashed on the single example the
    # documentation tells a reader to try.
    # ~~"hypotenuse", "shiesty", "fire"/"desire"~~ (typed; 2026-12-08,
    # "seeds, not typed lines"): two drawn NON-WORDS no dictionary lists,
    # and a drawn dictionary word that has a rhyme in the song collection.
    _unread = [CL.nonword(f"test_verbs/§10 unread query {i}", length=7)
               for i in (1, 2)]
    (_query, _), = CL.draw_word_pairs(1, "test_verbs/§10 readable query")
    for word in (*_unread, ""):
        rc, out, err = run("candidates", word, "5", expect_rc=2)
        check(f"`candidates {word!r}` refuses and does not raise",
              rc == 2 and "Traceback" not in err and "KeyError" not in err
              and "REFUSED" in out,
              (err.strip().splitlines() or [""])[-1][:100])

    rc, out, err = run("candidates", _unread[0], "5")
    check("the refusal is charged to the DIALECT and says the field was "
          "never searched (doctrine 79/28 — not 'this word has no rhymes')",
          "not readable in the declared dialect" in out
          and "no rhymes" in out and "out-of-vocabulary" in out,
          out.strip()[:160])

    # Doctrine 48: the route out of the refusal is MECHANICAL, not prose.
    # The message names --fallback, so --fallback has to actually answer.
    rc, out, err = run("--fallback=low", "candidates", _unread[0], "3")
    check("the `--fallback` route the refusal names really reaches a field",
          rc == 0 and f"candidates for '{_unread[0]}'" in out
          and re.search(r"anchor [1-9]\d* syllable\(s\)", out),
          out.strip()[:120])

    # ...and a readable query is untouched: this is a refusal added, not a
    # capability removed.
    rc, out, _ = run("candidates", _query, "5")
    _rows = re.findall(r"^\s+\d\.\d{3}\s+(\S+)\s+[A-Z_+]+", out, re.M)
    check("a readable query still returns its field at exit 0, and the field "
          "holds a dictionary rhyme of it",
          rc == 0 and f"candidates for '{_query}'" in out
          and any(CL.end_key(w, "rhyme") == CL.end_key(_query, "rhyme")
                  for w in _rows),
          out.strip().splitlines()[0][:80])

    # The engine's return is now ONE shape, so no consumer can KeyError on
    # it — `quality/revise.py`'s `_field` escaped only by defensive `.get`.
    eng = lh.CandidateEngine(lh.Lexicon(), lh.Declaration())
    res = eng.candidates(_unread[0], 5)
    check("the no-anchor return carries every key the success return does",
          set(res) >= {"query", "anchor_syllables", "oov", "candidates"}
          and res["candidates"] == [] and res["anchor_syllables"] == 0
          and res["error"] == "no anchor", str(sorted(res)))


def test_relations_prints_the_search_burden_it_promises():
    print("\n11. `relations` actually RUNS its doctrine 56 disclosure — "
          "FIXED 2026-08-13")
    # `RL.search_burden(schema, stream)` takes two arguments. The verb called
    # `RL.search_burden(st)` with one, inside `except Exception: burden =
    # None`, and `None` renders as the clause simply not being printed. So
    # the paragraph claimed "`search_k` is now consumed" while the code that
    # consumes it had never executed, on any input, and the bare handler is
    # exactly why nothing said so: a TypeError from a programming error and a
    # legitimate capability gap were being treated as the same event.
    d = tempfile.mkdtemp()
    quat = os.path.join(d, "q.txt")
    with open(quat, "w") as fh:
        # ~~"The river took the bridge at dawn" / "and no one saw the water
        # again" / "the cattle waded through the silt" / "past every fence
        # the county rebuilt"~~ (typed; 2026-12-08): four drawn lines.
        fh.write("\n".join(CL.lines(4, "test_verbs/§11 relations",
                                    where=CL.filter_from(
                                        words="5-9", plain=True,
                                        is_readable=True))) + "\n")

    rc, out, err = run("relations", quat)
    check("`relations` runs clean", rc == 0 and "Traceback" not in err,
          err.strip()[-160:] if err else "")
    check("the burden clause is PRESENT, not silently dropped",
          "member span(s) over" in out and "mean_k" in out,
          [l for l in out.splitlines() if "EVIDENCE" in l][:1])

    import re
    m = re.search(r"here (\d+) member span\(s\) over (\d+) firing "
                  r"schema\(s\), (\d+) of them reached by a search over "
                  r"more than one hypothesis; heaviest '([^']+)' at "
                  r"mean_k ([\d.]+), max_k (\d+)", out)
    check("the clause carries real numbers, not a formatting change",
          m is not None and int(m.group(1)) > 0 and int(m.group(2)) > 0,
          m.group(0)[:140] if m else "clause did not parse")
    if m:
        check("doctrine 56 is answered rather than asserted: this text's "
              "counts ARE search-obtained, and the heaviest schema is NAMED",
              int(m.group(3)) > 0 and float(m.group(5)) > 1.0,
              f"{m.group(4)} mean_k {m.group(5)} max_k {m.group(6)}, "
              f"{m.group(3)}/{m.group(1)} spans searched")

    # A schema filter that fires NOTHING has no burden to report, and the
    # sentence degrades to its pre-clause form rather than printing a zero
    # that would read as "the search was free" (doctrine 28).
    #
    # THE FIXTURE VALUE MOVED, and the reason is the distinction this case
    # was accidentally collapsing. It was `--schema=zzz-no-such-schema`,
    # which is a filter that matches NO SCHEMA AT ALL — a different event
    # from a filter that selects real schemas none of which fire, and since
    # 2026-08-14 it REFUSES at exit 2 rather than printing `schemas finding
    # something: 0` in a genuine null's shape (§15). `prasa` is the case this
    # check has always meant: it selects real schemas, they run, and nothing
    # in an English quatrain answers them.
    rc, out2, _ = run("relations", quat, "--schema=prasa")
    check("with nothing firing, the clause is absent rather than faked",
          rc == 0 and "member span(s) over" not in out2
          and "reports the hypotheses per locus" in out2,
          [l for l in out2.splitlines() if "schemas finding" in l][:1])

    # The call site and the callee are pinned to each other. An arity that
    # drifts again fails HERE rather than reappearing as a missing clause.
    import inspect
    from quality import relations as RL
    check("`search_burden` still takes (schema, stream) — the call site is "
          "pinned to the signature, not to a bare except",
          list(inspect.signature(RL.search_burden).parameters) ==
          ["schema", "stream"],
          str(inspect.signature(RL.search_burden)))


def test_blueprint_mismatch_refuses_on_every_verb():
    print("\n13. a blueprint that does not match the draft REFUSES on all "
          "four verbs, not one — FIXED 2026-08-13")
    # `Reviser._meter_findings` correlates blueprint placements to draft
    # lines BY POSITION, and raises on a length mismatch rather than
    # silently misaligning every line after the first difference. That
    # raise is right and its wording is deliberate. What was wrong is where
    # it CAME OUT: `song` wrapped the call in a private `except ValueError`
    # and printed `REFUSED — {e}` at exit 2, and `brief`, `verify` and
    # `revise` — which reach the identical method through the identical
    # `_print_brief_report` — printed six frames of traceback and exited 1.
    # One user mistake, two answers, decided by which verb was typed.
    #
    # Same family as §10's `candidates` KeyError: a user-facing verb
    # tracebacking where its sibling refuses cleanly. Louder, and therefore
    # NOT findable by §7 above — §7 asserts `rc in (0, 2)` and no traceback,
    # and every one of its blueprint cases hands the verb a blueprint whose
    # line count already matches its draft, which is the one input on which
    # this defect cannot fire.
    # ~~"The river took the bridge at dawn" / "and no one saw the water
    # again" / "the cattle waded through the silt" / "past every fence the
    # county rebuilt"~~ and the matching blueprint's ~~"The river"~~ /
    # ~~"the river"~~ title and hook (typed; 2026-12-08): drawn.
    q4 = CL.lines(4, "test_verbs/§13 blueprint mismatch", where=CL.filter_from(
        words="5-9", plain=True, is_readable=True))
    d = tempfile.mkdtemp()
    quat = os.path.join(d, "q.txt")
    with open(quat, "w") as fh:
        fh.write("\n".join(q4) + "\n")
    # EXAMPLE_BP declares 16 lines; the draft above is 4. Nothing about the
    # draft is wrong — it is a perfectly good quatrain — so the refusal has
    # to be about the PAIR, which is what makes naming both sides the whole
    # of the fix (doctrine 79).
    n_bp = len(json.load(open(EXAMPLE_BP))["lines"])
    check("the fixture blueprint really does declare a different count "
          "than the draft, or this section tests nothing",
          n_bp == 16, f"blueprint lines {n_bp}, draft lines 4")

    cases = {
        "brief": ["brief", quat, "ABAB", f"--blueprint={EXAMPLE_BP}"],
        "verify": ["verify", quat, quat, "ABAB", f"--blueprint={EXAMPLE_BP}"],
        "revise": ["revise", quat, "ABAB", f"--blueprint={EXAMPLE_BP}"],
        "song": ["song", EXAMPLE_BP, quat, "ABAB"],
    }
    heads = {}
    for verb, argv in cases.items():
        rc, out, err = run(*argv, expect_rc=2)
        first = next((l.strip() for l in out.splitlines()
                      if "REFUSED" in l), "")
        heads[verb] = first
        check(f"`{verb}` REFUSES the mismatch instead of raising",
              rc == 2 and "Traceback" not in err
              and first.startswith("REFUSED — blueprint declares 16 line(s), "
                                   "4 were handed to the loop"),
              (err.strip().splitlines() or [first or "(nothing)"])[-1][:110])

    # ONE SHAPE, NOT FOUR. `song` already refused; the defect was that the
    # other three did something else. Asserting each verb's message against
    # a literal separately would still pass if a later change gave one of
    # them its own wording, so the identity across verbs is asserted
    # directly — that is the property "do not invent a second refusal
    # shape" actually names.
    check("all four print the IDENTICAL refusal line — one shape, reached "
          "from four verbs",
          len(set(heads.values())) == 1 and heads["song"],
          f"{len(set(heads.values()))} distinct: "
          f"{sorted(set(v[:60] for v in heads.values()))}")

    # DOCTRINE 79: the refusal names WHICH SIDE DECLARED WHAT. The library's
    # own message carries both counts and neither path, correctly — it never
    # saw a command line. Without the paths a caller holding "16 vs 4" has
    # two files open and no way to tell which one to edit, which is the
    # difference between a refusal and a complaint.
    def refusal_block(out):
        """Everything the verb printed AFTER the REFUSED line.

        Scoped deliberately: `_say_blueprint()` prints `NO SUBDIVISION
        DECLARED` and the blueprint path on the line ABOVE, so a bare
        `"DECLARED" in out and EXAMPLE_BP in out` passes on the UNFIXED
        harness against a disclosure about an entirely different coordinate.
        Caught by running this section against the pre-fix harness and
        reading which checks passed, which is the only way that class of
        false pass ever shows up.
        """
        ls = out.splitlines()
        i = next((n for n, l in enumerate(ls) if "REFUSED" in l), None)
        return "\n".join(ls[i + 1:]) if i is not None else ""

    rc, out, _ = run("brief", quat, "ABAB", f"--blueprint={EXAMPLE_BP}")
    blk = refusal_block(out)
    check("the refusal names the file that DECLARED 16 and labels it the "
          "declaration (doctrine 79)",
          "DECLARED" in blk and EXAMPLE_BP in blk, blk[:200] or "(no block)")
    check("and the file that was HANDED IN, so the caller can fix it "
          "without reading source",
          "HANDED IN" in blk and quat in blk, blk[:200] or "(no block)")
    rc, out, _ = run("verify", quat, quat, "ABAB",
                     f"--blueprint={EXAMPLE_BP}")
    blk = refusal_block(out)
    check("`verify` names BOTH of its drafts — it was handed two, and "
          "either could be the wrong length",
          blk.count("HANDED IN") == 2 and "BEFORE" in blk and "AFTER" in blk,
          blk[:200] or "(no block)")

    # THE SWEEP'S OTHER HALF. `song`'s private handler started AFTER its own
    # `grid.song_from_blueprint` call, so it was strictly narrower than it
    # looked: a blueprint `song` could not PARSE escaped the very verb that
    # was supposed to be the one that refused. Moving the handler onto the
    # shared `try` covers the loader too. These are the same user mistake
    # one step earlier — a wrong or malformed file named as the blueprint.
    bad = {}
    b = json.load(open(EXAMPLE_BP))
    b["lines"] = b["lines"][:4]
    import copy
    v = copy.deepcopy(b)
    v["lines"][0]["duration"] = "x"
    bad["line duration must be a finite exact number"] = v
    v = copy.deepcopy(b)
    v["sections"][0]["meter"] = {"beats": 4, "unit": 4, "groups": [3, 3]}
    bad["meter groups must sum to the declared beats"] = v
    for phrase, obj in bad.items():
        with tempfile.NamedTemporaryFile("w", suffix=".json",
                                         delete=False) as fh:
            json.dump(obj, fh)
            p = fh.name
        try:
            for verb, argv in (("brief", ["brief", quat, "ABAB",
                                          f"--blueprint={p}"]),
                               ("song", ["song", p, quat, "ABAB"])):
                rc, out, err = run(*argv, expect_rc=2)
                check(f"`{verb}` refuses a blueprint it cannot read "
                      f"({phrase!r})",
                      rc == 2 and "Traceback" not in err and phrase in out
                      and _machine_result(out).get("status") == "refused"
                      and phrase in _machine_result(out).get("refusal", ""),
                      _machine_result(out).get("refusal", err)[:160])
        finally:
            os.unlink(p)

    # THE BOUNDARY OF THE FIX, PINNED SO WIDENING IT IS A DECISION. The
    # handler catches `ValueError` and deliberately not `KeyError`: a
    # section missing `bars` raises `KeyError: 'bars'`, which at this frame
    # is indistinguishable from `KeyError: 'anchor_syllables'` — a REAL
    # defect in this spine (§10) that was found precisely because it
    # escaped. So this does NOT assert that the KeyError case tracebacks
    # (a later session may give it a proper refusal, and should); it
    # asserts that nobody closes it by widening the handler, which would
    # hand a caller a "refusal" whose entire content is a quoted dict key
    # and name neither what is wrong nor which file it is in.
    b2 = json.loads(json.dumps(b))
    b2["sections"][0].pop("bars", None)
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     delete=False) as fh:
        json.dump(b2, fh)
        keyless = fh.name
    try:
        rc, out, err = run("brief", quat, "ABAB", f"--blueprint={keyless}")
        check("a missing blueprint field is never answered with a bare "
              "`REFUSED — 'bars'` that names nothing (doctrine 79)",
              "REFUSED — 'bars'" not in out,
              out.strip().splitlines()[-1][:100] if out.strip() else "-")
    finally:
        os.unlink(keyless)

    # A REFUSAL ADDED, NOT A CAPABILITY REMOVED — the control on the fix.
    # A blueprint whose count MATCHES still runs the meter layer to exit 0,
    # so the handler cannot be passing by swallowing the working case.
    bp = os.path.join(d, "bp.json")
    with open(bp, "w") as fh:
        json.dump({
            "title": " ".join(CL.words_of(q4[0])[:2]).capitalize(),
            "hooks": [" ".join(CL.words_of(q4[0])[:2])],
            "sections": [
                {"name": "a", "bars": 4, "start_bar": 1, "function": "verse",
                 "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}},
                {"name": "b", "bars": 4, "start_bar": 5, "function": "verse",
                 "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
            "lines": [
                {"text": q4[0], "bar": 1,
                 "beat": 1, "duration": 4, "section": "a"},
                {"text": q4[1], "bar": 2,
                 "beat": 1, "duration": 4, "section": "a"},
                {"text": q4[2], "bar": 5,
                 "beat": 1, "duration": 4, "section": "b"},
                {"text": q4[3], "bar": 6,
                 "beat": 1, "duration": 4, "section": "b"}]}, fh)
    rc, out, err = run("brief", quat, "ABAB", f"--blueprint={bp}")
    check("a MATCHING blueprint still runs the meter layer at exit 0",
          rc == 0 and "REFUSED" not in out and "BLUEPRINT:" in out,
          out.strip().splitlines()[0][:100] if out.strip() else "-")


def test_qafiya_reads_a_file_the_way_every_other_verb_does():
    print("\n14. `qafiya FILE` reads sung text, and a tie is disclosed")
    # THE `open()` BRANCH OF THIS VERB HAD NO TEST AT ALL, which is why four
    # sweeps missed it: §7 runs `qafiya` on a LIST of lines, and
    # `quality/test_readability.py` calls `check_qafiya` with a two-element
    # list. Neither touches the path the verb takes when handed a filename,
    # and that path was the last reader in lyric_harness.py that scored
    # APPARATUS AS SUNG TEXT -- blank-filtered only, no `is_apparatus_line`,
    # no `encoding="utf-8"`.
    # ~~"the cattle waded through the silt" / "past every fence the county
    # rebuilt" / "the summer left the garden wilt" / "and slept beneath the
    # wall he built"~~, ~~"past every fence the county’s rebuilt"~~ and the
    # tie quatrain ~~"The river took the bridge at dawn" / "and no one saw
    # the water again" / "the cattle waded through the silt" / "past every
    # fence the county rebuilt"~~ (typed; 2026-12-08, "seeds, not typed
    # lines"): drawn. The apparatus rows are what the reader must drop, and
    # stay. Lines are lower-cased so the end word prints as `words_of` reads.
    plain = CL.filter_from(words="5-9", plain=True, is_readable=True)
    sung = [l.lower() for l in CL.lines(4, "test_verbs/§14 qafiya", where=plain)]
    with tempfile.TemporaryDirectory() as d:
        appar = os.path.join(d, "appar.txt")
        with open(appar, "w", encoding="utf-8") as fh:
            fh.write("# author: A. Nonymous (1725-1807)\n"
                     "# source: GITenberg/Some-Book_33180 33180.n.txt "
                     "md5 5243a8d61b256db494f8315502b18819\n"
                     "# songs: 10\n"
                     "\n"
                     "--- TITLE: The river\n"
                     "[VERSE 1]\n" + "".join(l + "\n" for l in sung))
        rc, out, err = run("qafiya", appar)
        endwords = re.findall(r"^  L\d+ \(([^)]*)\):", out, re.M)
        check("`qafiya FILE` judges the four SUNG lines, not the apparatus",
              rc == 0 and "Traceback" not in err and len(endwords) == 4,
              f"judged {len(endwords)}: {endwords}")
        check("no provenance header, title or section marker is scored as "
              "a rhyme word",
              endwords == [CL.words_of(l)[-1] for l in sung],
              f"got {endwords} -- the bare reader reported 'Nonymous', "
              f"'b' (a fragment of the md5), 'songs', 'river' and 'VERSE', "
              f"and charged an `ita` repeat against the checksum")
        # NOT a source grep: run the verb with the locale that breaks it.
        # 169 of the `corpus/song/*.txt` files carry non-ASCII bytes, and a
        # bare `open()` decodes by locale -- so under `LC_ALL=C` this verb
        # raised UnicodeDecodeError on every one of them. Every verb that
        # reads lyric text is checked, because `qafiya` was not the only one.
        nonascii = os.path.join(d, "utf8.txt")
        with open(nonascii, "w", encoding="utf-8") as fh:
            # two drawn lines, each holding a character outside ASCII
            fh.write("\n".join(CL.lines(2, "test_verbs/§14 qafiya/utf8",
                                        where=lambda l: any(ord(c) > 127
                                                            for c in l)))
                     + "\n")
        cenv = dict(os.environ, LC_ALL="C", LANG="C",
                    PYTHONCOERCECLOCALE="0", PYTHONUTF8="0")
        for verb in ("qafiya", "relations"):
            p = subprocess.run([sys.executable, "lyric_harness.py",
                                verb, nonascii], cwd=ROOT, env=cenv,
                               capture_output=True, text=True, timeout=CLI_TIMEOUT_SECONDS)
            check(f"`{verb}` reads UTF-8 under a C locale, not by locale",
                  "UnicodeDecodeError" not in p.stderr,
                  p.stderr.strip().splitlines()[-1][:90]
                  if p.stderr.strip() else "-")

        # The guard `partition` uses, for the reason `partition` uses it: the
        # documented usage is `qafiya FILE|L...`, so ONE argument that is not
        # a path is a LINE. It used to be `open()`ed and raise FileNotFound.
        one = CL.lines(1, "test_verbs/§14 qafiya/one", where=plain)[0].lower()
        rc, out, err = run("qafiya", one)
        check("a single bare LINE is a line, not a missing filename",
              rc == 0 and "FileNotFoundError" not in err
              and f"({CL.words_of(one)[-1]})" in out,
              f"rc {rc} -- {err.strip().splitlines()[-1][:80] if err.strip() else out[:80]}")

    # Doctrine 66. `max(set(vals), key=vals.count)` broke a tie by SET
    # ITERATION ORDER, which PYTHONHASHSEED salts: the same command on
    # `corpus/song/eng_hymn_newton.txt` returned rawi D, R, R, D, D under
    # seeds 0-4. 23 of the 143 `corpus/song/eng_*.txt` files leave some
    # profile slot tied once the reader above is fixed.
    #
    # The tie is two drawn rhyme pairs whose end words close a stressed
    # final syllable on two different last sounds (~~'N'~~ for dawn/again,
    # ~~'T'~~ for silt/rebuilt): PREMISE, by the dictionary, two lines offer
    # each rawi and neither wins.
    ph = lambda l: CL.cmudict()[CL.words_of(l)[-1]]
    pairs = [p for p in CL.draw_pairs(8, "test_verbs/§14 qafiya/tie", "rhyme",
                                      where=plain)
             if not ph(p[0])[-1][-1].isdigit()
             and [x for x in ph(p[0]) if x[-1].isdigit()][-1][-1] in "12"]
    tied = pairs[0] + next(p for p in pairs if ph(p[0])[-1] != ph(pairs[0][0])[-1])
    rawi = [ph(tied[0])[-1], ph(tied[2])[-1]]
    with tempfile.TemporaryDirectory() as d:
        tie = os.path.join(d, "tie.txt")
        with open(tie, "w", encoding="utf-8") as fh:
            fh.write("\n".join(tied) + "\n")
        seen = set()
        for seed in ("0", "1", "2", "3", "4"):
            env = dict(os.environ, PYTHONHASHSEED=seed)
            p = subprocess.run([sys.executable, "lyric_harness.py",
                                "qafiya", tie], cwd=ROOT, env=env,
                               capture_output=True, text=True, timeout=CLI_TIMEOUT_SECONDS)
            seen.add(p.stdout)
        check("five PYTHONHASHSEEDs give ONE answer, byte for byte",
              len(seen) == 1,
              f"{len(seen)} distinct outputs -- a tie broken by iterating a "
              f"set is a result that does not reproduce")
        out = seen.pop()
        check("and the tie is DISCLOSED, not silently broken",
              "TIED:" in out and "does not establish rawi" in out
              and f"'{rawi[0]}'" in out and f"'{rawi[1]}'" in out,
              "doctrines 20/28: 'the text does not determine a single rawi' "
              "is a real answer and must not be collapsed into a coin flip")


def test_no_broad_exception_handler_hides_a_call():
    print("\n12. the mechanism that hid it: broad handlers in the spine")
    # Doctrine 48. `except Exception` around a call is how an arity bug
    # survives: the TypeError and the legitimate failure the handler was
    # written for are indistinguishable at runtime, so the feature silently
    # never runs and NOTHING reports it. This counts them so a new one is a
    # visible decision rather than a thing a later session discovers.
    import ast
    src = open(os.path.join(ROOT, "lyric_harness.py")).read()
    broad = []
    rollback = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.ExceptHandler):
            if node.type is None or (isinstance(node.type, ast.Name)
                                     and node.type.id in ("Exception",
                                                          "BaseException")):
                # Straight-line rollback followed by a bare re-raise cannot
                # swallow the failure. Returning or branching is not exempt.
                propagates = (isinstance(node.body[-1], ast.Raise)
                              and node.body[-1].exc is None
                              and node.body[-1].cause is None
                              and all(isinstance(s, (ast.Expr, ast.Assign))
                                      for s in node.body[:-1]))
                (rollback if propagates else broad).append(node.lineno)
    bare = [n.lineno for n in ast.walk(ast.parse(src))
            if isinstance(n, ast.ExceptHandler) and n.type is None]
    check("no BARE `except:` anywhere in the spine",
          not bare, f"bare handlers at {bare or 'none'}")
    # ONE remains, and it is declared: `_print_brief_report`'s span lookup
    # reads `Reviser._matrix`, a PRIVATE, and is documented to degrade to
    # silence if `quality/revise.py` is refactored underneath it. It was
    # probed across `brief` (letter scheme, --cliques, --groups=,
    # --returns=), `song`, `verify` and `revise` on 2026-08-13 and fired on
    # none of them, so there is no proof it hides anything — it is pinned
    # here rather than removed on suspicion.
    check("broad handlers that can suppress failures: exactly the declared span-lookup fallback",
          len(broad) == 1, f"at lines {broad}")
    check("both journal rollback handlers re-raise every failure after restoring state",
          len(rollback) == 2, f"at lines {rollback}")


def _md5(s):
    import hashlib
    return hashlib.md5(s.encode()).hexdigest()


def test_no_flag_silently_changes_a_measurement():
    """15. A FLAG VALUE THE HARNESS DOES NOT HAVE MUST NOT CHANGE A NUMBER.

    Three flags did, all three at exit 0, and each was found the same way:
    by running the verb with a value that is not in its vocabulary and
    DIFFING the output against the run with no flag at all.

      * `scheme --profile bogus` — `PROFILES.get()` returned the default
        weights, so the run was BYTE-IDENTICAL to no flag while `--profile
        assonance` moved the violation count on the same four words.
        `PROFILES["full"]` was ALSO `None`, so an unrecognised name was not
        even distinguishable from the legitimate `full` inside `score()`.
      * `fit --isochronous=true` (and the typo `--isochronus`) — a bare
        presence flag standing between two flags that take values, so the
        `=` spelling is the natural guess and was silently NOT the flag: 16
        `NO_SETTING` refusals came back and the report named isochrony
        nowhere at all.
      * `relations --schema=bogus` — a substring filter that matched nothing
        printed `schemas finding something: 0   refusing...: 0`, the same
        shape as a genuine null, between the two paragraphs telling a reader
        how to interpret exactly those counts.

    What each check asserts is the pair doctrine 20 keeps apart: the bad
    value REFUSES (exit 2, vocabulary named), and the coordinate is STATED in
    the report whether it was declared or not — because a run whose
    comparator is non-default and does not say so is doctrine 1 broken in the
    rendering, and no exit code fixes that half.
    """
    print("\n15. no flag silently changes a measurement — the three Tier-1 "
          "silent degradations, FIXED 2026-08-14")

    # ---- 1. scheme --profile ------------------------------------------
    # ~~["dawn", "again", "silt", "rebuilt"]~~ (typed; 2026-12-08): a drawn
    # assonance pair and a drawn rhyme pair. PREMISE: L1/L2 are the first
    # drawn pair sharing their stressed vowels without rhyming, so the two
    # profiles weigh them apart.
    a1, a2 = next(p for p in CL.draw_word_pairs(
        8, "test_verbs/§15 profile/assonance", "assonance")
        if CL.end_key(p[0], "rhyme") != CL.end_key(p[1], "rhyme"))
    quatrain = [a1, a2, *CL.draw_word_pairs(1, "test_verbs/§15 profile/rhyme",
                                            "rhyme")[0]]

    rc_none, none_out, _ = run("scheme", "ABAB", *quatrain)
    rc_ass, ass_out, _ = run("scheme", "ABAB", "--profile", "assonance",
                             *quatrain)
    def pair_measurements(text):
        return {m.group(1, 2, 3): (float(m.group(4)), m.group(5))
                for m in re.finditer(r"L(\d+)-L(\d+) \(([^)]+)\): ([0-9.]+)  (\w+)", text)}
    default_pairs = pair_measurements(none_out)
    assonance_pairs = pair_measurements(ass_out)
    check("the profile is a REAL comparator on this input — the two runs "
          "disagree, which is what makes silence about it a defect",
          rc_none == 0 and rc_ass == 0
          and len(default_pairs) == len(assonance_pairs) == 6
          and default_pairs.keys() == assonance_pairs.keys()
          and default_pairs != assonance_pairs
          and default_pairs.get(("1", "2", f"{a1}/{a2}"), (None,))[0]
          != assonance_pairs.get(("1", "2", f"{a1}/{a2}"), (None,))[0],
          f"actual pair measurements {default_pairs} vs {assonance_pairs}")

    rc, out, err = run("scheme", "ABAB", "--profile", "bogus", *quatrain)
    check("an undeclared profile REFUSES at exit 2 and NAMES the vocabulary "
          "— it used to be byte-identical to no flag at all",
          rc == 2 and "REFUSED" in out and "assonance" in out
          and "full" in out and "rawi" in out and "Traceback" not in err,
          (out.strip().splitlines() or [""])[0][:120])

    check("the profile is PRINTED on every run, declared or not (doctrine "
          "1 in the rendering) — nothing in this report named it before",
          "profile: NONE DECLARED" in none_out
          and "profile: assonance" in ass_out)

    # `full` is a DECLARED name whose value is the Declaration's own weights.
    # It must be accepted, must be named in the report, and must NOT be the
    # value an unknown name lands on — which is what `PROFILES["full"] is
    # None` made it.
    rc_full, full_out, _ = run("scheme", "ABAB", "--profile", "full",
                               *quatrain)
    check("`full` is accepted and NAMED, and its numbers match the "
          "undeclared run because it IS the Declaration's own weights",
          rc_full == 0 and "profile: full" in full_out
          and _md5(_strip_profile_line(full_out))
          == _md5(_strip_profile_line(none_out)))

    for spelling in (("--profile=assonance",), ("--profile", "assonance")):
        rc, out, err = run("scheme", "ABAB", *quatrain, *spelling)
        check(f"{' '.join(spelling)} is read AFTER the lines too — it used "
              f"to fall into the line list and die on an AssertionError",
              rc == 0 and "profile: assonance" in out
              and "Traceback" not in err,
              (err.strip().splitlines() or [""])[-1][:100])
    rc, out, err = run("scheme", "ABAB", "--profile=assonance", *quatrain)
    check("and the `=` spelling every sibling flag accepts is the flag here "
          "too, in first position",
          rc == 0 and "profile: assonance" in out
          and "Traceback" not in err)

    # ---- 2. fit --isochronous -----------------------------------------
    rc_off, off, _ = run("fit", EXAMPLE_BP, "--subdivision", "2")
    rc_on, on, _ = run("fit", EXAMPLE_BP, "--subdivision", "2",
                       "--isochronous")
    check("isochrony is a REAL coordinate on this fixture — declaring it "
          "clears 16 NO_SETTING refusals",
          rc_off == 0 and rc_on == 0 and "NO_SETTING" in off
          and "NO_SETTING" not in on,
          [l for l in off.splitlines() if "REFUSED, by cause" in l][:1])
    check("the coordinate is PRINTED either way, in the same house style as "
          "the `subdivision:` line beside it — isochrony was named NOWHERE "
          "in this report",
          "isochrony: NONE DECLARED" in off
          and "isochrony: ASSUMED, DECLARED" in on)

    rc, out, err = run("fit", EXAMPLE_BP, "--subdivision", "2",
                       "--isochronous=true")
    check("`--isochronous=true` REFUSES at exit 2 — it used to be silently "
          "not the flag, restoring all 16 refusals",
          rc == 2 and "REFUSED" in out and "takes NO value" in out
          and "Traceback" not in err,
          (out.strip().splitlines() or [""])[0][:120])

    rc, out, err = run("fit", EXAMPLE_BP, "--subdivision", "2",
                       "--isochronus")
    check("and the one-letter typo `--isochronus` REFUSES too, naming the "
          "flags this verb has — an unknown flag is not an ignorable one",
          rc == 2 and "REFUSED" in out and "--isochronous" in out
          and "--subdivision" in out,
          (out.strip().splitlines() or [""])[0][:120])

    # ---- 3. relations --schema= ---------------------------------------
    # 77 -> 78 SCHEMAS, 2026-09-16: M-40 declared `chain rhyme (interlocking
    # scheme)`. These three counts are the DENOMINATOR this section exists to
    # protect -- a filter that silently changes the population the two counts
    # below it are taken over is the defect -- so they are pinned to the real
    # registry size and move with it deliberately, in the commit that moves it.
    # 78 -> 80, 2026-10-30 (`MISSING.md` M-323): `internal assonance` and
    # `internal consonance`; neither name contains 'rhyme', so the filtered
    # selection below keeps its count and only the denominator moves.
    # REPINNED 2026-11-22 (owner's ruling: the declared trite pairs come
    # out, and `trite rhyme` with them): ~~80~~ 79 in all three. `trite
    # rhyme` contains 'rhyme', so the filtered selection moves too, 37 -> 36;
    # no check here pins that count.
    rc_all, allout, _ = run("relations", EXAMPLE_TXT)
    check("the unfiltered run states that NO filter was declared, and over "
          "how many schemas the two counts below it were taken",
          rc_all == 0 and "schema filter: NONE DECLARED" in allout
          and "79 schemas asked" in allout)

    rc, out, _ = run("relations", EXAMPLE_TXT, "--schema=rhyme")
    check("a filter that matches states HOW MANY of the registry it "
          "selected — `found`/`refused` are counts over a POPULATION and "
          "the flag silently changed the denominator",
          rc == 0 and "schema filter: 'rhyme'" in out
          and "of 79 schemas asked" in out,
          [l for l in out.splitlines() if "schema filter" in l][:1])

    rc, out, err = run("relations", EXAMPLE_TXT, "--schema=bogus")
    # The count line and the two interpretation paragraphs around it are the
    # thing that must not be printed — a `0   0` between two paragraphs about
    # how to read these counts is exactly what a genuine null looks like.
    # (The refusal QUOTES the count line to say what it is refusing to print,
    # so the assertion is on the report body, not on the substring.)
    check("a filter matching NOTHING REFUSES at exit 2 instead of printing "
          "`schemas finding something: 0`, which is a null's shape",
          rc == 2 and out.lstrip().startswith("REFUSED")
          and "matched 0 of 79" in out
          and "TWO THINGS THESE COUNTS ARE NOT" not in out
          and "refusing on a capability" not in out
          and "Traceback" not in err,
          (out.strip().splitlines() or [""])[0][:120])
    # The vocabulary is WORD-WRAPPED, so a schema name can straddle a line
    # break: adding `chain rhyme (interlocking scheme)` pushed this list along
    # by two tokens and split `perfect\n      rhyme` across two lines, which
    # is how this check went red without the refusal losing a single name.
    # The claim is that the names are THERE, not that the wrapper broke the
    # line somewhere particular, so the haystack is whitespace-normalised
    # first -- the assertion still demands both names and is no weaker for
    # not being hostage to the wrap column.
    flat = " ".join(out.split())
    check("and the refusal NAMES the vocabulary it would have accepted",
          "perfect rhyme" in flat and "alliteration" in flat)


def _strip_profile_line(out):
    """The `scheme` report minus its own `profile:` disclosure line.

    Needed by exactly one check: `--profile full` and no flag at all must
    produce the same MEASUREMENT (that is what `full` means) and must NOT
    produce the same REPORT (that is the fix). Comparing them requires
    removing the one line that is allowed to differ.
    """
    return "\n".join(l for l in out.splitlines()
                     if not l.strip().startswith("profile:"))


def test_every_flag_value_refuses_in_one_shape():
    """16. THE REFUSAL SHAPE IS ONE SHAPE, ON EVERY FLAG.

    `--fallback=high|low` validated and exited 2 with a named message from
    the day it was written. Seven other flag values refused correctly and did
    it as an UNCAUGHT EXCEPTION — traceback, exit 1 — so one user mistake had
    two answers depending on which flag was typed, and a pipeline could not
    tell either of them from a crash in the spine. The MESSAGES were never
    the problem; every one of these already named its own vocabulary. The
    shape and the exit code were.
    """
    print("\n16. one refusal shape for every flag value — `REFUSED …`, exit "
          "2, vocabulary named")
    # ~~cat / hat~~, ~~"the cattle waded"~~ and ~~"the lamp is burning on the
    # window sill" / "the river keeps on moving past the mill"~~ (typed;
    # 2026-12-08): a drawn rhyme pair (`--voices` reports RHYME on it), a
    # drawn short line and a drawn rhyming couplet. `y cwch` is Welsh: kept.
    (cat, hat), = CL.draw_word_pairs(1, "test_verbs/§16 flags/pair", "rhyme")
    cases = [
        ("--fallback (the model the rest copy)",
         ("--fallback=bogus", "score", cat, "--", hat), "'high' or 'low'"),
        ("types --lang=",
         ("types", cat, "--", hat, "--lang=bogus"), "no phonology"),
        ("types --preset=",
         ("types", cat, "--", hat, "--preset=bogus"), "wants one of"),
        ("types --position= (M-34)",
         ("types", cat, "--", hat, "--position=bogus"), "wants one of"),
        ("relations --lang=",
         ("relations", EXAMPLE_TXT, "--lang=bogus"), "no phonology"),
        ("fit --subdivision (not a number)",
         ("fit", EXAMPLE_BP, "--subdivision", "x"), "positive whole number"),
        ("fit --subdivision (out of range)",
         ("fit", EXAMPLE_BP, "--subdivision", "0"), "positive whole number"),
        ("cynghanedd --lang=",
         ("cynghanedd", "--lang=bogus", "y cwch"), "wants one of"),
    ]
    for name, argv, needle in cases:
        rc, out, err = run(*argv)
        check(f"{name} refuses at exit 2, not a traceback at exit 1",
              rc == 2 and out.lstrip().startswith("REFUSED")
              and needle in out and "Traceback" not in err,
              f"rc={rc} {(out.strip().splitlines() or [''])[0][:90]}")

    # `cynghanedd --lang=` HAD THE SAME FIRST-POSITION-ONLY PARSE `--profile`
    # did, found while fixing that one: read as `rest[0].startswith(...)`, so
    # a trailing `--lang=eng` was not the flag AND the literal token
    # `--lang=eng` was joined into the line being scored. Doctrine 45 — every
    # result declares which phonology produced it — held in the printed
    # header and not in the parse.
    rc, out, _ = run("cynghanedd", CL.lines(1, "test_verbs/§16 flags/short", where=CL.filter_from(
        words="3-4", plain=True, is_readable=True))[0], "--lang=eng")
    check("cynghanedd reads `--lang=` after the line too — it used to score "
          "the flag itself as a word, under the default Welsh phonology",
          rc == 0 and "phonology: eng" in out,
          (out.strip().splitlines() or [""])[0][:100])

    # THE TWO GLOBAL FLAGS AND THE VERB NAME ITSELF, same family one level
    # out: `--voices=true` was neither the flag nor a verb, so it fell to the
    # `unknown command` branch — which PRINTED AND RETURNED 0. A typo'd verb
    # and a clean run of a real one were the same exit code.
    rc, out, _ = run("--voices=true", "score", cat, "--", hat)
    check("`--voices=true` REFUSES at exit 2 — the same `=`-on-a-bare-flag "
          "hole `--isochronous` had, on the other global flag",
          rc == 2 and "takes NO value" in out,
          (out.strip().splitlines() or [""])[0][:110])
    rc, out, _ = run("--voices", "score", cat, "--", hat)
    check("and the flag itself still works, unchanged",
          rc == 0 and "RHYME" in out)
    # The third bare global flag (2026-11-15). It leaves ONE key out of the
    # record and moves nothing else: the report it names is recomputed after
    # grading, so a run that will not read it does not pay for it.
    rc, out, _ = run("--no-instance-evidence=1", "score", cat, "--", hat)
    check("`--no-instance-evidence=1` REFUSES at exit 2, as the other bare "
          "global flags do",
          rc == 2 and "takes NO value" in out,
          (out.strip().splitlines() or [""])[0][:110])
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                     encoding="utf-8") as fh:
        fh.write("\n".join(CL.draw_pairs(1, "test_verbs/§16 flags/couplet",
                                         "rhyme", where=CL.filter_from(
                                             words="5-9", plain=True))[0])
                 + "\n")
    try:
        rc_a, out_a, _ = run("brief", fh.name, "--groups=1,2")
        rc_b, out_b, _ = run("--no-instance-evidence", "brief", fh.name,
                             "--groups=1,2")
    finally:
        os.unlink(fh.name)
    with_report, without = _machine_result(out_a), _machine_result(out_b)
    rest = {k: v for k, v in with_report.items()
            if k != "schema_instance_evidence"}
    check("`--no-instance-evidence` leaves the instance report out of the "
          "record and changes nothing else in it",
          rc_a == rc_b and with_report.get("status") == "graded"
          and "schema_instance_evidence" in with_report
          and "schema_instance_evidence" not in without and rest == without,
          f"rc {rc_a}/{rc_b}; differing keys "
          f"{sorted(k for k in set(rest) | set(without) if rest.get(k) != without.get(k))}")
    rc, out, _ = run("schme", "ABAB")
    check("an unknown VERB refuses at exit 2 too — it used to print one "
          "line and return success",
          rc == 2 and "unknown command" in out,
          (out.strip().splitlines() or [""])[0][:110])


def test_the_profile_lookup_raises_at_the_library_too():
    """17. THE CLI WAS ONE SURFACE OF THE PROFILE HOLE; THIS IS THE HOLE.

    `PROFILES["full"] is None` and `PROFILES.get(profile)` meant ANY caller
    reaching `score`/`best_score`/`check_scheme`/`rhyme_graph` with a
    `profile=` string the table does not have got the DEFAULT channel weights
    and no signal of any kind — `quality/revise.py`, `quality/loop.py` and
    `quality/test_band.py` all thread that parameter through. Fixing the flag
    without fixing the lookup would leave the identical defect one import
    away.
    """
    print("\n17. the profile lookup RAISES, and the default is a named "
          "sentinel rather than None")
    check("the default is an explicit sentinel, not None — that is what "
          "made `full` and an unknown name the same value",
          lh.PROFILES["full"] is lh.DECLARATION_CHANNELS
          and lh.PROFILES["full"] is not None,
          repr(lh.PROFILES["full"]))
    check("and it is FALSY and answers .get like an empty mapping, so every "
          "`if prof:` guard in score() reads as it did under None",
          not lh.PROFILES["full"]
          and lh.PROFILES["full"].get("require_final_consonant") is None
          and lh.PROFILES["full"].get("weights", {}) == {})
    check("an undeclared name RAISES UnknownProfile, naming the vocabulary",
          _raises_unknown_profile(lambda: lh.channel_profile("bogus")))
    check("UnknownProfile is a ValueError, so the CLI's one refusal handler "
          "already catches it rather than needing a second",
          issubclass(lh.UnknownProfile, ValueError))
    check("None and 'full' both mean the Declaration's own weights, and "
          "neither is the same as a name nobody declared",
          lh.channel_profile(None) is lh.DECLARATION_CHANNELS
          and lh.channel_profile("full") is lh.DECLARATION_CHANNELS)

    decl, lex = lh.Declaration(), lh.Lexicon()
    # ~~["dawn", "again"]~~ (typed, 2026-12-08): any two drawn words; the
    # refusal is about the profile name.
    _pair = list(CL.draw_word_pairs(1, "test_verbs/profile lookup")[0])
    check("check_scheme raises on it BEFORE reading an anchor",
          _raises_unknown_profile(
              lambda: lh.check_scheme(lex, _pair, "AA", decl,
                                      profile="bogus")))
    check("rhyme_graph raises on it too — the graph is the primary object, "
          "so which comparator built it is not substitutable (doctrine 2)",
          _raises_unknown_profile(
              lambda: lh.rhyme_graph(lex, _pair, decl,
                                     profile="bogus")))
    # The check that a declared profile still reaches the weights (typed
    # dawn/silt) was REMOVED 2026-12-08 (owner: delete what drawn input
    # already covers): §15's "the profile is a REAL comparator" shows on
    # drawn words that `assonance` and the default score a pair differently.


def _raises_unknown_profile(fn):
    try:
        fn()
    except lh.UnknownProfile:
        return True
    return False


_M44 = {"beats": 4, "unit": 4, "groups": [2, 2]}
# ~~_VERSE = ("the door was numbered plainly on the frame", "the window
# carried nothing but the cold", "a stairwell climbed to nowhere anyone could
# name", "the hallway kept a story never told")~~, ~~_CHORUS = ("we kept the
# ledger open every day", "we checked the sum again into the night", "and
# every debt was counted once again", "we held the number up against the
# light")~~, ~~_BRIDGE = ("a bicycle leaned rusting by the gate", "a kettle
# whistled somewhere out of sight")~~ (typed; 2026-12-08, the owner's rule
# "seeds, not typed lines"): ten drawn lines. §18 asks nothing of their
# words.
_VCBC = tuple(CL.lines(10, "test_verbs/§18 verse chorus bridge chorus",
                       where=CL.filter_from(words="5-10", plain=True,
                                            is_readable=True)))
_VERSE, _CHORUS, _BRIDGE = _VCBC[:4], _VCBC[4:8], _VCBC[8:]


def _vcbc_blueprint(second="chorus", lopsided=False):
    """verse / chorus / bridge / chorus, with BOTH choruses called `chorus`.

    `lopsided` MOVES one line from the second chorus into the first rather
    than deleting it: the draft's total stays 14, so `_meter_findings`'
    correlate-by-position length check still passes and what is left is a
    genuine PER-SECTION disagreement for the STRUCTURE cross-check to find.
    """
    def sec(n, bars, start, fn):
        return {"name": n, "bars": bars, "start_bar": start,
                "meter": dict(_M44), "function": fn}

    def lines(texts, start, owner):
        return [{"text": t, "bar": start + 2 * k, "beat": 1, "duration": 8,
                 "section": owner} for k, t in enumerate(texts)]

    ls = (lines(_VERSE, 1, "verse1") + lines(_CHORUS, 9, "chorus")
          + lines(_BRIDGE, 17, "bridge") + lines(_CHORUS, 23, second))
    if lopsided:
        ls[13] = dict(ls[13], bar=16, section="chorus")
    # ~~"Ledger"~~ (typed), a word of the hook: now the hook's last word.
    return {"title": CL.words_of(_CHORUS[0])[-1].capitalize(),
            "hooks": [_CHORUS[0]],
            "sections": [sec("verse1", 8, 1, "verse"),
                         sec("chorus", 8, 9, "chorus"),
                         sec("bridge", 6, 17, "bridge"),
                         sec(second, 8, 23, "chorus")],
            "lines": ls}


def _vcbc_lyric(second="chorus"):
    out = []
    for hdr, ls in (("verse1", _VERSE), ("chorus", _CHORUS),
                    ("bridge", _BRIDGE), (second, _CHORUS)):
        out.append(f"[{hdr}]")
        out.extend(ls)
        out.append("")
    return "\n".join(out) + "\n"


def _no_apparatus(text):
    """The report with the run's own echo of its arguments removed."""
    drop = ("BLUEPRINT:", "DECLARED", "HANDED IN", "STRUCTURE:")
    return "\n".join(l for l in text.splitlines()
                     if not any(w in l for w in drop))


def test_song_does_not_invent_a_structure_defect_on_a_repeated_name():
    print("\n18. `song` — two sections may share a name, and "
          "verse/chorus/bridge/chorus is the commonest form there is")
    # ONE CAUSE, TWO REPORTED DEFECTS, TEN FINDINGS, on a real song. `song`'s
    # own STRUCTURE cross-check counted `[l for l in song.lines if l.section
    # == s.name]`, so with two sections called `chorus` EACH entry counted
    # BOTH choruses' lines and `chorus: 4 lyric line(s), blueprint places 8`
    # printed TWICE -- a cross-check inventing a defect in a blueprint that
    # was right. `quality/fit.py`'s `overlap_findings` bucketed on the same
    # name while `Placement.start` is section-RELATIVE, so all EIGHT chorus
    # lines were reported as sharing pulses with their own return fourteen
    # bars later -- against that function's own docstring, which says lines
    # are compared WITHIN a section and never across one. Renaming the second
    # section cleared all ten and changed nothing else, which is what proved
    # this was the KEY and not the model.
    #
    # NOT FINDABLE BY §7 ABOVE, which runs every verb without a traceback:
    # nothing here raises, exits non-zero, or looks wrong to a rc check. The
    # verb answers, fluently, about a song that has no such defect.
    d = tempfile.mkdtemp()
    paths = {}
    for tag, second in (("dup", "chorus"), ("uniq", "chorus 2")):
        bp = os.path.join(d, f"{tag}.blueprint.json")
        tx = os.path.join(d, f"{tag}.txt")
        with open(bp, "w") as fh:
            json.dump(_vcbc_blueprint(second), fh)
        with open(tx, "w") as fh:
            fh.write(_vcbc_lyric(second))
        paths[tag] = (bp, tx)

    mand = "ABABCDCDEFCDCD"
    # This section tests structure wiring, while the default relation may
    # remain unjudged. Require an actual graded artifact with coverage-matched
    # disposition; a raw refusal or traceback cannot satisfy this premise.
    rc, out, err = run("song", *paths["dup"], mand, "--subdivision", "4")
    struct = [l.strip() for l in out.splitlines() if "STRUCTURE:" in l]
    over = [l for l in out.splitlines() if "OVERLAPPING_SPANS" in l]
    check("`song` runs on a blueprint with two sections named `chorus`",
          _graded_song((rc, out, err)) and "Traceback" not in err,
          (err.strip().splitlines() or [f"(clean, rc {rc})"])[-1][:110])
    check("the STRUCTURE cross-check reports NOTHING — the lyric and the "
          "blueprint agree, and they did before too",
          not struct, f"{len(struct)}: {struct}")
    check("...and specifically not the doubled count, which it printed TWICE",
          not [l for l in struct if "blueprint places 8" in l])
    check("no chorus line overlaps its own return — EIGHT OVERLAPPING_SPANS "
          "came out of this file, one per chorus line",
          not over, f"{len(over)} OVERLAPPING_SPANS")

    # THE CONTROL. The identical song with the second chorus renamed was
    # always clean; the two runs must now be one run.
    rc2, out2, _e = run("song", *paths["uniq"], mand, "--subdivision", "4")
    check("renaming the second section changes NOTHING in the report — the "
          "control that turns this from an argument into a measurement",
          rc2 == rc and _no_apparatus(out) == _no_apparatus(out2),
          f"rc {rc} vs {rc2}")

    # AND THE CROSS-CHECK IS NOT SILENCED, which is how a fix like this goes
    # wrong: a counter that reports nothing is not a counter that is right.
    # One line MOVED from the second chorus into the first, in the blueprint
    # only -- 5 and 3 against the lyric's 4 and 4.
    bp3 = os.path.join(d, "lopsided.blueprint.json")
    with open(bp3, "w") as fh:
        json.dump(_vcbc_blueprint("chorus", lopsided=True), fh)
    rc3, out3, _e3 = run("song", bp3, paths["dup"][1], mand,
                         "--subdivision", "4")
    hit = [l.strip() for l in out3.splitlines()
           if "STRUCTURE:" in l and "lyric line(s)" in l]
    check("a REAL per-instance mismatch is still reported, and the two "
          "same-named choruses are told apart — 5 against one and 3 against "
          "the other, where a name-keyed count says 8 for both",
          _graded_song((rc3, out3, _e3))
          and hit == ["STRUCTURE: chorus: 4 lyric line(s), blueprint places 5",
                      "STRUCTURE: chorus: 4 lyric line(s), blueprint places 3"],
          f"rc {rc3}: {hit}")


#: 16 lines, 4/4 throughout, and a grid so tight that EVERY line overflows
#: it. Constructed (doctrine 94): the point is the saturated case, which no
#: shipped fixture produces, and a rollup rule can only be tested on a draft
#: that actually saturates. A FAILING MANDATE is declared over it at the call
#: site (`MANDATE_THAT_FAILS`), so the draft carries BOTH kinds of flag at
#: once: a saturated one that rolls up and two that do not. That contrast is
#: the whole subject of §15, and it has to be built in rather than hoped for.
#: ~~NOISY_LINES, sixteen typed lines~~ (typed; 2026-12-08, "seeds, not typed
#: lines"): drawn by `_noisy_lines`, in the same shape -- a verse, a two-line
#: chorus, a verse, a bridge, and the chorus again word for word (L5 and L6
#: return at L15 and L16).
NOISY_SECTIONS = [("verse1", 4), ("chorus", 2), ("verse2", 4),
                  ("bridge", 4), ("chorus2", 2)]

#: Two mandated pairs whose end words share no sound (`_unrelated`, a
#: PREMISE `_noisy_lines` chooses for), so the draft carries two
#: SCHEME_VIOLATION flags on named lines beside the saturated SLOTS_EXCEEDED.
#: One rolls up, the others must not.
#: REPINNED 2026-08-25 (M-116) from ~~1,3;2,4~~: under the whole-vocabulary
#: default the old pairs held by a weaker relation, so the mandate stopped
#: failing at all. Pairs that share nothing fail for the reason it always
#: did -- they stand in no relation the vocabulary names.
MANDATE_THAT_FAILS = "--groups=2,3;4,9"


def _unrelated(a, b):
    """True when the last words of lines `a` and `b` are one syllable each
    and share no sound a relation could pair them on: not the vowel, not
    one consonant, nor the spelled ending (as four/own did not)."""
    wa, wb = CL.words_of(a)[-1], CL.words_of(b)[-1]
    if CL.syllables(wa) != 1 or CL.syllables(wb) != 1:
        return False
    va, vb = CL.end_key(a, "assonance"), CL.end_key(b, "assonance")
    ca = set(CL.initial_onset(wa) or ()) | set(CL.final_coda(wa) or ())
    cb = set(CL.initial_onset(wb) or ()) | set(CL.final_coda(wb) or ())
    return (va is not None and vb is not None and va != vb
            and not ca & cb
            and CL.spelled_end(wa) != CL.spelled_end(wb))


def _vowel(line):
    """-> the stressed vowel of a line's one-syllable end word."""
    return next(p[:-1] for p in CL.cmudict()[CL.words_of(line)[-1]]
                if p[-1].isdigit())


def _heard_coda(word):
    """-> the consonants after the word's last vowel as the engine hears
    them: an R straight after the vowel colours the vowel, so it is left
    out."""
    coda = CL.final_coda(word) or ()
    return coda[1:] if coda[:1] == ("R",) else coda


def _far(a, b):
    """True when two lines' one-syllable end words are `_unrelated`, the
    lines begin on different words, and the engine's sound tables put the
    end words apart: vowels below `theta_nucleus` (`vowel_sim`), heard codas
    (`_heard_coda`) and onsets below `theta_coda` (`cluster_sim`, which
    scores two empty clusters 1.0). So no relation the broad default admits
    joins them."""
    wa, wb = CL.words_of(a)[-1], CL.words_of(b)[-1]
    cut = lh.Declaration.theta_coda
    return (_unrelated(a, b) and CL.words_of(a)[0] != CL.words_of(b)[0]
            and lh.vowel_sim(_vowel(a), _vowel(b))
            < lh.Declaration.theta_nucleus
            and lh.cluster_sim(_heard_coda(wa), _heard_coda(wb)) < cut
            and lh.cluster_sim(CL.initial_onset(wa) or (),
                               CL.initial_onset(wb) or ()) < cut)


def _never_paired(a, b):
    """True when the song collection's rhyme-pair counts
    (`quality/frequency.py`, eng-song) never pair the two words either way,
    so neither can sit in the other's evidence-gated head."""
    from quality import frequency as FREQ

    def seen(x, y):
        return FREQ.LAYER.conditional("eng-song", x,
                                      scoring=FREQ.UNSEEN).get(y, 0)
    return not seen(a, b) and not seen(b, a)


_NOISY = []


def _noisy_lines():
    """-> the noisy song's 16 lines, drawn once a process: ten syllables
    each, every word with ONE dictionary reading (so every line is judged),
    and three or more primary stresses, more than the two heads of a 4/4 bar
    grouped (2, 2). PREMISES, chosen rather than hoped for: L1 and L4 rhyme,
    with different spelled endings, on two words the song collection has
    never paired, L4's of one syllable (the common-partner ban takes only partners it has seen,
    `quality/revise.py`'s MODAL_RHYME), so the quatrain's `--groups=2,3;1,4`
    holds L1~L4; L2 and L3, and L4 and L9, are `_far` (the pairs that
    pair and MANDATE_THAT_FAILS judge violated)."""
    if not _NOISY:
        ten = _DB._where(10, primary=3)
        l1, l4 = next(
            (a, b) for a, b in CL.draw_pairs(
                60, "test_verbs/noisy song/L1~L4", "rhyme", where=ten,
                spread=True, unlike_spelling=True)
            if CL.syllables(CL.words_of(b)[-1]) == 1
            and _never_paired(CL.words_of(a)[-1], CL.words_of(b)[-1]))
        pool = [l for l in CL.lines(40, "test_verbs/noisy song/lines",
                                    where=ten) if l not in (l1, l4)]
        l2, l3 = next((a, b) for i, a in enumerate(pool)
                      for b in pool[i + 1:] if _far(a, b))
        rest = [l for l in pool if l not in (l2, l3)]
        l9 = next(l for l in rest if _far(l4, l))
        rest.remove(l9)
        l5, l6, l7, l8, l10, l11, l12, l13, l14 = rest[:9]
        _NOISY.extend(_DB._bare(l) for l in (
            l1, l2, l3, l4, l5, l6, l7, l8, l9, l10, l11, l12, l13, l14,
            l5, l6))
    return list(_NOISY)


def _noisy_song(d):
    """-> (blueprint path, lyric path) for the saturated 16-line case. Its
    hook is the chorus's first four words, and its title the same words."""
    lines = _noisy_lines()
    hook = " ".join(lines[4].split()[:4])
    lyric, i = [], 0
    sections, bar = [], 1
    for name, n in NOISY_SECTIONS:
        lyric.append(f"[{name}]")
        lyric.extend(lines[i:i + n])
        lyric.append("")
        sections.append({"name": name, "bars": n, "start_bar": bar,
                         "function": ("chorus" if name.startswith("chorus")
                                      else name.rstrip("12")),
                         "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}})
        i += n
        bar += n
    bp = {"title": hook.capitalize(),
          "hooks": [hook], "sections": sections,
          "lines": [{"text": t, "bar": n + 1, "beat": 1, "duration": 4,
                     "section": [s["name"] for s in sections
                                 if s["start_bar"] <= n + 1
                                 < s["start_bar"] + s["bars"]][0]}
                    for n, t in enumerate(lines)]}
    bpp = os.path.join(d, "noisy.blueprint.json")
    txt = os.path.join(d, "noisy.txt")
    with open(bpp, "w") as fh:
        json.dump(bp, fh)
    with open(txt, "w") as fh:
        fh.write("\n".join(lyric) + "\n")
    return bpp, txt


def test_the_report_rolls_up_without_dropping_anything():
    print("\n15. the report — 48 findings that were ONE FACT, rolled up, and "
          "the count unmoved (FIXED 2026-08-14)")
    # MEASURED BOTH WAYS on this fixture at `--subdivision 1`, same command,
    # against the branch point: 226 lines of output and 96 printed finding
    # blocks before, 132 and 39 after. 48 of those findings were ONE FACT
    # (the declared grid is too tight) stated three ways on every line --
    # SLOTS_EXCEEDED x16, CROWDED x16, PROMINENCE_EXCEEDS_HEADS x16. The
    # per-code counts are IDENTICAL on both sides, all 18 codes of them,
    # which is the invariant this section exists to hold: 18 FLAG + 78 NOTE
    # before, 18 FLAG + 78 NOTE after. What moved is the reading order --
    # 18 flag decisions scattered from output line 7 became 3 in one block
    # at line 16.
    #
    # WHAT IS PINNED IS THE INVARIANT, NOT THE PRETTINESS: a rollup that
    # loses a finding is worse than the noise it replaces, so the per-code
    # counts before and after must be IDENTICAL, and they are checked by
    # re-deriving them from the rendered output rather than from the object
    # the renderer was handed.
    #
    # THE ARITHMETIC IS ALSO TESTED DIRECTLY. `rollup_findings` and
    # `line_range` are module-level and pure for this reason: a rendering
    # rule that can only be checked by parsing stdout is a rule nobody
    # checks, and the threshold it keys on is a declared constant rather
    # than a number nobody wrote down (doctrine 58).
    class _F:
        def __init__(self, code, severity, message="m", evidence="e",
                     locations=()):
            self.code, self.severity = code, severity
            self.message, self.evidence = message, evidence
            self.locations = list(locations)

        def __str__(self):
            # `quality/floor.py`'s own `Finding.__str__`, which is what
            # `rollup_findings` compares -- message, LOCATIONS and EVIDENCE.
            # A stub that dropped the evidence would make every per-pair
            # finding look identical and this section would pass on a rule
            # it never tested.
            loc = (f" (lines {', '.join(map(str, self.locations))})"
                   if self.locations else "")
            return (f"[{self.severity.upper():4}] {self.code}: "
                    f"{self.message}{loc}\n         {self.evidence}")

    class _B:
        def __init__(self, line_no, findings):
            self.line_no, self.findings = line_no, findings

    every = [_B(i, [_F("WIDE", "flag", evidence=f"{i} of 4")])
             for i in range(1, 17)]
    groups, rolled = lh.rollup_findings(every)
    check("a code on every briefed line is SATURATED",
          rolled.get(("WIDE", "flag")) == "saturated", str(rolled))
    check("and it carries its own count, not a summed one",
          len(groups[("WIDE", "flag")]) == 16)

    # 80%, and the boundary is checked on both sides rather than asserted.
    part = [_B(i, [_F("WIDE", "flag")]) for i in range(1, 14)] + \
           [_B(i, [_F("OTHER", "note")]) for i in range(14, 17)]
    _g, r2 = lh.rollup_findings(part)
    check("13 of 16 (81%) still saturates; the threshold is a declared "
          "constant, not a guess",
          r2.get(("WIDE", "flag")) == "saturated"
          and lh.ROLLUP_SATURATION == 0.80, str(r2))
    half = [_B(i, [_F("HALF", "note", evidence=f"pair {i}")])
            for i in range(1, 9)] + \
           [_B(i, [_F("X", "note")]) for i in range(9, 17)]
    _g, r3 = lh.rollup_findings(half)
    check("8 of 16 (50%) with DIFFERENT text on each line does NOT roll up "
          "— a per-pair code names different words every time",
          ("HALF", "note") not in r3, str(r3))
    same = [_B(i, [_F("SAME", "note", evidence="one rate")])
            for i in range(1, 9)] + \
           [_B(i, [_F("X", "note")]) for i in range(9, 17)]
    _g, r4 = lh.rollup_findings(same)
    check("8 of 16 with BYTE-IDENTICAL text DOES — that is one measurement "
          "fanned out (ANAPHORA_OVERLOAD's shape), not eight",
          r4.get(("SAME", "note")) == "identical", str(r4))
    small = [_B(i, [_F("TINY", "flag")]) for i in range(1, 4)]
    _g, r5 = lh.rollup_findings(small)
    check(f"below ROLLUP_MIN_LINES ({lh.ROLLUP_MIN_LINES}) nothing rolls up "
          "— a quatrain renders exactly as it did before this existed",
          not r5, str(r5))
    check("the line range is contiguous where it can be and NEVER elided",
          lh.line_range([1, 2, 3, 4]) == "L1-L4"
          and lh.line_range([1, 3, 7]) == "L1, L3, L7",
          f"{lh.line_range([1, 2, 3, 4])} / {lh.line_range([1, 3, 7])}")

    # AND THE SAME THING END TO END, through the verb.
    d = tempfile.mkdtemp()
    bpp, txt = _noisy_song(d)
    rc, out, err = run("song", bpp, txt, MANDATE_THAT_FAILS,
                       "--subdivision", "1", "--relation=class:RHYME")
    check("the fixture really does saturate, or this section tests nothing",
          "SLOTS_EXCEEDED  x16" in out and "CROWDED  x16" in out
          and "PROMINENCE_EXCEEDS_HEADS  x16" in out,
          out[:200] if "Traceback" not in err else err[-300:])
    per_code = {}
    for m in re.finditer(r"FINDING \[(FLAG|NOTE)\s*\] ([A-Z_]+)", out):
        per_code[m.group(1, 2)] = per_code.get(m.group(1, 2), 0) + 1
    for m in re.finditer(r"^\s*\[(FLAG|NOTE)\s*\] ([A-Z_]+)\s+x(\d+) on ",
                         out, re.M):
        per_code[m.group(1, 2)] = per_code.get(m.group(1, 2), 0) \
            + int(m.group(3))
    check("NOTHING IS DROPPED: the rendered report still accounts for all "
          "three saturated codes at x16 apiece",
          per_code.get(("FLAG", "SLOTS_EXCEEDED")) == 16
          and per_code.get(("NOTE", "CROWDED")) == 16
          and per_code.get(("NOTE", "PROMINENCE_EXCEEDS_HEADS")) == 16,
          str(sorted(per_code.items())))
    # ~~two~~ ~~ONE, REPINNED 2026-08-22~~ TWO AGAIN, REPINNED 2026-08-25.
    # The 2026-08-22 repin recorded the widened admit set (M-59) retiring
    # one of the fixture's two violations; the M-116 whole-vocabulary
    # default then retired the OTHER, and the mandate above was repinned
    # onto two pairs that stand in no schema at all — so the fixture
    # carries two violations once more, for the original reason. What this
    # check is about is unchanged: whether an UNSATURATED code survives the
    # collapse of 48 findings into 3 rows. Pinned at >= 1 rather than at
    # the count so the next movement in the comparator does not re-break a
    # check whose subject is the ROLLUP.
    check("the SCHEME_VIOLATION flag survives the rollup — it is the craft "
          "criticism the 48 were burying, and it is NOT saturated, so the "
          "rule had to leave it alone",
          (per_code.get(("FLAG", "SCHEME_VIOLATION")) or 0) >= 1,
          str(per_code.get(("FLAG", "SCHEME_VIOLATION"))))
    check("the counts are printed as TWO, by kind, and never summed "
          "(doctrine 79/91)",
          re.search(r"REPORT: 16 line\(s\) briefed — \d+ FLAG, \d+ NOTE",
                    out) is not None,
          [l for l in out.splitlines() if "REPORT:" in l][:1])
    check("the rollup declares the threshold it keyed on rather than "
          "applying a number nobody wrote down (doctrine 58)",
          "ROLLUP RULE (declared: lyric_harness.ROLLUP_SATURATION" in out)
    # THE LEAD. The whole complaint was that the actionable findings were
    # buried under correct, long evidence paragraphs.
    idx = [i for i, l in enumerate(out.splitlines())
           if l.startswith("  WHAT TO CHANGE")]
    ev = [i for i, l in enumerate(out.splitlines())
          if l.startswith("  THE EVIDENCE")]
    check("the flag inventory leads and the evidence follows it",
          idx and ev and idx[0] < ev[0], f"WHAT TO CHANGE {idx}, EVIDENCE {ev}")
    check("a saturated flag is ONE decision in that inventory, not sixteen "
          "— a grid too tight for every line is one thing to change",
          re.search(r"\d+\. SLOTS_EXCEEDED — L1-L16 \(x16, rolled up above\)",
                    out) is not None,
          "\n".join(out.splitlines()[idx[0]:ev[0]]) if idx and ev else "")
    check("`brief` shares the identical report — one format, not two that "
          "drift (this is the same `_print_brief_report`)",
          "WHAT TO CHANGE" in run("brief", txt, MANDATE_THAT_FAILS,
                                  f"--blueprint={bpp}",
                                  "--subdivision", "1", "--relation=class:RHYME")[1])


def test_song_exits_on_a_flag():
    """Real CLI exit0/3/2 controls with measured, explicit coverage.

    The original16-line noisy fixture carries both flags and unresolved
    readings after the knowledge-set repair. Keep it as the unjudged
    negative, including the rollup inequality. A four-line returning chorus
    supplies the independently certified positive and title-only flag pair;
    changing the title changes no measured lyric or mandate coordinate.
    """
    print("\n16. `song` distinguishes certified flags, clean measurement and refusal")
    with tempfile.TemporaryDirectory() as d:
        bpp, txt = _noisy_song(d)
        # REPINNED 2026-10-04, THE ANY-READING RULE reaches the meter
        # (HANDBOOK.md standing rule 5): the noisy fixture's unanswered
        # obligations were nine meter lines whose words' dictionary readings
        # disagree (meter:COUNT_IS_A_LOWER_BOUND:L5/6/9/10/14/15/16,
        # meter:PROMINENCE_UNDECIDED:L11/12), now judged on one whole reading.
        # As written it certifies with its flags standing (exit 3, the same
        # 25 FLAG / 50 NOTE). The unjudged negative is the same draft with one
        # word no dictionary reads on L1, which the ruling never guesses.
        # ~~the fixture as written, exit 2~~
        rc3, out3, _ = run("song", bpp, txt, MANDATE_THAT_FAILS,
                           "--subdivision", "1", expect_rc=3)
        judged = _machine_result(out3)
        check("ANY READING: the noisy draft as written is judged on every line "
              "and exits 3 with its flags standing",
              rc3 == 3 and judged.get("coverage", {}).get("certified") is True
              and judged.get("coverage", {}).get("refused_obligations") == [],
              f"rc={rc3}; refused={judged.get('coverage', {}).get('refused_obligations')}")
        # ~~qzzxv~~ (a typed non-word; 2026-12-08): a drawn one.
        _nw = CL.nonword("test_verbs/§16 song exits/unread word")
        if _nw[:-1] in CL.cmudict():
            raise AssertionError(f"PREMISE: the non-word {_nw!r} is read")
        # ~~"The bank foreclosed and boarded"~~ (typed; 2026-12-08): the
        # drawn L1, its second word replaced by the non-word.
        _l1 = _noisy_lines()[0].split()
        _unread_l1 = " ".join(_l1[:1] + [_nw] + _l1[2:])
        for p in (bpp, txt):
            with open(p, encoding="utf-8") as fh:
                s = fh.read()
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(s.replace(" ".join(_l1), _unread_l1, 1))
        rc, out, err = run("song", bpp, txt, MANDATE_THAT_FAILS,
                           "--subdivision", "1", expect_rc=2)
        measured = _machine_result(out)
        check("the noisy draft retains flags but cannot certify unanswered obligations",
              rc == 2 and not measured.get("coverage", {}).get("certified", True)
              and any(f["severity"] == "flag" for f in measured.get("findings", [])),
              f"rc={rc}; refused={measured.get('coverage', {}).get('refused_obligations')}")
        check("refusal is a measured decision with no traceback", "Traceback" not in err)
        flags = re.search(r"REPORT:.*?— (\d+) FLAG", out)
        decisions = re.search(r"WHAT TO CHANGE — (\d+) decision\(s\)", out)
        check("rollup preserves many findings in fewer decisions without overriding uncertainty",
              flags is not None and decisions is not None
              and int(flags.group(1)) > int(decisions.group(1)) > 0 and rc == 2,
              [line for line in out.splitlines() if "REPORT:" in line or "WHAT TO CHANGE" in line][:2])

        # ~~"My kettle whistles by the stove" / "Your fingers brush my heavy
        # coat"~~, ~~"My kettle"~~ and ~~"zebra confetti"~~ (typed;
        # 2026-12-08, "seeds, not typed lines"): a drawn assonance couplet,
        # its first two words as hook and title, and two drawn words the
        # lyric lacks. PREMISE: the first drawn couplet that shares its
        # stressed vowel and does not rhyme, as stove/coat.
        lines = list(next(p for p in CL.draw_pairs(
            8, "test_verbs/§16 song exits/couplet", "assonance",
            where=CL.filter_from(words="5-7", plain=True, is_readable=True))
            if CL.end_key(p[0], "rhyme") != CL.end_key(p[1], "rhyme"))) * 2
        hook = " ".join(CL.words_of(lines[0])[:2])
        quat, qbp = os.path.join(d, "q.txt"), os.path.join(d, "q.blueprint.json")
        with open(quat, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        bp = {"title": hook.capitalize(), "hooks": [hook],
              "sections": [{"name": name, "bars": 2, "start_bar": start,
                            "function": "chorus",
                            "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}
                           for name, start in [("a", 1), ("b", 3)]],
              "lines": [{"text": text, "bar": i + 1, "beat": 1, "duration": 4,
                         "section": "a" if i < 2 else "b"} for i, text in enumerate(lines)]}
        with open(qbp, "w", encoding="utf-8") as fh:
            json.dump(bp, fh)
        declaration = ["--groups=1,2", "--returns=1,3;2,4", "--relation=class:ASSONANCE"]
        rc0, out0, err0 = run("song", qbp, quat, *declaration, expect_rc=0)
        clean = _machine_result(out0)
        check("certified notes without a flag exit0", rc0 == 0
              and clean.get("coverage", {}).get("certified")
              and not any(f["severity"] == "flag" for f in clean.get("findings", []))
              and any(f["severity"] == "note" for f in clean.get("findings", [])), f"rc={rc0}")

        bp["title"] = " ".join(w["word"] for w in CL.draw_words(
            2, "test_verbs/§16 song exits/title", where=lambda w:
            w not in CL.words_of(" ".join(lines))))
        with open(qbp, "w", encoding="utf-8") as fh:
            json.dump(bp, fh)
        rc3, out3, err3 = run("song", qbp, quat, *declaration, expect_rc=3)
        flagged = _machine_result(out3)
        standing = {f["code"] for f in flagged.get("findings", []) if f["severity"] == "flag"}
        check("the same fully measured draft with TITLE_NOT_IN_HOOK alone exits3",
              rc3 == 3 and flagged.get("coverage") == clean.get("coverage")
              and standing == {"TITLE_NOT_IN_HOOK"}, f"rc={rc3}; flags={standing}")
        check("the flag exit explains that the harness answered", "EXIT 3 —" in out3 and "Not a refusal" in out3)
        check("clean and flagged runs have no traceback", "Traceback" not in err0 + err3)
        check("no mandate still refuses before measurement", run("song", qbp, quat)[0] == 2)
        check("interactive brief on that same certified flagged draft remains exit0",
              run("brief", quat, *declaration, f"--blueprint={qbp}")[0] == 0)


def test_propose_selects_who_writes_the_line():
    print("\n17. `revise --propose=stub|replay:PATH|call:MODULE:FACTORY` — "
          "who writes the line, declared (BUILT 2026-08-14)")
    # `revise_loop` has taken `propose=`/`propose_group=` since it was
    # written and nothing on this command line could hand it one, so the only
    # reachable proposer was `default_propose` -- a single-word splice that
    # produces "waded through the on". Same built-and-tested-was-not-the-
    # reachable shape as `--blueprint` and `--fallback`, one layer further in.
    #
    # AND THE THIRD SPELLING NAMES NOTHING. `call:MODULE:FACTORY` is a
    # CALLER-DECLARED coordinate with no default and no fallback module, the
    # same shape `--subdivision` is: this repo's first page says the model
    # proposes and these tools grade, so the proposing half is not this
    # repo's to ship and this file may not pick one by omission. What is
    # tested here is therefore the CONTRACT and the REFUSALS -- every way the
    # declared seam can fail to be met, each one printed and exit 2.
    d = tempfile.mkdtemp()
    quat = os.path.join(d, "q.txt")
    # L3 REPINNED 2026-08-25 (M-116): it read "the cattle waded through the
    # silt", and under the whole-vocabulary default that pair with L1 is
    # SATISFIED — 'anaphora' (both heads are "the") and 'chain rhyme (rap)'
    # ("the bridge" ~ "the silt", a shared AH-IH nucleus run) — so the loop
    # never asked about L3 and every proposer check below went vacuous. This
    # spelling is MEASURED to stand in no schema against L1
    # (relations.whole_vocabulary_pairs), so the pair is refused on the
    # scalar and L3 is asked, which is the premise of the whole section.
    # (2026-10-01, standing rule 5: under the any-reading rule that pair now
    # stands in `internal rhyme` under one reading, so the bare default no
    # longer asks L3; the writer cases below declare class:RHYME, which
    # still does.)
    # ~~"The river took the bridge at dawn" / "and no one saw the water
    # again" / "our cattle waded knee deep in silt" / "past every fence the
    # county rebuilt"~~, and the proposals ~~"the cattle waded past the
    # muddy lawn"~~, ~~"past every fence the county left to rot"~~ and
    # ~~"the cattle waited while the flood rolled on"~~ (typed; 2026-12-08,
    # "seeds, not typed lines"): drawn (`_replay_lines`).
    _rl = _replay_lines()
    with open(quat, "w") as fh:
        fh.write("\n".join(_rl["quatrain"]) + "\n")

    # THE DEFAULT IS THE STUB AND IT MUST STAY THE STUB. A default that
    # reaches out of the process is not a default: THIS FILE runs `revise`
    # (§7), in CI.
    # rc 3 SINCE 2026-08-17: mandatory pursuit holds this fixture's modal
    # residue open past what the stub can clear, and a loop that gives up
    # with a pursued line standing exits 3 — success below 100% became
    # unreportable (loop.MANDATORY_PURSUE). The subject here is the PROPOSER
    # DISCLOSURE, which is unchanged.
    # rc 0 SINCE 2026-09-01 (M-185): the offered words are screened from
    # THEIR side, so the stub's splice no longer takes a word that files
    # MODAL_RHYME back at the call, and the loop converges — `SUCCESS after
    # 1 round(s), fixed L3, L4` (repinned 2026-09-02). The subject is still
    # the disclosure; the exit is pinned so the next move is seen.
    # rc 0 SINCE 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule
    # 5): under the broad default L1~L3 (dawn/silt) now HOLDS under one
    # reading instead of staying unresolved, and L2~L4 (again/rebuilt) is
    # judged violated, so the stub fixes L4 (`... the county plane`) and the
    # loop converges certified: `SUCCESS after 1 round(s)`. superseded: rc 2,
    # coverage uncertified with rhyme:1:3:0 refused. The subject is still the
    # disclosure.
    # rc 3 SINCE 2026-10-27 (D6 on #519): a brief carries no candidate field,
    # so the stub (a splice from that field) has nothing to splice and
    # declines; L3 and L4 stay open and the loop stops NO_PROGRESS.
    # superseded: rc 0, SUCCESS after 1 round. The subject is still the
    # disclosure.
    rc, out, err = run("revise", quat, "ABAB", expect_rc=3)
    default_result = _machine_result(out)
    check("with no --propose at all, the stub is selected and named",
          default_result.get("status") == "finished"
          and default_result.get("exit") == rc
          and rc == 3 and default_result.get("stop_reason") == "NO_PROGRESS"
          and default_result.get("unresolved_lines") == [3, 4]
          and "PROPOSER: stub (the default)" in out,
          [l for l in out.splitlines() if "PROPOSER" in l][:1])
    check("and says out loud that nothing outside the process was reached",
          "Nothing outside this process was reached" in out)
    check("--propose=stub is the same run, spelled",
          "PROPOSER: stub (the default)" in run("revise", quat, "ABAB",
                                                "--propose=stub")[1])

    # THE REFUSALS, all of them `--fallback=bogus`'s shape: printed, named,
    # exit 2, no traceback, no silent downgrade.
    rc, out, err = run("revise", quat, "ABAB", "--propose=bogus", expect_rc=2)
    check("an undeclared value REFUSES with exit 2 and names the vocabulary",
          # EVERY spelling, not a prefix of them: this assertion caught the
          # `defer:PATH` build growing the vocabulary and leaving the refusal
          # naming three of four, which is the shape a reader trusts and
          # cannot check.
          rc == 2 and ("'stub', 'replay:PATH', 'defer:PATH' or "
                       "'call:MODULE:FACTORY'") in out
          and "Traceback" not in err, out.strip().splitlines()[-2:][:1])
    rc, out, _ = run("revise", quat, "ABAB", "--propose", "stub", expect_rc=2)
    check("the space-separated spelling REFUSES rather than swallowing the "
          "value and leaving the default running (`--fallback`'s reason)",
          rc == 2 and "wants the `=` spelling" in out,
          out.strip().splitlines()[:1])
    for verb, argv in (("brief", ["brief", quat, "ABAB"]),
                       ("verify", ["verify", quat, quat, "ABAB"]),
                       ("song", ["song", EXAMPLE_BP, EXAMPLE_TXT, "ABAB"])):
        rc, out, _ = run(*argv, "--propose=call:x:y", expect_rc=2)
        check(f"--propose on `{verb}` REFUSES instead of being a silent "
              f"no-op on a flag about who wrote the words",
              # "revise and finish" since 2026-08-28 (M-154): `finish` runs
              # the same loop, so the refusal names both loop verbs now.
              rc == 2 and "only `revise` and `finish` run a proposer" in out,
              out.strip().splitlines()[:1])

    # `replay:PATH` -- the loop driven over REAL proposed text, reaching
    # nothing outside the process, which is the only way a non-stub proposer
    # can be exercised here at all.
    rp = os.path.join(d, "replay.json")
    with open(rp, "w") as fh:
        json.dump({"propose": [
            {"line": 3, "attempt": 0, "text": _rl["banned"]},
            {"line": 4, "attempt": 0, "text": _rl["failing"]}],
            "propose_group": []}, fh)
    # Ask an explicit, judged relation for the positive writer cases.
    # (The broad default above was an uncertified negative until the
    # any-reading rule of 2026-10-01; it now converges certified, so the
    # explicit class:RHYME is what keeps L1~L3 failing and L3 asked.)
    # Two attempts expose both a supplied answer and a genuine replay miss.
    driver_flags = ("--relation=class:RHYME", "--max-rounds=1", "--attempts=2", "--backtrack=0")
    rc, out, err = run("revise", quat, "ABAB", f"--propose=replay:{rp}",
                       *driver_flags, expect_rc=3)
    replay_result = _machine_result(out)
    check("replay: drives the loop and both recorded proposals reach the verifier",
          rc == 3 and "2 consulted and answered" in out
          and "[--] L3 tier1 (1 tried)" in out and "Traceback" not in err,
          [l for l in out.splitlines() if "L3" in l][:2])
    check("it discloses how much of its record was CONSULTED and how much "
          "was asked for and missing — a miss is a give-up, never the stub",
          "consulted and answered" in out and "NOT recorded" in out,
          [l for l in out.splitlines() if "PROPOSER: replay" in l][-1:])
    check("replay cannot exchange the scheme violation for a same-spelled "
          "rhyme: the original L3 stays",
          "introduced a prohibited writing rhyme pair" in out
          and "[OK] L3 tier1" not in out
          and replay_result.get("final_draft", [None] * 4)[2]
          == _rl["quatrain"][2],
          [l for l in out.splitlines() if "L3" in l][:2])

    # Rejection-sensitive control on the SAME input and declaration: the
    # clean proposal ends on a drawn rhyme of L1's last word that neither ban
    # tier holds (`_ban_lines`).
    clean_rp = os.path.join(d, "clean-replay.json")
    clean_line = _rl["clean"]
    with open(clean_rp, "w") as fh:
        json.dump({"propose": [{"line": 3, "attempt": 0, "text": clean_line}],
                   "propose_group": []}, fh)
    clean_rc, clean_out, clean_err = run(
        "revise", quat, "ABAB", f"--propose=replay:{clean_rp}",
        *driver_flags, expect_rc=3)
    clean_result = _machine_result(clean_out)
    check("CONTROL: the same replay seam accepts a clean rhyme repair and "
          "retains it",
          clean_rc == 3 and "[OK] L3 tier1" in clean_out
          and "1 consulted and answered" in clean_out
          and clean_result.get("final_draft", [None] * 4)[2] == clean_line
          and clean_result.get("unresolved_lines") == [4]
          and "Traceback" not in clean_err,
          [l for l in clean_out.splitlines() if "L3" in l][:2])

    bad = os.path.join(d, "bad.json")
    with open(bad, "w") as fh:
        fh.write("{not json")
    rc, out, err = run("revise", quat, "ABAB", f"--propose=replay:{bad}",
                       expect_rc=2)
    check("an unreadable replay file REFUSES with the expected shape "
          "printed, not a JSONDecodeError traceback",
          rc == 2 and "not readable as JSON" in out
          and "Traceback" not in err, out.strip().splitlines()[:1])
    empty = os.path.join(d, "empty.json")
    with open(empty, "w") as fh:
        json.dump({"propose": [], "propose_group": []}, fh)
    rc, out, _ = run("revise", quat, "ABAB", f"--propose=replay:{empty}",
                     expect_rc=2)
    check("a replay recording NOTHING refuses rather than reporting the "
          "loop's verdict on a draft no proposal touched (doctrine 20)",
          rc == 2 and "the file parses and records" in out,
          [l for l in out.splitlines() if "REFUSED" in l][:1])
    rc, out, _ = run("revise", quat, "ABAB",
                     f"--propose=replay:{os.path.join(d, 'nope.json')}",
                     expect_rc=2)
    check("a missing replay file refuses by name",
          rc == 2 and "No such file" in out, out.strip().splitlines()[:1])

    # `call:MODULE:FACTORY` — THE DECLARED SEAM. Every case below runs
    # entirely inside this process: the "adapter" is a module this test
    # WRITES, whose factory returns a pure function. That is the point of the
    # spelling — the harness imports what it is told, so what it is told can
    # be something with no outside world in it at all.
    rc, out, _ = run("revise", quat, "ABAB", "--propose=call:", expect_rc=2)
    check("a half-declared seam REFUSES rather than being completed with a "
          "default module — this file may not pick a proposer by omission",
          rc == 2 and "MODULE and FACTORY are both required" in out,
          [l for l in out.splitlines() if "REFUSED" in l][:1])
    rc, out, _ = run("revise", quat, "ABAB", "--propose=call:only_a_module",
                     expect_rc=2)
    check("and so does a MODULE with no FACTORY",
          rc == 2 and "MODULE and FACTORY are both required" in out,
          [l for l in out.splitlines() if "REFUSED" in l][:1])
    rc, out, err = run("revise", quat, "ABAB",
                       "--propose=call:no_such_module_anywhere:make",
                       expect_rc=2)
    check("an unimportable declared MODULE refuses BY THE NAME THE CALLER "
          "TYPED, and nothing is substituted for it",
          rc == 2 and "no_such_module_anywhere" in out
          and "not importable" in out and "Traceback" not in err,
          [l for l in out.splitlines() if "REFUSED" in l][:1])

    # A module this test writes, with four attributes: a good factory, one
    # that is not callable, one that needs an argument, and one whose result
    # is not callable. `PYTHONPATH` puts it on the path -- the harness itself
    # adds nothing and searches nowhere.
    adapter = os.path.join(d, "scratch_adapter.py")
    called = os.path.join(d, "called.jsonl")
    with open(adapter, "w") as fh:
        fh.write("def make_call():\n"
                 "    def call(prompt):\n"
                 f"        with open({called!r}, 'a') as log: log.write('make_call\\n')\n"
                 f"        return {_rl['banned']!r}\n"
                 "    return call\n"
                 "not_callable = 3\n"
                 "def needs_an_arg(x):\n"
                 "    return x\n"
                 "def returns_a_string():\n"
                 "    return 'not a callable'\n"
                 "class Nested:\n"
                 "    @staticmethod\n"
                 "    def make():\n"
                 "        def call(prompt):\n"
                 f"            with open({called!r}, 'a') as log: log.write('Nested.make\\n')\n"
                 "            return 'x'\n"
                 "        return call\n")
    envp = {"PYTHONPATH": d}
    for attr, why, phrase in (
            ("no_such_attr", "a FACTORY the module does not have",
             "has no"),
            ("not_callable", "a FACTORY that is not callable at all",
             "not callable"),
            ("needs_an_arg", "a FACTORY that will not take a no-argument "
                             "call", "no-argument call"),
            ("returns_a_string", "a FACTORY whose RESULT is not the "
                                 "callable(prompt) -> str", "not a callable")):
        rc, out, err = run("revise", quat, "ABAB",
                           f"--propose=call:scratch_adapter:{attr}",
                           expect_rc=2, env=envp)
        check(f"{why} REFUSES by name at exit 2",
              rc == 2 and phrase in out and "Traceback" not in err,
              [l for l in out.splitlines() if "REFUSED" in l][:1])

    # THE FULLY SATISFIED CALLER HALF. With `quality/propose.py` absent this
    # lands on the LAST refusal in the chain, which is the proof the ordering
    # is what it claims: the caller's module was imported, its factory found,
    # invoked, and its result checked, all BEFORE this repo's own module was
    # asked for. Once that module lands, the same command runs the loop.
    landed = os.path.exists(os.path.join(ROOT, "quality", "propose.py"))
    rc, out, err = run("revise", quat, "ABAB",
                       "--propose=call:scratch_adapter:make_call",
                       *driver_flags, env=envp)
    check("a fully-resolved declared seam neither raises nor invents an "
          "UNDECLARED exit code — 0, 2 and (since 2026-08-17) 3 are the "
          "declared vocabulary, and 3 is this fixture's honest verdict",
          "Traceback" not in err and rc in (0, 2, 3),
          err.strip()[-200:] if err.strip() else f"rc={rc}")
    if not landed:
        check("with quality/propose.py absent, a fully-resolved caller seam "
              "refuses on THIS repo's half — and says the caller's half was "
              "fine, which is the ordering claim",
              rc == 2 and "quality/propose.py is not importable" in out
              and "the declared FACTORY resolved" in out,
              [l for l in out.splitlines() if "REFUSED" in l][:1])
        check("and it states that nothing on the caller's side was CALLED "
              "before refusing — the factory ran, the callable did not",
              "the callable it returned was not" in out)
    else:
        check("quality/propose.py has landed: the declared seam drives the "
              "loop end to end with a proposer written outside this repo",
              rc == 3 and "PROPOSER: call:scratch_adapter:make_call" in out
              and os.path.isfile(called) and "make_call" in open(called).read(),
              [l for l in out.splitlines() if "PROPOSER" in l][:1])
    rc2, out2, _ = run("revise", quat, "ABAB",
                       "--propose=call:scratch_adapter:Nested.make",
                       *driver_flags, env=envp)
    check("a DOTTED factory path is walked rather than rejected",
          rc2 == rc and "Nested.make" in out2
          and (not landed or (os.path.isfile(called) and "Nested.make" in open(called).read())),
          [l for l in out2.splitlines() if "REFUSED" in l or "PROPOSER" in l][:1])

    # THE LAZY IMPORT. `quality/propose.py` is another cell's and may not
    # have landed; `stub` and `replay:` must keep working meanwhile, and a
    # top-level import would make the WHOLE CLI un-runnable until it exists.
    src = open(os.path.join(ROOT, "lyric_harness.py")).read()
    top = [n for n in ast.walk(ast.parse(src))
           if isinstance(n, (ast.Import, ast.ImportFrom)) and n.col_offset == 0]
    named = {getattr(n, "module", "") or "" for n in top} | \
            {a.name for n in top for a in n.names}
    check("the sibling module is not imported at module scope — the CLI "
          "runs with it absent, which is how it runs right now",
          not any("propose" in m for m in named),
          str(sorted(m for m in named if m)))
    check("the contract is DECLARED rather than guessed at the call site — "
          "a sibling reads PROPOSE_CONTRACT and satisfies it",
          "ModelProposer" in lh.PROPOSE_CONTRACT["quality.propose"]
          and len(lh.PROPOSE_CONTRACT) == 2,
          str(lh.PROPOSE_CONTRACT))
    # AND THIS FILE NAMES NO PROVIDER. The proposing half is the caller's;
    # a module name, an environment variable or a product name hardcoded
    # here would be this repo choosing one, which is the thing the `call:`
    # spelling exists to stop. Checked mechanically so it cannot creep back.
    check("neither lyric_harness.py nor this file hardcodes a proposer "
          "module, endpoint or credential name for --propose",
          not re.search(r"(?i)api[_-]?key|_API_KEY|endpoint\s*=",
                        src.split("def _resolve_proposer")[1]
                        .split("def _grid_song")[0]),
          "the --propose block is clean")


_REPLAY = {}


def _replay_lines():
    """-> {"quatrain": [l1, l2, l3, l4], "banned": ..., "clean": ...,
    "failing": ...}, drawn once a process. l1 and the two L3 proposals are
    `_ban_lines`: "banned" ends on l1's spelled ending and "clean" on an
    unbanned rhyme of it. l2, l3, l4 and "failing", the L4 proposal, are
    drawn lines of eight syllables with one-syllable end words: l3 is
    `_far` from l1, and l4 and "failing" are `_far` from l2, so under ABAB
    both pairs fail and the failing proposal leaves L4 failing."""
    if not _REPLAY:
        l1, banned, clean = _ban_lines()
        pool = [_DB._bare(l) for l in CL.lines(
            60, "test_verbs/§17 lines", where=_DB._where(8))]
        one = [l for l in pool if l not in (l1, banned, clean)
               and CL.syllables(CL.words_of(l)[-1]) == 1]
        l3 = next(l for l in one if _far(l1, l))
        rest = [l for l in one if l != l3]
        l2, l4, failing = next(
            (a, b, c) for a in rest for b in rest if b != a and _far(a, b)
            for c in rest if c not in (a, b) and _far(a, c))
        _REPLAY.update(quatrain=[l1, l2, l3, l4], banned=banned,
                       clean=clean, failing=failing)
    return _REPLAY


def test_both_mandate_spellings_are_read():
    print("\n19. a SECOND mandate spelling is READ, not dropped in silence "
          "(FIXED 2026-08-15)")
    # THE DEFECT, found by writing a song through the loop rather than by
    # reading the code. The mandate came out of ONE positional slot, so a
    # second spelling on the same command line was never looked at -- and a
    # song with rhyming verses AND a verbatim chorus needs both at once,
    # because `--groups=` cannot say "identity required" and `--returns=`
    # cannot say "these merely rhyme". That is the ordinary shape of a
    # popular song, not a corner case.
    #
    # IT FAILED TWO WAYS AND THE QUIET ONE IS WHY THIS TEST EXISTS. `song`
    # dropped the unread flag with no message at all, so a declared chorus
    # went ungraded and the report said nothing was wrong -- the reason the
    # first assertion below is a DIFFERENCE between two runs and not a
    # string match: the old code's two outputs were BYTE-IDENTICAL, which is
    # the only shape that proves a silent drop. `verify` has a trailing
    # line-number positional, so the same unread flag reached `int()` and
    # refused in the wrong layer's words (`invalid literal for int() with
    # base 10: '--returns=1'`), which is doctrine 20's "a refusal must name
    # its own cause" broken by a parser.
    d = tempfile.mkdtemp()
    bpp, txt = _noisy_song(d)
    # lines 5/6 and 15/16 of the fixture are byte-identical choruses, so
    # this is a TRUE return declaration and not a constructed one.
    rets = "--returns=5,15;6,16"

    rc_g, out_g, _ = run("song", bpp, txt, MANDATE_THAT_FAILS,
                         "--subdivision", "1", "--relation=class:RHYME")
    rc_b, out_b, _ = run("song", bpp, txt, MANDATE_THAT_FAILS, rets,
                         "--subdivision", "1", "--relation=class:RHYME")
    check("`song` with --groups= AND --returns= is not the --groups= run",
          out_g != out_b,
          "byte-identical is exactly what the defect looked like")
    before_returns = [r for r in _machine_result(out_g).get("coverage", {}).get("obligations", [])
                      if r["layer"] == "return"]
    after_returns = [r for r in _machine_result(out_b).get("coverage", {}).get("obligations", [])
                     if r["layer"] == "return"]
    check("the two declared returns are independently graded and absent when unrequested",
          not before_returns and after_returns == [
              {"id": "return:5:15", "layer": "return", "status": "answered"},
              {"id": "return:6:16", "layer": "return", "status": "answered"}]
          and "L5~L15: SATISFIED" in out_b and "L6~L16: SATISFIED" in out_b,
          after_returns)
    check("the explicitly judged rhyme half still fails on the same run (both kinds held at once)",
          _graded_song((rc_b, out_b, ""))
          and any(f["code"] == "SCHEME_VIOLATION" and f["severity"] == "flag"
                  for f in _machine_result(out_b).get("findings", [])),
          f"rc {rc_b}")

    rc_v, out_v, _ = run("verify", txt, txt, MANDATE_THAT_FAILS, rets)
    check("`verify` takes both spellings instead of meeting one at int()",
          "invalid literal for int()" not in out_v and rc_v != 1,
          f"rc {rc_v}")
    rc_t, out_t, _ = run("verify", txt, txt, MANDATE_THAT_FAILS, rets, "1,3")
    check("verify's TARGETED line list still parses behind two flags",
          "invalid literal for int()" not in out_t and rc_t != 1,
          "pulling a flag moves every positional behind it")

    # PARSES IS NOT READ, and until 2026-08-15 that was the whole of what
    # this section asserted about the trailing list. Every `verify` call in
    # this file handed the SAME path in as BEFORE and AFTER, so nothing
    # changed, so `targeted` -- which gates ONLY the "you touched a line
    # nobody asked you to" rejection -- could not fire whatever it held.
    # MEASURED: replacing the parse with `targeted = None` in
    # `lyric_harness.py` left this file at rc 0 with 0 failures. The repo's
    # signature failure one layer over, in a test: the value is parsed, and
    # nothing asserts it is used.
    #
    # A REAL REVISION, and the line it moves is deliberately OUTSIDE the
    # targeted set. Two runs of the same diff, differing only in the
    # trailing list, must reach OPPOSITE verdicts.
    after = os.path.join(d, "after.txt")
    # ~~"...the radio was gone" -> "...was blown"~~ (typed; 2026-12-08): the
    # drawn L4 with its last word swapped for a drawn word.
    _l4 = _noisy_lines()[3]
    _swap = CL.draw_words(1, "test_verbs/§19 the one-line diff", where=lambda w:
                          w != _l4.split()[-1] and w in CL.cmudict())[0]["word"]
    with open(txt) as fh:
        moved = fh.read().replace(
            _l4, " ".join(_l4.split()[:-1] + [_swap]), 1)
    with open(after, "w") as fh:
        fh.write(moved)
    check("the fixture for it really is a one-line difference",
          moved != open(txt).read(),
          "a no-op diff is how this assertion was vacuous in the first place")
    rc_free, out_free, _ = run("verify", txt, after, MANDATE_THAT_FAILS, rets)
    rc_tgt, out_tgt, _ = run("verify", txt, after, MANDATE_THAT_FAILS, rets,
                             "1,3")
    # RESTATED 2026-08-23, AND ONLY THE INCIDENTAL MOVED. This asserted
    # `"VERDICT: ACCEPTED" in out_free`, which was never the subject: the
    # subject is that the UNTARGETED rejection cannot fire when no list was
    # declared. The untargeted run is REJECTED now, for `nothing was fixed`
    # — the one-line change repaired a SCHEME_VIOLATION that the widened
    # admit set (M-59) had already retired, so there was nothing left for it
    # to fix. A different rule, firing correctly.
    #
    # ASSERTED AS THE DIFFERENCE, so it cannot be satisfied vacuously. A
    # bare `"not targeted" not in out_free` is true of empty output and of a
    # crash; what is checked is that BOTH runs reach a real verdict, that
    # ONLY the declared-list run names the untargeted rule, and (the check
    # below) that the two are not byte-identical — which together are the
    # whole claim that the trailing list is READ.
    check("with NO targeted list the untargeted rejection cannot fire — "
          "both runs reach a verdict, and only the one declaring `1,3` "
          "names the untargeted rule",
          "VERDICT:" in out_free and "VERDICT:" in out_tgt
          and "not targeted" not in out_free
          and "not targeted" in out_tgt,
          [l.strip() for l in out_free.splitlines() if "VERDICT" in l][:1]
          + [l.strip() for l in out_free.splitlines()
             if "nothing was fixed" in l][:1])
    # REPINNED 2026-11-24: ~~"[4] were changed but not targeted" in
    # out_tgt~~. The reason printed its line numbers as a Python list, and
    # the next question quotes the reason to the writer; it names them in
    # words now ("lines 4 were changed"). The claim is the same one: the run
    # that declares `1,3` names the line the diff touched.
    check("declaring `1,3` REJECTS the same diff and NAMES the line it "
          "touched — the trailing list is READ, not merely parsed",
          "VERDICT: REJECTED" in out_tgt and "lines 4 were changed but not "
          "targeted" in out_tgt,
          out_tgt.strip().splitlines()[-1:])
    check("and the two runs are not byte-identical",
          out_free != out_tgt,
          "identical output is what `targeted = None` produces")

    # The combinations that CANNOT be expressed refuse by name rather than
    # picking a winner -- the same reflex the drop failed to have.
    # The letter string is 16 chars for a 16-line fixture ON PURPOSE. `ABAB`
    # also refuses here, but on LENGTH -- it would pass this assertion against
    # the unfixed reader and prove nothing (measured: it did). A scheme the
    # old code accepted is the only one whose refusal is about the
    # COMBINATION.
    for args, why in (
            (("--cliques", MANDATE_THAT_FAILS), "--cliques with another"),
            (("ABABCCDDEEFFGGHH", rets), "a letter string with a flag"),
            ((MANDATE_THAT_FAILS, "--groups=5,7"), "the same spelling twice")):
        rc, out, _ = run("brief", txt, *args, expect_rc=2)
        check(f"REFUSES {why}", rc == 2 and "REFUSED" in out,
              f"rc {rc}")


def test_the_loop_suspends_instead_of_guessing():
    print("\n20. `--propose=defer:PATH` — suspension, validated answers and exact replay")
    # REPINNED 2026-09-08: the former four/own fixture depended on a
    # whole-vocabulary negative across unresolved pronunciations. That is now
    # correctly UNCERTIFIED. Keep the negative control, then exercise the
    # deferred protocol against one explicit, fully judged assonance obligation.
    d = tempfile.mkdtemp()
    previous = os.path.join(d, "old-premise.txt")
    # ~~NOISY_LINES[:4]~~ (typed; 2026-12-08): the drawn noisy song's first
    # four lines. PREMISES (`_noisy_lines`): L1 and L4 rhyme, and L2 and L3
    # share no sound, as four/own did.
    quatrain = _noisy_lines()[:4]
    with open(previous, "w") as fh:
        fh.write("\n".join(quatrain) + "\n")
    rc_old, old, _ = run("revise", previous, "--groups=2,3;1,4",
                         "--attempts=0", "--backtrack=0")
    receipts = [json.loads(row.split("lyric result: ", 1)[1])
                for row in old.splitlines() if "lyric result: " in row]
    # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): the old
    # premise's L2~L3 (four/own) is no longer unresolved -- it holds under
    # one reading, so both pairs are judged and the run certifies at exit 0
    # with nothing to repair. superseded: rc 2, uncertified, rhyme:2:3:0
    # refused, NO_PROGRESS.
    # 2026-10-02, THE BOUND-WORD RULE (M-317): four/own held only through
    # OTHER words of the two lines. A group now holds when its bound words
    # relate, and four/own share neither vowel nor coda, so the pair is
    # JUDGED AND VIOLATED: still certified (nothing refused), but with no
    # attempts the run stops at NO_PROGRESS with L3 open, exit 3.
    # superseded: rc 0, SUCCESS.
    check("the old premise is JUDGED: every pair answered, nothing refused, "
          "and L2~L3 is a violation the run leaves open at exit 3",
          rc_old == 3 and receipts
          and receipts[-1]["coverage"]["certified"] is True
          and receipts[-1]["coverage"]["refused_obligations"] == []
          and receipts[-1].get("stop_reason") == "NO_PROGRESS"
          and receipts[-1].get("unresolved_lines") == [3]
          and receipts[-1].get("final_draft") == quatrain,
          f"rc {rc_old}")
    # The negative control keeps its subject on a genuinely unresolved pair:
    # L3's end word is one no dictionary reads, so L2~L3 cannot be judged.
    unread = os.path.join(d, "unread-premise.txt")
    unread_lines = list(quatrain)
    # ~~qzzxv~~ (a typed non-word; 2026-12-08): a drawn one.
    _nw = CL.nonword("test_verbs/§20 unread end word")
    if _nw[:-1] in CL.cmudict():
        raise AssertionError(f"PREMISE: the non-word {_nw!r} is read")
    unread_lines[2] = " ".join(unread_lines[2].split()[:-1] + [_nw])
    with open(unread, "w") as fh:
        fh.write("\n".join(unread_lines) + "\n")
    rc_unr, unr, _ = run("revise", unread, "--groups=2,3;1,4",
                         "--attempts=0", "--backtrack=0")
    receipts = [json.loads(row.split("lyric result: ", 1)[1])
                for row in unr.splitlines() if "lyric result: " in row]
    check("the old unresolved-reading premise refuses certification instead of inventing a repair",
          unread_lines[2].endswith(f" {_nw}")
          and rc_unr == 2 and receipts and not receipts[-1]["coverage"]["certified"]
          and receipts[-1]["coverage"]["refused_obligations"] == ["rhyme:2:3:0"]
          and receipts[-1].get("unresolved_lines") == [3]
          and receipts[-1].get("final_draft") == unread_lines,
          f"rc {rc_unr}")

    # ~~"My kettle whistles by the stove" / "Your fingers brush a little
    # leaf"~~ and the answer ~~"Your fingers brush my heavy coat"~~ (typed;
    # 2026-12-08, "seeds, not typed lines"): drawn. PREMISE: L1 and the
    # answer are the first drawn pair sharing their stressed vowel without
    # rhyming (stove/coat); L2 ends on another stressed vowel (stove/leaf).
    _p = CL.filter_from(words="5-7", plain=True, is_readable=True, keyed=True)
    _a, answer = next(p for p in CL.draw_pairs(
        8, "test_verbs/§20 defer/couplet", "assonance", where=_p)
        if CL.end_key(p[0], "rhyme") != CL.end_key(p[1], "rhyme"))
    original = [_a] + CL.lines(1, "test_verbs/§20 defer/other", where=lambda l:
                               _p(l) and CL.end_key(l, "assonance")[:1]
                               != CL.end_key(_a, "assonance")[:1])
    draft, state = os.path.join(d, "draft.txt"), os.path.join(d, "state.json")
    with open(draft, "w") as fh:
        fh.write("\n".join(original) + "\n")
    mand = ("AA", "--relation=class:ASSONANCE")
    rc, out, _ = run("revise", draft, *mand, f"--propose=defer:{state}", expect_rc=4)
    check("the first run SUSPENDS at its own exit 4 rather than guessing a line",
          rc == 4 and "SUSPENDED" in out and rc not in (0, 2, 3), f"rc {rc}")
    st = json.load(open(state))
    check("the state names the precise requested line and leaves an empty answer slot",
          st.get("pending") and st["pending"]["answer"] is None
          and st["pending"]["record"]["line"] == 2
          and len(st["pending"]["prompt"].splitlines()) > 20)
    check("the progress journal retains exact original and accepted lyrics",
          st["input_draft"] == original and st["accepted_lines"] == original)

    rc2, out2, _ = run("revise", draft, *mand, f"--propose=defer:{state}", expect_rc=4)
    check("re-running WITHOUT an answer neither advances nor emits a final draft",
          rc2 == 4 and "SUSPENDED" in out2 and "FINAL DRAFT" not in out2, f"rc {rc2}")
    # ~~"line one\nline two"~~ (typed; 2026-12-08): two drawn lines.
    st["pending"]["answer"] = "\n".join(CL.lines(
        2, "test_verbs/§20 malformed two-line answer"))
    json.dump(st, open(state, "w"))
    rc3, out3, _ = run("revise", draft, *mand, f"--propose=defer:{state}", expect_rc=2)
    check("a malformed multi-line answer REFUSES without folding any proposed text",
          rc3 == 2 and "REFUSED" in out3
          and json.load(open(state))["answered"] == st["answered"], f"rc {rc3}")

    st["pending"]["answer"] = answer
    json.dump(st, open(state, "w"))
    rc, out, _ = run("revise", draft, *mand, f"--propose=defer:{state}")
    check("one independently verified answer drives the loop to SUCCESS", rc == 0 and "SUCCESS" in out, f"rc {rc}")
    st = json.load(open(state))
    check("EXACTLY ONE line was asked about and answered — L2 of the declared assonance pair",
          [r["line"] for r in st["answered"]["propose"]] == [2]
          and not st["answered"]["propose_group"])
    check("only the answered line changed, and the exact accepted artifact is preserved",
          "* L2: " + answer in out and "* L1:" not in out
          and st["accepted_lines"] == [original[0], answer])
    check("a converged run has no pending request and names its stop and original draft",
          st["pending"] is None and st["complete"]["stop"] == "success"
          and st["complete"]["exit"] == 0 and len(st["complete"]["draft"]) == 12
          and st["complete"]["flagged_lines"] == []
          and "pass_flagged_lines" not in st)
    check("every answer names the draft it was requested against",
          all(len(r.get("draft", "")) == 12 for r in st["answered"]["propose"]))
    rc6, out6, _ = run("revise", draft, *mand, f"--propose=defer:{state}")
    check("re-running the finished state is disclosed and reproduces its exact stop",
          rc6 == 0 and "THIS STATE IS COMPLETE" in out6 and "SUCCESS" in out6
          and "SUSPENDED" not in out6, f"rc {rc6}")
    rep = os.path.join(d, "replay.json")
    json.dump(st["answered"], open(rep, "w"))
    rc4, out4, _ = run("revise", draft, *mand, f"--propose=replay:{rep}")
    check("the answered journal independently replays the same change without any writer",
          rc4 == 0 and "* L2: " + answer in out4 and "* L1:" not in out4)
    # The journal names the reader scheme its answers were asked under, and
    # the replay reads under it; another declared scheme refuses.
    check("the answered journal carries its reader scheme",
          st["answered"].get("reader_scheme") == "v2" == st.get("reader_scheme"))
    rc7, out7, _ = run("revise", draft, *mand, f"--propose=replay:{rep}",
                       "--reader-scheme=v1", expect_rc=2)
    check("a replay under a contrary declared reader scheme refuses",
          rc7 == 2 and "READER_SCHEME_MISMATCH" in out7, f"rc {rc7}")
    rc5, out5, _ = run("revise", draft, *mand, "--propose=defer", expect_rc=2)
    check("defer without a PATH refuses as an invalid flag", rc5 == 2 and "REFUSED" in out5)


#: Both pairs rhyme; L1/L3 is same-spelled (as town/down was) and L2/L4 is
#: modal (as four/more was). Their writing-policy flags keep the draft open
#: without optional pursuit. ~~MODAL_DRAFT, four typed lines~~ (typed;
#: 2026-12-08, "seeds, not typed lines"): drawn by `_modal_draft`.
_MODAL = []


def _modal_draft():
    """-> four drawn lines of five to nine words, drawn once a process.
    PREMISES, chosen by the tables the two bans read and never by their
    verdicts: L1 and L3 end on two one-syllable words with one spelled
    ending that begin differently (one sound twice is allowed), the
    same-spelled class HOMEOTELEUTON bans; L2 ends on a word whose commonest
    rhyme partner in the song collection (`quality/frequency.py`'s eng-song
    counts, 20 or more) is spelled differently, and L4 ends on that partner,
    the head MODAL_RHYME bans."""
    if not _MODAL:
        from quality import frequency as FREQ
        fits = CL.filter_from(words="5-9", plain=True, is_readable=True)
        l1, l3 = next((a, b) for a, b in CL.draw_pairs(
            8, "test_verbs/§21 same-spelled pair", "rhyme", where=fits,
            like_spelling=True)
            if CL.initial_onset(CL.words_of(a)[-1])
            != CL.initial_onset(CL.words_of(b)[-1]))

        def top(line):
            call = CL.words_of(line)[-1]
            head = FREQ.LAYER.conditional(
                "eng-song", call, scoring=FREQ.UNSEEN).most_common(1)
            if not head or head[0][1] < 20:
                return None
            partner = head[0][0]
            if (partner not in CL.cmudict()
                    or CL.spelled_end(partner) == CL.spelled_end(call)
                    or CL.end_key(partner, "rhyme")
                    != CL.end_key(call, "rhyme")):
                return None
            return partner
        l2, partner = next((l, top(l)) for l in CL.lines(
            60, "test_verbs/§21 modal call", where=fits) if top(l))
        l4 = CL.lines(1, "test_verbs/§21 modal partner", min_files=1,
                      where=lambda l: fits(l)
                      and CL.words_of(l)[-1] == partner)[0]
        _MODAL.extend(" ".join(CL.words_of(l)) for l in (l1, l2, l3, l4))
    return list(_MODAL)


def test_the_loop_pursues_a_note_it_can_brief():
    print("\n21. writing bans stay open without optional `--pursue=`")
    d = tempfile.mkdtemp()
    draft = os.path.join(d, "modal.txt")
    with open(draft, "w") as fh:
        fh.write("\n".join(_modal_draft()) + "\n")
    mand = "--groups=1,3;2,4"
    ban_codes = {"HOMEOTELEUTON", "MODAL_RHYME"}

    rc0, out0, _ = run("brief", draft, mand)
    check("the fixture's pairs rhyme but both writing bans are mandatory flags",
          all(re.search(r"\[FLAG\] " + code, out0) for code in ban_codes)
          and "SCHEME_VIOLATION" not in out0,
          f"rc {rc0}; same-spelled and evidenced modal rhymes are blocked")

    rc1, base, _ = run("revise", draft, mand, expect_rc=3)
    base_result = _machine_result(base)
    base_bans = {f.get("code") for f in base_result.get("findings", [])
                 if f.get("severity") == "flag" and f.get("code") in ban_codes}
    check("WITHOUT --pursue the loop cannot finish a prohibited rhyme draft",
          rc1 == 3 and base_result.get("stop") != "success"
          and base_result.get("rounds", 0) >= 1
          and base_bans == ban_codes
          and {3, 4} <= set(base_result.get("unresolved_lines", []))
          # the flagged subset, published beside the open lines (Refs #665):
          # every open line here carries a mandatory writing-ban flag
          and base_result.get("flagged_lines")
          == base_result.get("unresolved_lines")
          and base_result.get("final_draft") == _modal_draft(),
          f"rc {rc1}; stop {base_result.get('stop')}; bans {sorted(base_bans)}")

    # Asking to pursue these codes cannot remove mandatory writing flags.
    pursue = "--pursue=MODAL_RHYME,HOMEOTELEUTON,PREDICTABLE_RHYME,SHARED_SUFFIX"
    rc2, out2, _ = run("revise", draft, mand, pursue, expect_rc=3)
    pursued_result = _machine_result(out2)
    pursued_bans = {f.get("code") for f in pursued_result.get("findings", [])
                    if f.get("severity") == "flag" and f.get("code") in ban_codes}
    check("explicit pursuit keeps the same unresolved bans and unchanged draft",
          rc2 == 3 and pursued_result.get("stop") == base_result.get("stop")
          and pursued_result.get("rounds", 0) >= 1
          and pursued_bans == ban_codes
          and {3, 4} <= set(pursued_result.get("unresolved_lines", []))
          and pursued_result.get("final_draft") == _modal_draft(),
          f"rc {rc2}; stop {pursued_result.get('stop')}; bans {sorted(pursued_bans)}")

    # Optional note pursuit changes which questions the loop asks, never
    # what verification accepts. Writing policy is the same in both arms.
    import quality.revise as RV
    lex, dec = lh.Lexicon(), lh.Declaration()
    before = _modal_draft()
    after = _modal_draft()
    # ~~"...never once looked on"~~ (typed; 2026-12-08): L3 with its end
    # word swapped for a drawn word that does not rhyme with L1's.
    after[2] = " ".join(after[2].split()[:-1] + [CL.draw_words(
        1, "test_verbs/§21 unrhymed end word", where=lambda w:
        w in CL.cmudict() and CL.end_key(w, "rhyme")
        != CL.end_key(before[0], "rhyme"))[0]["word"]])
    groups = [[1, 3], [2, 4]]
    plain = RV.Reviser(lex=lex, decl=dec, writing=True).verify(before, after, groups)
    pursued = RV.Reviser(lex=lex, decl=dec, writing=True,
                         rdecl=RV.ReviseDeclaration(
                             pursue=frozenset({"MODAL_RHYME"}))
                         ).verify(before, after, groups)
    check("optional pursuit leaves the writing verifier's decision unchanged",
          all(plain.get(k) == pursued.get(k)
              for k in ("accepted", "fixed", "broken", "new", "new_flags")),
          f"accepted {plain.get('accepted')} vs {pursued.get('accepted')}")

    # ONLY `revise` RUNS A LOOP, and this flag was added to the block SHARED by
    # brief/verify/revise/song, so on three of the four it changed no output --
    # and PRINTED ITS DISCLOSURE ANYWAY, telling a caller "the loop keeps asking
    # on a line carrying one" on verbs that run no loop at all. A silent no-op
    # is doctrine 1; a no-op that ANNOUNCES ITSELF AS WORKING is that plus a
    # false sentence in the report a writer reads to decide whether the draft is
    # finished. `--propose` has carried this same refusal one flag over since it
    # landed, so the shape was already in this file when the gap was made.
    #
    # THESE THREE WERE WRITTEN ONCE, DELETED BY MY OWN NEXT EDIT, AND RESTORED.
    # The rewrite of the assertion just above spliced the file between two
    # anchors and these sat between them. The suite went green because a
    # deleted assertion cannot fail -- which is this file's whole subject,
    # committed by the commit that fixed it.
    for verb, extra in (("brief", []), ("song", []), ("verify", [draft])):
        rcx, outx, _ = run(verb, draft, *extra, mand, "--pursue=MODAL_RHYME",
                           expect_rc=2)
        check(f"`--pursue` on `{verb}` REFUSES rather than announcing a loop "
              f"it does not run",
              rcx == 2 and "REFUSED" in outx and "PURSUING" not in outx,
              f"rc {rcx}")

    rc3, out3, _ = run("brief", draft, mand, "--pursue=HOOK_ABSENT",
                       expect_rc=2)
    # THE MESSAGE, not just the code. `_no_unknown_flags_or_refuse` already
    # exits 2 on any flag it does not know, so `rc == 2` alone passes against
    # a build that never heard of `--pursue` -- measured, then tightened.
    check("a code `brief()` cannot offer a field for REFUSES BY NAME",
          rc3 == 2 and "cannot offer a candidate field" in out3
          and "RHYME_FINDINGS" in out3,
          "an inert coordinate would let a writer believe the loop was "
          "looking when it never was")


def test_the_candidate_field_says_which_ordering_it_is():
    print("\n22. `candidates --modal` — two orderings, one question, and the "
          "verb now says which it answered (FIXED 2026-08-15)")
    # THE DEFECT: this verb ranks by RHYME SCORE; the loop's modal exclusion
    # ~~ranks by FREQUENCY~~ ranks by the song-corpus conditional over the
    # grader-accepted pool (tier 1 bans the same-spelled class without
    # limit; tier 2 bans at most `modal_exclusion` partners, ranked by that
    # conditional and evidence-gated since 2026-09-25, `MISSING.md` M-310;
    # struck 2026-09-25). Two answers to "is
    # this rhyme too predictable", and the one reachable from the command
    # line is not the one the grader enforces. Found by using the verb to
    # pre-screen a rhyme and having the loop reject the result anyway.
    rc, out, _ = run("candidates", "lines", "7")
    check("the default output NAMES its ordering and points at the other",
          rc == 0 and "ORDERED BY RHYME SCORE" in out and "--modal" in out,
          "silence here is what made the two lists look like one list")

    rc2, out2, _ = run("candidates", "lines", "7", "--modal")
    check("--modal prints the FORBIDDEN set with its exclusion count",
          rc2 == 0 and "FORBIDDEN (modal" in out2
          and "modal_exclusion=" in out2)

    score_rank = [c["word"] for c in
                  lh.CandidateEngine(lh.Lexicon(), lh.Declaration())
                  .candidates("lines", 7)["candidates"]]
    score_top = set(score_rank)
    forb_order = [w.strip() for w in
                  out2.split("modal_exclusion=")[1].split(":\n")[1]
                  .splitlines()[0].split(",") if w.strip()]
    forb = set(forb_order)
    # LIKE WITH LIKE — 2026-08-15. This compared a 7-word score list against
    # a 6-word FORBIDDEN set (`candidates lines 7` vs `modal_exclusion=6`),
    # so `!=` held on CARDINALITY whatever the content: measured, a mutant
    # making `--modal` a pure truncation of the score list — the literal
    # relabelling this check is named after — passed it, and its own detail
    # line printed the modal set as a strict subset while calling the two
    # "genuinely DIFFER". Cut the score list to the same length first, and
    # assert the ORDERING as well as the membership, since two rankings over
    # the same words are still two different answers.
    check("the two sets genuinely DIFFER — this is not a relabelling",
          set(score_rank[:len(forb_order)]) != forb
          and score_rank[:len(forb_order)] != forb_order,
          f"score-ranked {score_rank[:len(forb_order)]} vs "
          f"modal {forb_order}")
    check("and they overlap rather than being disjoint — the same question "
          "asked two ways, not two unrelated lists",
          score_top & forb,
          f"{len(score_top & forb)} word(s) in common")

    # NO WORD LIST IN A BRIEF (2026-10-27, D6 on #519): `brief` forbids
    # nothing now, so there is no set for the `candidates --modal` verb to
    # agree with. The two checks that read `brief` on the typed modal draft
    # here -- no FORBIDDEN or offered list, and the incumbent rule on its own
    # line -- were REMOVED 2026-12-08 (owner: delete what drawn input already
    # covers); §55 checks the same brief output on drawn lines.
    # THE EQUALITY THOSE CHECKS READ (the brief's list against the verb's)
    # PASSED FOR AN UNSTATED REASON UNTIL 2026-08-16: `brief()` used to APPEND
    # the incumbent to the list the verb prints, and nothing was appended only
    # because both briefed lines of the typed draft ended on a word already
    # inside its own modal head. The two rules are two fields now, so the
    # equality held BY CONSTRUCTION; the check below pins that in the source
    # rather than on a fixture.
    _rv_src = open(os.path.join(HERE, "revise.py")).read()
    check("...and the equality above is now STRUCTURAL rather than a "
          "property of this fixture: the incumbent is on a different field, "
          "so no end word can ever be appended to the modal list",
          "forbidden_incumbent" in _rv_src
          and "forbidden_modal.append(cur)" not in _rv_src,
          "the append that made this equality coincidental is gone")


def test_the_last_two_traceback_shapes_refuse():
    print("\n23. a missing ARGUMENT and a missing FILE refuse instead of "
          "tracebacking (FIXED 2026-08-15)")
    # Every verb here was given ONE refusal shape a piece at a time -- an OOV
    # `candidates` query, `--fallback=bogus`, a blueprint/draft mismatch,
    # `song`'s private handler, `--propose`'s vocabulary. TWO CLASSES were
    # covered on no verb at all, because no single verb owned them: a missing
    # positional (IndexError) and a named file that is not there
    # (FileNotFoundError). Both exited 1 -- Python's own uncaught-exception
    # code -- so a caller reading 1 as "the harness crashed" was right and had
    # no way to tell it from "my arguments were wrong" (doctrine 20).
    d = tempfile.mkdtemp()
    good = os.path.join(d, "q.txt")
    # Four sung lines drawn by seed (2026-12-08, the owner's rule "seeds, not
    # typed lines"; ~~"the cat sat on the mat / a dog ran through the fog /
    # he wore a battered hat / it vanished in the bog"~~, typed).
    from quality import corpus_lines as CL
    with open(good, "w") as fh:
        fh.write("\n".join(CL.lines(4, "test_verbs/§23 a real run", where=(
            CL.filter_from(words="4-8", plain=True, is_readable=True)))) + "\n")
    gone = os.path.join(d, "not-here.txt")

    rc, out, err = run("brief", expect_rc=2)
    check("a missing required argument REFUSES at 2, not 1",
          rc == 2 and "REFUSED" in out and "Traceback" not in err,
          f"rc {rc}")
    check("and it names the verb and the count it actually received",
          "brief" in out or "(no verb)" in out, out.strip().splitlines()[:1])
    # NOT COLLAPSED (doctrine 20): an IndexError four frames inside a grader is
    # a DEFECT in this file, not the caller's mistake, and the refusal has to
    # say so rather than blame whoever typed the command.
    check("and it says a complete command line reaching it is a DEFECT",
          "DEFECT" in out and "IndexError" in out,
          "the two readings are stated, not merged into one message")

    rc2, out2, err2 = run("brief", gone, "ABAB", expect_rc=2)
    check("a named file that is not there REFUSES at 2, not 1",
          rc2 == 2 and "REFUSED" in out2 and "Traceback" not in err2,
          f"rc {rc2}")
    check("and it names the path and the OS's own reason",
          "not-here.txt" in out2 and "No such file" in out2)

    rc3, out3, _ = run("brief", good, "ABAB")
    check("a REAL run is untouched — this catches errors, not results",
          rc3 == 0 and "REFUSED" not in out3, f"rc {rc3}")


def _ci_runnable_text(src):
    """ci.yml with every line that cannot EXECUTE removed: full-line comments
    (YAML's own, and the shell's inside a `run:` block) and `name:` labels.
    What is left is the text a runner can actually run."""
    return "\n".join(l for l in src.splitlines()
                     if not re.match(r"\s*(?:#|-?\s*name:)", l))


#: An npm script is REACHED by `npm test`, `npm run NAME`, or
#: `scripts/run_parallel.js NAME` (which reads NAME's own text out of
#: package.json and follows its `npm run` links; see that file's header).
_NPM_REF = re.compile(r"\bnpm\s+(?:run(?:-script)?\s+([\w:.-]+)|(test)\b)"
                      r"|run_parallel\.js\s+([\w:.-]+)")


def _npm_reached_suites(runnable, scripts):
    """-> the `quality/test_X.py` stems that package.json scripts RUN,
    counting only the scripts an `npm` call in `runnable` reaches."""
    todo = [a or b or c for a, b, c in _NPM_REF.findall(runnable)]
    seen, stems = set(), set()
    while todo:
        name = todo.pop()
        if name in seen or name not in scripts:
            continue
        seen.add(name)
        body = scripts[name]
        stems |= set(re.findall(r"quality/test_([a-z0-9_]+)\.py", body))
        todo += [a or b or c for a, b, c in _NPM_REF.findall(body)]
    return stems


def _ci_accounted(src, scripts):
    """-> the suite stems ci.yml RUNS: the words of its `for f in ...; do`
    loops, every `quality/test_X.py` on a line that can execute, and every
    one a package.json script reached from such a line runs."""
    code = _ci_runnable_text(src)
    named = set()
    for m in re.finditer(r"for f in ([\s\S]*?); do", code):
        named |= {w for w in m.group(1).replace("\\", "").split() if w}
    named |= set(re.findall(r"quality/test_([a-z0-9_]+)\.py", code))
    return named | _npm_reached_suites(code, scripts)


def test_every_test_file_is_accounted_for_by_ci():
    print("\n24. every quality/test_*.py is RUN, REFUSED BY NAME, or the "
          "census fails (FIXED 2026-08-15)")
    # THE DEFECT THIS CLOSES, found by this repo's own CI audit: 48 test files
    # existed and 46 were accounted for. `test_propose.py` and
    # `test_verify_entries.py` were in no step, no npm script, and had no
    # caller -- written, green, and executed by no automated thing. The
    # expensive one was `test_propose.py`, whose §7c/§7d are the ONLY
    # assertions that cross the tier-1/tier-2 proposer seam for real: the very
    # check written because the two flanking suites could not see the defect
    # was itself reachable by no runner. Import reachability is not invocation
    # reachability, one level up, at the test file.
    #
    # A NAMED LIST IS RIGHT AND HAS A MIRROR-IMAGE DEFECT. Globbing is how a
    # 53-CPU-minute sweep arrives in CI without anybody deciding it should, so
    # ci.yml names its suites on purpose. But a hand-kept list does not notice
    # a file added later, because A LIST THAT IS SHORT LOOKS EXACTLY LIKE A
    # LIST THAT IS COMPLETE. ci.yml's own comment states the arithmetic and
    # then says it "is a check a human has to run" -- which is doctrine 48
    # written down beside the thing it condemns. This is that check, run.
    #
    # AND THE CENSUS HAD A BLIND SPOT OF ITS OWN, CLOSED 2026-09-26 (harness
    # cleanup audit). It counted a suite as accounted for when
    # `quality/test_X.py` appeared ANYWHERE in ci.yml — comments and step
    # labels included — and never read package.json. Two suites
    # (`session_repairs`, `pronunciation_choices`) were accounted for ONLY by a
    # comment saying `npm test` runs them: true, but had that npm line dropped
    # them this section would have stayed green, and so would any future suite
    # merely MENTIONED in a comment. It now reads the lines that can EXECUTE
    # (`_ci_runnable_text`) plus the package.json scripts an `npm` call on
    # those lines reaches (`_npm_reached_suites`), and the CONTROL below
    # plants the old blind spot's shape and requires it to be reported.
    ci = os.path.join(ROOT, "..", ".github", "workflows", "ci.yml")
    src = open(ci, encoding="utf-8").read()
    with open(os.path.join(ROOT, "..", "package.json"), encoding="utf-8") as fh:
        scripts = json.load(fh).get("scripts", {})
    on_disk = {os.path.basename(p)[len("test_"):-len(".py")]
               for p in glob.glob(os.path.join(ROOT, "quality", "test_*.py"))}
    # Every name a runnable line reaches: the cheap loop, the revision step,
    # the jobs of their own, and the npm gate.
    named = _ci_accounted(src, scripts)
    orphans = sorted(on_disk - named)
    check("no test file is executed and named by NOTHING in ci.yml",
          not orphans,
          f"{len(on_disk)} on disk, {len(on_disk & named)} accounted for; "
          f"ORPHANS: {orphans or 'none'}")
    ghosts = sorted(n for n in named
                    if not os.path.exists(
                        os.path.join(ROOT, "quality", f"test_{n}.py")))
    check("and ci.yml names no suite that does not exist on disk",
          not ghosts, f"named-but-missing: {ghosts or 'none'}")
    # THE CONTROL (doctrine 48: a census that cannot fail is decoration). A
    # suite named only in a comment, only in a step label and only in an npm
    # script no CI line reaches is exactly what the old census PASSED; it
    # must be an orphan now. And the npm route must be two-sided: the same
    # script, once a runnable line calls it, must account for the suite.
    planted = "zz_planted_orphan"
    salted = (src + f"\n      # quality/test_{planted}.py, named in a comment"
              f"\n      - name: quality/test_{planted}.py in a label\n")
    unreached = dict(scripts, **{
        "zz:planted": f"python3 lyric-harness/quality/test_{planted}.py"})
    blind = planted in _ci_accounted(salted, unreached)
    check("CONTROL: a suite named only in a ci.yml comment, a `- name:` "
          "label and an npm script nothing runs is reported as an ORPHAN",
          not blind, f"test_{planted}.py planted in all three places: "
          f"{'ACCOUNTED FOR — the census reads text that cannot execute' if blind else 'orphan'}")
    heard = planted in _ci_accounted(
        salted + "        run: npm run zz:planted\n", unreached)
    check("CONTROL: ...and the same npm script, once a runnable ci.yml line "
          "calls it, accounts for the suite (the npm route is READ)",
          heard, f"`run: npm run zz:planted` added: "
          f"{'accounted for' if heard else 'STILL AN ORPHAN'}")
    # THE OFFLINE RESEARCH TOOLS (declared 2026-09-26, the owner's ruling:
    # declare, do not delete). `data/labels/*` holds five builders, a shared
    # helper and `verify.py`, a 24-assertion suite this census never saw
    # because it globs `quality/test_*.py`. CI cannot run any of them -- they
    # fetch their inputs -- so they are accounted for by DECLARATION, in the
    # one table `wiring` prints: every .py under data/ must have a row saying
    # how it is run, and every row must name a file that exists.
    offline = set()
    for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "data")):
        offline |= {os.path.relpath(os.path.join(dirpath, f), ROOT)
                    .replace(os.sep, "/") for f in files if f.endswith(".py")}
    declared = set(lh.OFFLINE_RESEARCH_TOOLS)
    check("every .py under data/ -- the offline label builders and their "
          "verify.py -- is DECLARED with how it is run, and no declared tool "
          "is missing",
          bool(declared) and offline == declared,
          f"{len(offline)} on disk, {len(declared)} declared; undeclared: "
          f"{sorted(offline - declared) or 'none'}; ghosts: "
          f"{sorted(declared - offline) or 'none'}")
    via_npm = sorted((named - _ci_accounted(src, {})) & on_disk)
    check("the suites only `npm test` runs are accounted for THROUGH "
          "package.json, not through the ci.yml comment that names them",
          bool(via_npm), f"accounted only via npm: {via_npm or 'none'}")
    # The label a reader trusts must equal the list it labels. The struck
    # (`~~...~~`) line is history under doctrine 17 and is deliberately skipped.
    live = [l for l in src.splitlines()
            if "cheap suites" in l and l.lstrip().startswith("- name:")]
    if live:
        want = int(re.search(r"The (\d+) cheap suites", live[0]).group(1))
        got = len({w for w in re.search(r"for f in ([\s\S]*?); do", src)
                   .group(1).replace("\\", "").split() if w})
        check("the cheap step's LABEL equals the length of its own list",
              want == got, f"label {want}, list {got}")


def test_a_near_miss_flag_refuses_on_the_reviser_verbs():
    print("\n25. a MISSPELLED flag refuses on brief/verify/revise/song "
          "instead of producing the same bytes as omitting it (FIXED "
          "2026-08-15)")
    # `_no_unknown_flags_or_refuse` was written when `--isochronus` was caught
    # in `fit`, and `fit` was its ONLY caller -- one verb of 28. The guard
    # existed, was documented, was tested, and every other verb swallowed
    # unrecognised flags. Import reachability is not invocation reachability,
    # at the guard written for exactly this.
    #
    # WHAT IT COST, and it is the worst available shape: a near-miss spelling
    # produced BYTE-IDENTICAL output to omitting the flag, at exit 0. There
    # was nothing to notice. `revise --propse=defer:PATH` ran the STUB -- a
    # word-splicer -- where the caller had asked for the deferred loop that
    # refuses to advance without a writer, and the report did not say which
    # had run. `brief --blueprnt=BP` dropped meter AND song-function while
    # printing "BLUEPRINT: none declared".
    d = tempfile.mkdtemp()
    q = os.path.join(d, "q.txt")
    # ABAB over two drawn like-spelled rhyme pairs (2026-12-08, the owner's
    # rule "seeds, not typed lines"; ~~"the cat sat on the mat / a dog ran
    # through the fog / he wore a battered hat / it vanished in the bog"~~,
    # typed). The stub check below needs mat/hat and fog/bog's profile: each
    # pair rhymes on one spelled ending (`like_spelling`), the two pairs on
    # different vowels.
    from quality import corpus_lines as CL
    (_a1, _a3), (_b2, _b4) = CL.draw_pairs(
        2, "test_verbs/§25 like-spelled ABAB", "rhyme", like_spelling=True,
        where=CL.filter_from(words="4-8", plain=True, is_readable=True))
    if CL.end_key(_a1, "assonance")[:1] == CL.end_key(_b2, "assonance")[:1]:
        raise AssertionError(f"PREMISE: the two pairs share a vowel: {_a1!r} / {_b2!r}")
    with open(q, "w") as fh:
        fh.write("\n".join([_a1, _b2, _a3, _b4]) + "\n")
    # The example song is the drawn one (2026-12-08, the owner's rule "seeds,
    # not typed lines"; ~~fixtures/song.blueprint.json, fixtures/song.txt~~,
    # typed): `EXAMPLE_BP`/`EXAMPLE_TXT`, the same structure.
    bp = EXAMPLE_BP

    # THE NEAR MISSES, one per flag these verbs actually declare.
    for typo in ("--nope", "--blueprnt=" + bp, "--isochronus",
                 "--propse=stub", "--pursu=MODAL_RHYME", "--subdivison=2"):
        rc, out, err = run("brief", q, "ABAB", typo, expect_rc=2)
        check(f"`brief` refuses {typo.split('=')[0]}",
              rc == 2 and "REFUSED" in out and "Traceback" not in err,
              f"rc {rc}")
    check("and the refusal NAMES the flag and the whole vocabulary",
          all(s in run("brief", q, "ABAB", "--propse=stub")[1]
              for s in ("'--propse'", "--propose=", "--groups=", "--cliques")),
          "a refusal that does not name the alternatives is a shrug")

    for verb, extra in (("verify", [q]), ("revise", []), ("song", [])):
        if verb == "song":
            rc, out, _ = run("song", bp, EXAMPLE_TXT,
                             "--cliques", "--isochronus", expect_rc=2)
        else:
            rc, out, _ = run(verb, q, *extra, "ABAB", "--nope", expect_rc=2)
        check(f"`{verb}` refuses an unrecognised flag too", rc == 2
              and "REFUSED" in out, f"rc {rc}")

    # THE OTHER HALF, and it is the half a guard like this gets wrong: every
    # flag these verbs DO declare must still run.
    for good in ("--groups=1,3;2,4", "--cliques", "--returns=1,3"):
        rc, out, _ = run("brief", q, good)
        check(f"`{good.split('=')[0]}` still runs", rc == 0
              and "REFUSED" not in out, f"rc {rc}")
    rc, out, _ = run("revise", q, "ABAB", "--propose=stub")
    # A recognized proposer runs, but cannot certify these same-spelled rhymes.
    # Pin the actual bans separately from the flag-spelling acceptance check.
    check("`--propose=stub` still runs", rc == 3 and "REFUSED" not in out
          and "PROPOSER: stub" in out, f"rc {rc}")
    result = _machine_result(out)
    check("the stub leaves the fixture's two prohibited rhyme pairs standing",
          [(f["code"], f["locations"]) for f in result.get("findings", [])
           if f.get("severity") == "flag"] ==
          [("HOMEOTELEUTON", [1, 3]), ("HOMEOTELEUTON", [2, 4])]
          and result.get("stop_reason") == "NO_PROGRESS"
          and result.get("unresolved_lines") == [3, 4])


def test_a_file_the_harness_cannot_read_refuses_on_every_verb():
    print("\n26. an UNDECODABLE file and a MISTYPED path refuse on every verb "
          "that reads a lyric (FIXED 2026-08-15)")
    # §23 closed a MISSING file and this closes the two shapes it did not
    # reach, both found by sweeping the verbs rather than by reading the code.
    #
    #   UNDECODABLE. `open(path, encoding="utf-8")` raises
    #   `UnicodeDecodeError`, which is a `ValueError` -- so §23's `except
    #   OSError` never saw it and seven verbs exited 1 with a traceback.
    #   MEASURED at 6d204a7 on one eight-byte binary: chains graph density
    #   relations qafiya partition refrain -> 1.
    #
    #   AND `readability` -> 0, WHICH IS THE ONE WORTH THE COMMIT. That verb
    #   exists to answer "how much of this text could not be read", its
    #   reader carried `errors="replace"`, and it printed `countable line
    #   ends 1   read 1   REFUSED 0   (0.00%)` on a file it could not decode
    #   at all. A refusal counter answering 0.00% about its own failure to
    #   ingest, at the success exit code (doctrine 48, in the report's
    #   headline).
    #
    #   MISTYPED PATH. `qafiya`/`partition` are `FILE|L...` and decided with
    #   `os.path.exists`, so an absent path fell through to the LINE reading
    #   and was GRADED: `qafiya nope.txt` printed `L1 (txt)` -- the file
    #   extension scored as the rhyme word -- at exit 0.
    d = tempfile.mkdtemp()
    good = os.path.join(d, "q.txt")
    # Drawn by seed (2026-12-08, the owner's rule "seeds, not typed lines"):
    # four sung lines for ~~"the cat sat on the mat / a dog ran through the
    # fog / he wore a battered hat / it vanished in the bog"~~, one bared
    # line for ~~"the cattle waded through the silt"~~, and a rhyming word
    # pair for ~~"silt"~~ and ~~"the silt" / "rebuilt"~~ (typed).
    from quality import corpus_lines as CL
    _plain = CL.filter_from(words="4-8", plain=True, is_readable=True)
    with open(good, "w") as fh:
        fh.write("\n".join(CL.lines(4, "test_verbs/§26 a real lyric",
                                    where=_plain)) + "\n")
    _line = " ".join(CL.words_of(CL.lines(1, "test_verbs/§26 a real line",
                                          where=_plain)[0]))
    (_w1, _w2), = CL.draw_word_pairs(1, "test_verbs/§26 bare words", "rhyme")
    # The verb reads a token as a FILE when that path exists, so none may.
    if any(os.path.exists(os.path.join(ROOT, t)) for t in (_line, _w1, _w2)):
        raise AssertionError(f"PREMISE: a drawn token names a path: {_line!r} {_w1!r} {_w2!r}")
    binary = os.path.join(d, "bad.bin")
    with open(binary, "wb") as fh:
        fh.write(b"\xff\xfe\x00\x80bad\xc3\x28")
    gone = os.path.join(d, "nope.txt")

    # ONE SHAPE ON EVERY VERB, which is the point of a sweep rather than a
    # case: these were fixed one at a time before and that is how two whole
    # classes went uncovered.
    reading = (("chains", [binary]), ("graph", [binary]),
               ("density", [binary]), ("relations", [binary]),
               ("readability", [binary]), ("qafiya", [binary]),
               ("partition", [binary]), ("refrain", ["villanelle", binary]),
               ("brief", [binary, "ABAB"]), ("revise", [binary, "ABAB"]),
               ("verify", [binary, binary, "ABAB"]))
    for verb, argv in reading:
        rc, out, err = run(verb, *argv, expect_rc=2)
        check(f"`{verb}` REFUSES an undecodable file at 2, not 1",
              rc == 2 and "REFUSED" in out and "Traceback" not in err,
              f"rc {rc}")
    rc, out, _ = run("chains", binary, expect_rc=2)
    check("and the refusal names the PATH, the BYTE and the OFFSET",
          "bad.bin" in out and "0xff" in out and "offset 0" in out,
          "a refusal that does not locate the byte is a shrug (doctrine 20)")

    # THE VERB HOLDING TWO FILES, which is why the exception is a class that
    # carries the path rather than one more clause on `__main__`'s handler.
    # The four Reviser verbs did NOT traceback at 6d204a7 -- they refused at
    # 2, and refused in the wrong layer's words: `UnicodeDecodeError` is a
    # `ValueError`, and their `except ValueError` is the BLUEPRINT/DRAFT
    # LENGTH MISMATCH handler, so a decode failure was reported under it as
    # `REFUSED — 'utf-8' codec can't decode byte 0xff in position 0` with no
    # filename anywhere in it. Correct exit code, correct shape, and on a verb
    # holding a BEFORE and an AFTER it named neither of them (doctrine 20 --
    # a refusal that cannot say what it is about is inconclusive dressed as an
    # answer). Asserted in BOTH argument positions so the check cannot pass by
    # naming whichever file happens to be read first.
    for pos, argv in (("second", [good, binary]), ("first", [binary, good])):
        rc, out, _ = run("verify", *argv, "ABAB", expect_rc=2)
        check(f"`verify` names WHICH of its two files failed to decode "
              f"({pos} position)",
              rc == 2 and "bad.bin" in out and "q.txt" not in out,
              out.strip().splitlines()[:1])

    # THE INGESTION-REFUSAL VERB, ASKED ITS OWN QUESTION. Kept separate from
    # the sweep above because the failure was not a traceback -- it was a
    # NUMBER, and the number was 0.00%.
    rc, out, _ = run("readability", binary, expect_rc=2)
    check("`readability` does not report 0.00% REFUSED on a file it could "
          "not decode", rc == 2 and "0.00%" not in out and "read 1" not in out,
          out.strip().splitlines()[:1])

    # ONE HANDLER SERVED BOTH, WHICH IS HOW THE MODULE-IDENTITY BUG SHOWS.
    # `readability` reaches the reader through `quality/readability.py`,
    # which imports `lyric_harness` under its own name -- a SECOND execution
    # of the same file, binding a second, unrelated `UndecodableLyricFile`.
    # While that was true this verb alone kept exiting 1, with a traceback
    # whose last line held the right message about the wrong class. Equal
    # refusal text across the two paths is the evidence they are one class.
    direct = run("chains", binary, expect_rc=2)[1]
    through = run("readability", binary, expect_rc=2)[1]
    check("a verb reaching the reader THROUGH quality/ refuses identically "
          "to one reaching it directly",
          direct.strip() == through.strip(),
          "two module objects would make these two different classes")

    # THE MISTYPED PATH, and BOTH readings of the argument it is ambiguous
    # with, because a guard like this is wrong exactly when it eats a line.
    for verb in ("qafiya", "partition"):
        rc, out, err = run(verb, gone, expect_rc=2)
        check(f"`{verb}` REFUSES a path-shaped token that is not a file",
              rc == 2 and "REFUSED" in out and "Traceback" not in err,
              f"rc {rc}")
        check(f"and `{verb}`'s refusal states BOTH readings",
              "FILE" in out and "LINE" in out,
              "the caller cannot fix it without being told which it picked")
    rc, out, _ = run("qafiya", _line)
    check("a real LINE is still read as a line", rc == 0
          and "REFUSED" not in out, f"rc {rc}")
    rc, out, _ = run("qafiya", _w1)
    check("and so is a bare word — no separator, no extension, no refusal",
          rc == 0 and "REFUSED" not in out, f"rc {rc}")
    rc, out, _ = run("partition", _w1, _w2)
    check("two LINE arguments are untouched", rc == 0
          and "REFUSED" not in out, f"rc {rc}")

    # AND EVERY REAL RUN IS UNTOUCHED. This catches errors, not results.
    #
    # `REFUSED —` AND NOT `REFUSED`, and the difference is not pedantry: this
    # loop covers `readability`, whose ORDINARY report contains the word as a
    # column label — `countable line ends 4   read 4   REFUSED 0   (0.00%)`.
    # Spelled `"REFUSED" not in out` the check fails on a clean run of the one
    # verb in the list most worth covering, which is a test that cannot pass
    # rather than one that cannot fail, and the same mistake in the mirror.
    # `_refuse` prints one shape and it carries the em dash.
    for verb, argv in (("chains", [good]), ("density", [good]),
                       ("readability", [good]), ("qafiya", [good]),
                       ("partition", [good]), ("brief", [good, "ABAB"])):
        rc, out, _ = run(verb, *argv)
        check(f"`{verb}` on a real lyric still runs", rc == 0
              and "REFUSED —" not in out, f"rc {rc}")


def test_the_named_pair_disclosure_survives_the_module_boundary():
    print("\n27. the NAMED PAIR IS NOT THE EVIDENCE banner reaches the verbs "
          "that score through quality/ (FIXED 2026-08-15)")
    # FOUND WHILE MEASURING §26's `sys.modules` alias -- by byte-diffing all
    # 28 verb invocations with and without it, rather than by reasoning about
    # what one line could touch. 27 of 28 came back identical. `song` did not:
    # it GAINED four lines, and they are the loudest lines this report has.
    #
    # `report_pair` exists because "the defect was never that the provenance
    # was unavailable after `best_score` recorded it -- it was that a consumer
    # holding both printed only one". Its gate is
    #
    #     claimed = sp.claims(a, b) if isinstance(sp, Attribution) else True
    #
    # and `sp` arrives from `Reviser.inspect`, built by the copy of this file
    # that `quality/` imported. `isinstance` against `__main__`'s `Attribution`
    # is then FALSE for a real `Attribution`, `claimed` defaults to True, and
    # the entire disclosure block is skipped. So the defect `report_pair` was
    # written to end came back one level up, wearing module identity.
    #
    # AND THE REPORT CONTRADICTED ITSELF IN ADJACENT LINES, which is how it is
    # checkable without trusting either half: `spans_note` is a plain string
    # and never crossed the boundary, so `MOSAIC (both sides): the winning
    # span reaches back past the end word` printed on all four pairs the whole
    # time -- directly beneath the missing banner that says the same fact
    # loudly. One is the invariant on the other.
    # The example song is the drawn one (2026-12-08, the owner's rule "seeds,
    # not typed lines"; ~~fixtures/song.blueprint.json, fixtures/song.txt~~,
    # typed): `EXAMPLE_BP`/`EXAMPLE_TXT`, the same structure, its chorus
    # (L6-L7) returning word for word as L14-L15; ~~counting~~ is now the
    # chorus's own drawn end word.
    _end = EXAMPLE_HOOK.split()[-1]
    # REPOINTED 2026-10-27 (end-of-day plan, #519 6448819660): ~~`--cliques`~~.
    # The disclosure's population is the fixture's identical pair L6~L14
    # (counting/counting), and under a mandate that says nothing about
    # repeats, identical words that satisfy a type (`repetition`) are no
    # longer charged, so `--cliques` left nothing to disclose. The same cover,
    # spelled out, with the song's other verbatim pair declared a return
    # (L7 = L15): a mandate that declares its returns charges an undeclared
    # identical pair (doctrine 3), so L6~L14 is charged again and its mosaic
    # span is disclosed exactly as before. `--cliques` cannot take `--returns=`.
    # REPINNED 2026-11-20 (owner's ruling: a word may rhyme with itself):
    # ~~a mandate that declares its returns charges an undeclared identical
    # pair~~ -- it no longer does, so counting/counting would pass as
    # identical rhyme and leave nothing to disclose. The cover now declares
    # `schema:perfect rhyme`, a named type whose own rule needs different
    # onsets, so an identical pair fails it and L6~L14 is charged again.
    cover = ("--groups=2,4;6,14;7,15;8,9;10,11;3,13;13,16", "--returns=7,15",
             "--relation=schema:perfect rhyme")
    rc, out, _ = run("song", EXAMPLE_BP, EXAMPLE_TXT, *cover, expect_rc=3)
    lines = out.splitlines()
    mosaic = [i for i, ln in enumerate(lines) if "MOSAIC (" in ln]
    check("the fixture still carries a mosaic span to disclose", mosaic,
          "a check with nothing to examine passes for the wrong reason "
          "(doctrine 48) — this one names its own population")
    # THE BANNER MAY SIT ON THE SAME LINE OR THE ONE ABOVE — widened
    # 2026-08-17, when `BACKLOG.md` §1.2's writer-facing half landed. A
    # `Finding.evidence` is ONE string, so `Reviser._attribution` appends the
    # provenance inline and the banner arrives on the mosaic line itself.
    # This check used to read `lines[i - 1]` alone, which encoded a LAYOUT
    # rather than the invariant it is about: no mosaic disclosure appears
    # without the banner accompanying it. Two new disclosures appeared on
    # this fixture the day the rule was widened, both correct.
    def _banner(i):
        return ("NAMED PAIR IS NOT THE EVIDENCE" in lines[i]
                or (i > 0
                    and "NAMED PAIR IS NOT THE EVIDENCE" in lines[i - 1]))
    orphans = [lines[i].strip()[:70] for i in mosaic if not _banner(i)]
    check(f"every one of the {len(mosaic)} mosaic spans carries the banner, "
          f"on its own line or the one above it",
          not orphans, orphans)

    # THE SAME PAIR THROUGH `brief`, which reaches `Reviser` by a different
    # route and was equally blind. Two verbs, one boundary.
    rc, out, _ = run("brief", EXAMPLE_TXT, *cover)
    check("`brief` discloses it too", rc == 0
          and "NAMED PAIR IS NOT THE EVIDENCE" in out, f"rc {rc}")

    # AND THE NUMBER DID NOT MOVE. This is a RENDERING fix (doctrine 91):
    # `report_pair`'s own docstring says it RELABELS rather than suppressing
    # the number, so a verdict that changed here would mean the alias had
    # done something else as well.
    # The label lists EVERY relation the pair stands in (N-relation
    # model), so REPEAT sits among them rather than alone.
    check("the verdict beside it is unchanged — 1.0, REPEAT among the "
          "named pair's relations",
          re.search(rf"\({re.escape(_end)}/{re.escape(_end)}\): 1\.0  \S*\bREPEAT\b",
                    out)
          is not None,
          "the alias fixed a report, and a verdict moving would say otherwise")


def test_every_verb_reads_its_own_arguments():
    print("\n28. a mistyped ARGUMENT refuses in the verb's own words, on "
          "every verb that reads one (FIXED 2026-08-15)")
    # §23 and §26 closed the argument shapes that no single verb owned — a
    # missing positional, a named file that is not there, an undecodable one.
    # This closes the shapes each verb owns ITSELF: a number that is not a
    # number, a separator that is not there, an arity its own library asserts
    # on. Every one was exit 1 with a bare traceback, which a caller reads as
    # "the harness crashed" when the harness was handed 'two' for an integer
    # (doctrine 20), while `_subdivision_or_refuse` sat one screen away doing
    # it correctly for ONE flag.
    #
    # RE-MEASURED BEFORE IT WAS FIXED, and the audit that raised these nine
    # was 3 of 9 out of date at HEAD: `grid`/`fit`/`song` on a MISSING
    # blueprint, `function` on one, and `verify --nope` all already refused,
    # closed by the `except OSError` of 6873e20 and the flag guard of
    # 6d204a7. What was live is what is asserted here.
    d = tempfile.mkdtemp()
    small = os.path.join(d, "small.txt")
    # Drawn by seed (2026-12-08, the owner's rule "seeds, not typed lines"):
    # four sung lines for ~~"the cat sat on the mat / a dog ran through the
    # fog / he wore a battered hat / it vanished in the bog"~~; a non-rhyming
    # and a rhyming word pair for ~~dawn / again~~ and ~~silt / rebuilt~~; a
    # word for the candidates query ~~lines~~; and two words for the meter
    # lines ~~the cat~~, ~~the-cat~~, ~~the-dog~~ (typed).
    from quality import corpus_lines as CL
    with open(small, "w") as fh:
        fh.write("\n".join(CL.lines(4, "test_verbs/§28 a real lyric", where=(
            CL.filter_from(words="4-8", plain=True, is_readable=True)))) + "\n")
    (dawn, again), = CL.draw_word_pairs(1, "test_verbs/§28 no rhyme", "none")
    (silt, rebuilt), = CL.draw_word_pairs(1, "test_verbs/§28 rhyme", "rhyme")
    (query,) = (d_["word"] for d_ in CL.draw_words(1, "test_verbs/§28 query"))
    # Two syllables each, as the typed meter lines had, for the template "./".
    cat, dog = (d_["word"] for d_ in CL.draw_words(
        2, "test_verbs/§28 meter lines", where=lambda w: CL.syllables(w) == 2))
    notjson = os.path.join(d, "notjson.txt")
    with open(notjson, "w") as fh:
        fh.write("not json at all\n")

    # ONE SHAPE, EVERY SITE. A sweep and not a case, because these were fixed
    # one verb at a time before and that is how nine of them accumulated.
    for label, argv in (
            ("candidates N", ["candidates", query, "two"]),
            ("chains THETA", ["chains", small, "x"]),
            ("graph THETA", ["graph", small, "x"]),
            ("prasa K", ["prasa", "x", f"{dawn} {again}", f"{silt} {rebuilt}"]),
            ("cycle N/D", ["cycle", "x"]),
            ("cycle N/D (no slash)", ["cycle", "4"]),
            ("score, no --", ["score", dawn, again]),
            ("types, no --", ["types", dawn, again]),
            ("score, third field", ["score", dawn, "--", again, "--no"]),
            ("scheme arity", ["scheme", "ABAB", dawn, again]),
            ("scheme + stray flag",
             ["scheme", "AABB", "a", "b", "c", "d", "--nope"]),
            ("refrain, unknown FORM", ["refrain", "zzznotaform"]),
            ("meter, no lines", ["meter", "./"]),
            ("meter + stray flag", ["meter", "./", f"{cat} {dog}", "--nope"]),
            ("function, malformed blueprint",
             ["function", notjson, "--function=verse1:verse"]),
    ):
        rc, out, err = run(*argv, expect_rc=2)
        check(f"{label} REFUSES at 2, not 1",
              rc == 2 and "REFUSED" in out and "Traceback" not in err,
              f"rc {rc}")

    # THE TWO SILENT ONES, which are worse than the tracebacks and need their
    # own assertions: both answered at exit 0, one with the WRONG LIST and
    # one with a partition of the typo itself.
    plain = run("candidates", query, "5")[1]
    eq = run("candidates", query, "5", "--modal=yes", expect_rc=2)
    check("`--modal=yes` is no longer BYTE-IDENTICAL to passing no flag",
          eq[0] == 2 and eq[1] != plain,
          "identical output is what handed the RHYME-SCORE list to a caller "
          "who asked for the FREQUENCY one — the substitution §22 exists for")
    rc, out, _ = run("refrain", "zzznotaform", expect_rc=2)
    check("and a mistyped FORM names the declared vocabulary",
          "villanelle" in out and "triolet" in out,
          "`.get(name, name)` printed an 11-line partition of the typo")

    # SIBLING VERBS MUST AGREE ON ONE FILE. `function` read its blueprint
    # with a bare `json.load(open(...))` while `grid` refused the identical
    # bytes through `_blueprint_or_refuse`.
    g = run("grid", notjson, expect_rc=2)
    f = run("function", notjson, "--function=verse1:verse", expect_rc=2)
    check("`function` and `grid` answer the same malformed blueprint the "
          "same way", g[0] == f[0] == 2 and "REFUSED" in f[1],
          f"grid rc {g[0]}, function rc {f[0]}")

    # THE OTHER HALF, and for `refrain` it is the half the new rule could
    # break: the notation test refuses a token whose letters are not the
    # alphabet's first few, and the rondeau's `R` rentrement is exactly such
    # a token. Every shipped form must still resolve, by name.
    from quality import schemes as SC
    for form in sorted(SC.REFRAIN_FORMS):
        rc, out, _ = run("refrain", form)
        check(f"the shipped form {form!r} still resolves", rc == 0
              and "READ AS: named form" in out, f"rc {rc}")
    for label, argv in (
            ("meter", ["meter", "./", cat, dog]),
            ("scheme", ["scheme", "AABB", dawn, again, silt, rebuilt]),
            ("score", ["score", dawn, "--", again]),
            ("types", ["types", dawn, "--", again]),
            ("candidates --modal", ["candidates", query, "5", "--modal"]),
            ("chains theta", ["chains", small, "0.8"]),
            ("cycle", ["cycle", "7/8", "3+2+2"]),
            ("refrain, raw notation", ["refrain", "ABaAabAB"]),
    ):
        rc, out, _ = run(*argv)
        check(f"a real `{label}` run is untouched", rc == 0
              and "REFUSED" not in out, f"rc {rc}")


def test_the_comparator_and_the_meter_flags_reach_the_graders():
    print("\n29. `--profile` reaches the four verbs that grade a draft, and "
          "a coordinate with nothing to bind to REFUSES (FIXED 2026-08-15)")
    # `--profile` REBINDS THE CHANNEL WEIGHTS EVERY SCORE IS READ UNDER, and
    # it was reachable on `scheme` and on nothing else. `Reviser.brief`,
    # `.verify`, `.inspect` and `revise_loop` have ALL taken `profile=` since
    # they were written -- `_matrix` forwards it to `best_score`, the same
    # parameter `scheme --profile` rebinds -- and no CLI spelling reached any
    # of the four verbs that grade a draft. `revise` printed the coordinate
    # anyway: `COMPARATOR: profile=declared default`, a report naming a
    # setting its own caller could not set. Built, tested, unreachable --
    # the shape `--blueprint` had before 2026-08-11.
    d = tempfile.mkdtemp()
    q = os.path.join(d, "q.txt")
    # Drawn by seed (2026-12-08, the owner's rule "seeds, not typed lines";
    # ~~"the cattle waded through the silt / past every fence the county
    # rebuilt / the dawn came up again / and found us where we had been"~~,
    # typed): a rhyming pair spelled two ways, as silt/rebuilt, then a pair
    # that shares its stressed vowel, as again/been. Four lines, so the
    # 16-line blueprint below still mismatches.
    from quality import corpus_lines as CL
    _plain = CL.filter_from(words="4-8", plain=True, is_readable=True)
    (_l1, _l2), = CL.draw_pairs(1, "test_verbs/§29 rhyme", "rhyme",
                                where=_plain, unlike_spelling=True)
    (_l3, _l4), = CL.draw_pairs(1, "test_verbs/§29 assonance", "assonance",
                                where=_plain)
    with open(q, "w") as fh:
        fh.write("\n".join([_l1, _l2, _l3, _l4]) + "\n")
    # ~~fixtures/song.blueprint.json, fixtures/song.txt~~ (typed; 2026-12-08,
    # "seeds, not typed lines"): the drawn example song, with verse2's first
    # two lines swapped for a drawn pair of eight syllables whose one-syllable
    # end words rhyme on one spelled ending and begin differently, as the
    # typed song's stall/hall did. The groups the plain `song --cliques` run
    # derives hold that pair, and the engine bans it (HOMEOTELEUTON), so the
    # run carries the flag `graded_outcome` asks for. PREMISE: the two words
    # begin differently, so they are not one sound twice (which is allowed).
    _b29 = json.loads(json.dumps(_EXAMPLE))
    _v2 = [x for x in _b29["lines"] if x["section"] == "verse2"]
    _v2[0]["text"], _v2[1]["text"] = (" ".join(CL.words_of(x)) for x in next(
        (a, b) for a, b in CL.draw_pairs(
            8, "test_verbs/§29 same-spelled pair", "rhyme",
            where=_DB._where(8), like_spelling=True)
        if CL.initial_onset(CL.words_of(a)[-1])
        != CL.initial_onset(CL.words_of(b)[-1])))
    bp, ly = _DB.write(_b29, d, "song29")
    M = "--groups=1,2;3,4"

    rc_base, base, _ = run("brief", q, M)
    rc_prof, prof, _ = run("brief", q, M, "--profile=assonance")
    # BOTH RUNS MUST SUCCEED, and that clause is the whole assertion. Against
    # the unfixed tree `--profile` REFUSED, so `base != prof` held on a
    # refusal and this check passed for the wrong reason -- measured, then
    # tightened. A comparator that is reachable produces a REPORT that
    # differs, not an error that differs.
    check("`--profile` REACHES `brief` — both runs report, and the report "
          "is not the one produced without it",
          rc_base == 0 and rc_prof == 0 and "REFUSED" not in prof
          and base != prof,
          f"rc {rc_base}/{rc_prof}; byte-identical is what an unreachable "
          f"comparator looks like")
    check("and an unrecognised profile REFUSES by name rather than falling "
          "through to the default weights",
          run("brief", q, M, "--profile=bogus", expect_rc=2)[0] == 2
          and "assonance" in run("brief", q, M, "--profile=bogus",
                                 expect_rc=2)[1],
          "a silent comparator substitution is doctrine 1's own case")
    rc, out, _ = run("revise", q, M, "--profile=assonance")
    _reports = [json.loads(row.split("lyric result: ", 1)[1])
                for row in out.splitlines() if "lyric result: " in row]
    check("`revise` now REPORTS the profile it was handed, not a default it "
          "could not be given",
          "profile='assonance'" in out and _reports
          and _reports[-1].get("status") == "finished"
          and _reports[-1].get("exit") == rc and rc in (0, 2, 3)
          and (rc != 2 or _reports[-1].get("coverage", {}).get("certified") is False),
          [ln for ln in out.splitlines() if "COMPARATOR" in ln][:1])
    for verb, argv in (("verify", ["verify", q, q, M]),
                       ("song", ["song", bp, ly, "--cliques"])):
        rc, out, _ = run(*argv, "--profile=assonance",
                         expect_rc=None)
        check(f"`{verb}` takes it too", "REFUSED" not in out, f"rc {rc}")

    # A COORDINATE WITH NOTHING TO BIND TO. `--subdivision`/`--isochronous`
    # are coordinates OF THE METER LAYER and meter rides `--blueprint`; given
    # without one they were accepted, consumed and dropped -- MEASURED
    # byte-identical, md5 202b23ce64 with each and without.
    for flag in ("--subdivision", "--isochronous"):
        argv = ["brief", q, M, flag] + (["2"] if flag == "--subdivision"
                                        else [])
        rc, out, err = run(*argv, expect_rc=2)
        check(f"`{flag}` with no --blueprint REFUSES instead of being "
              f"dropped", rc == 2 and "REFUSED" in out
              and "Traceback" not in err, f"rc {rc}")
    rc, out, _ = run("brief", q, M, "--subdivision", "2",
                     f"--blueprint={bp}", expect_rc=2)
    # THE OTHER SIDE OF THE SAME RULE: declared WITH a blueprint, the flag is
    # read and the run reaches the grader. It refuses here on the blueprint/
    # draft LENGTH mismatch (16 lines against 4), which is a different layer
    # and the right one -- the assertion is that it is not refused for
    # carrying `--subdivision` at all.
    check("and WITH a blueprint the same flag is read, not refused for "
          "itself",
          rc == 2 and "was declared and no --blueprint was" not in out
          and "REFUSED" in out,
          out.strip().splitlines()[:1])

    # `song`'s BLUEPRINT IS ITS FIRST POSITIONAL, so `--blueprint=` had
    # nothing to bind to: parsed, stripped, never opened. MEASURED with a
    # path that does not exist -- byte-identical to omitting it, exit 3.
    def graded_outcome(row):
        # The repaired coverage gate takes precedence over standing flags.
        # Read the actual machine report; exit2 is legitimate only when the
        # requested obligation inventory names an unjudged check. A bare2,
        # schema refusal or fabricated success cannot pass this wiring test.
        rc, text, _ = row
        reports = [json.loads(line.split("lyric result: ", 1)[1])
                   for line in text.splitlines() if "lyric result: " in line]
        if not reports:
            return False
        result = reports[-1]
        coverage = result.get("coverage", {})
        flags = [f for f in result.get("findings", [])
                 if f.get("severity") == "flag"]
        if result.get("status") != "graded" or result.get("command") != "song" or not flags:
            return False
        if coverage.get("certified") is False:
            return rc == 2 and bool(coverage.get("refused_obligations"))
        return coverage.get("certified") is True and rc == 3

    plain = run("song", bp, ly, "--cliques")
    ghost = run("song", bp, ly, "--cliques",
                "--blueprint=/nonexistent/nope.json", expect_rc=2)
    check("`song --blueprint=` REFUSES rather than being silently ignored",
          ghost[0] == 2 and "FIRST POSITIONAL" in ghost[1],
          f"rc {ghost[0]}")
    check("and it names BOTH spellings, so the caller can see which lost",
          "/nonexistent/nope.json" in ghost[1] and bp in ghost[1],
          "a coordinate declared twice and read once is doctrine 1's case")
    check("the plain positional run reaches a graded report and honors required coverage",
          ghost[1] != plain[1] and graded_outcome(plain), f"rc {plain[0]}")
    check("CONTROL: the same standing flags and coverage cannot be reported as success",
          not graded_outcome((0, plain[1], plain[2])))

    # AND THE GUARD ABOVE MUST NOT FIRE ON THE ONE VERB THAT ALWAYS HAS A
    # BLUEPRINT. `song`'s is `args[1]`, so `bp_path is None` is true on every
    # legitimate `song` run -- asking that question refused
    # `song BP LYRIC --subdivision N`, a command whose blueprint is sitting in
    # the argument list, on all seven of this file's `song --subdivision`
    # invocations. THAT IS WHAT THE FIRST VERSION OF THIS SECTION MISSED: it
    # tested `song --blueprint=` and `brief --subdivision`, the two halves
    # separately, and never the pair -- a check that could not fail on the
    # combination the guard actually broke. The battery caught it; this
    # section did not, and that is the reason these four lines exist.
    sub1 = run("song", bp, ly, "--cliques", "--subdivision", "1")
    sub2 = run("song", bp, ly, "--cliques", "--subdivision", "2")
    iso = run("song", bp, ly, "--cliques", "--isochronous")
    check("`song --subdivision N` is NOT refused for carrying the flag — its "
          "blueprint is the FIRST POSITIONAL and the guard asks about the "
          "meter layer, not about a spelling `song` does not use",
          graded_outcome(sub1) and "REFUSED" not in sub1[1],
          sub1[1].strip().splitlines()[:1])
    check("and `--isochronous` likewise", graded_outcome(iso)
          and "REFUSED" not in iso[1], iso[1].strip().splitlines()[:1])
    check("and all three are READ, not merely tolerated: 1, 2 and isochronous "
          "each produce a report the plain run does not",
          len({plain[1], sub1[1], sub2[1], iso[1]}) == 4,
          "identical output under different declared subdivisions is the "
          "'accepted and dropped' shape this whole section is about")


def test_the_collision_cut_is_one_constant_and_cannot_drift():
    print("\n31. the unintended-rhyme cut is ONE constant, not two spellings "
          "of one number (FIXED 2026-08-16)")
    # `quality/revise.py`'s own `COLLISION_CUT_IS_SCALAR_ONLY` finding says the
    # two halves of this repo report THE SAME SET and that "the two constants
    # must not drift". Until 2026-08-16 nothing stopped them: `revise.py`
    # declared `THETA_COLLISION` and `lyric_harness.check_scheme` spelled a
    # bare `0.9`, so a lot moving either moved exactly one. A promise in a
    # comment is not a mechanism (doctrine 1).
    import importlib
    LH = importlib.import_module("lyric_harness")
    RV = importlib.import_module("quality.revise")
    check("`quality.revise.THETA_COLLISION` IS `lyric_harness`'s — the same "
          "object, not a second literal that happens to be equal",
          RV.THETA_COLLISION is LH.THETA_COLLISION,
          f"revise {RV.THETA_COLLISION!r} / harness {LH.THETA_COLLISION!r}")
    # AND THE SOURCE CARRIES ONE DEFINITION, which is the half an identity
    # check cannot see: two modules could each hold `= 0.9` and `is` would
    # still be True, because CPython caches small float constants per code
    # object only when they are equal by value — the assertion above would
    # pass against exactly the defect this closes if the two literals happened
    # to be folded. Counted in the TEXT instead.
    import re
    root = os.path.join(ROOT)
    decls = []
    for rel in ("lyric_harness.py", os.path.join("quality", "revise.py")):
        src = open(os.path.join(root, rel), encoding="utf-8").read()
        n = len(re.findall(r"^THETA_COLLISION\s*=", src, re.M))
        decls.append((rel, n))
    check("exactly ONE module declares it",
          sum(n for _r, n in decls) == 1, str(decls))
    # THE THIRD `0.9` IN THIS FILE IS A DIFFERENT QUESTION AND MUST STAY ONE.
    # `check_cynghanedd`'s llusg test — does a final penult rhyme an earlier
    # syllable — was given the same number and binding it to this name would
    # make a Welsh-imitation rule move whenever the English collision report
    # was retuned. Asserted so a later lot "tidying the constants" has to read
    # this rather than discover it.
    src = open(os.path.join(root, "lyric_harness.py"), encoding="utf-8").read()
    check("and the llusg threshold is still a SEPARATE literal, deliberately "
          "not bound to it",
          # The llusg rhyme is a RELATION test at this literal cut since
          # 2026-09-22 (a scalar alone admitted assonance as the rhyme).
          len(re.findall(r'admits\(s, 0\.9, relations=RHYME_RELATIONS\)',
                         src)) == 1,
          "one question, one coordinate — the collision cut and a Welsh "
          "imitation's rhyme test are not the same setting")


def test_both_meter_coordinates_are_disclosed_and_collisions_are_typed():
    print("\n32. the report states BOTH meter coordinates, and `collisions` "
          "is not one number for three kinds (FIXED 2026-08-16)")
    # TWO COSMETIC FINDINGS, ONE SHAPE: a report naming some of what it did.
    #
    # (a) `--isochronous` was the only coordinate on these verbs that could be
    #     READ, CHANGE THE ANALYSIS, and leave no trace in the output. It is
    #     read -- `inspect()` drops the `NO_SETTING` refusal when it is given
    #     -- but `verify` prints a SET DIFFERENCE (fixed/broken/untargeted/
    #     modal_taken) and the flag moves BEFORE and AFTER identically, so
    #     every finding it adds or removes cancels. Measured byte-identical on
    #     a real pair where `--subdivision 2` DOES move the verdict body. That
    #     is not "inert" and not "read": it is a coordinate with no reading,
    #     which doctrine 1 does not allow. The banner named `subdivision` in
    #     both states and isochrony in neither.
    import io
    import importlib
    FT = importlib.import_module("quality.fit")
    RV = importlib.import_module("quality.revise")

    # THE UNDERLYING FACT FIRST, at the API, because it is what makes the
    # disclosure load-bearing rather than decorative: if `assume` changed
    # nothing, printing it would be noise.
    # The example song is the drawn one (2026-12-08, the owner's rule "seeds,
    # not typed lines"; ~~fixtures/song.blueprint.json, fixtures/song.txt~~,
    # typed): `EXAMPLE_BP`/`EXAMPLE_TXT`, the same structure.
    lines = [ln for ln in open(EXAMPLE_TXT, encoding="utf-8").read().splitlines()
             if ln.strip() and not ln.startswith("[")]
    bp = EXAMPLE_BP
    sub = FT.Subdivision(2, source="test 32")
    r = RV.Reviser()
    off = r.inspect(lines, "A" * len(lines), blueprint=bp, subdivision=sub)
    on = r.inspect(lines, "A" * len(lines), blueprint=bp, subdivision=sub,
                   assume=FT.Isochrony(source="test 32"))
    off_w = sorted(f.code for f in off["whole"])
    on_w = sorted(f.code for f in on["whole"])
    check("`assume` CHANGES the finding set — the disclosure below is about "
          "something real",
          off_w != on_w, f"without {off_w}\n           with    {on_w}")
    check("...specifically it retires the `NO_SETTING` refusal, which is the "
          "whole point of declaring isochrony",
          "NO_SETTING" in off_w and "NO_SETTING" not in on_w,
          f"without {off_w}\n           with    {on_w}")

    # AND NOW THE DISCLOSURE, END TO END THROUGH THE CLI. A REFUSING
    # invocation is used ON PURPOSE and it is not a shortcut: the banner is
    # printed BEFORE any refusal (doctrine 20 -- the refusal must be first
    # among the FINDINGS, but the coordinates it ran under come first of all),
    # and a non-refusing `verify` on the only blueprint fixture with a
    # matching line count costs ~90s per invocation. What is asserted is that
    # the two runs are DISTINGUISHABLE, which is exactly what was false.
    two = EXAMPLE_TXT
    a = run("verify", two, two, "A" * len(lines), f"--blueprint={bp}",
            "--subdivision", "2")[1]
    b = run("verify", two, two, "A" * len(lines), f"--blueprint={bp}",
            "--subdivision", "2", "--isochronous")[1]
    check("`verify` with and without `--isochronous` is DISTINGUISHABLE on "
          "its printed surface",
          a != b, "byte-identical output for two different analyses")
    check("...and the difference is in the BLUEPRINT banner, not somewhere "
          "incidental",
          a.splitlines()[0] != b.splitlines()[0],
          f"{a.splitlines()[0][:80]!r}\n           {b.splitlines()[0][:80]!r}")
    check("the banner names the assumption when it IS made",
          "ISOCHRONY ASSUMED" in b, b.splitlines()[0][:160])
    check("...and names its ABSENCE when it is not — a coordinate is "
          "declared in both states or it is not declared (doctrine 1)",
          "no isochrony assumed" in a, a.splitlines()[0][:160])

    # (b) `collisions N` sat at the end of the row that keeps mandated/judged/
    #     refused apart for doctrine 79, summing a set this class splits into
    #     three codes on purpose. A writer does something different about an
    #     unasked rhyme, a pair that is not a rhyme at all, and the same word
    #     twice.
    # A drawn rhyming pair, sung twice (2026-12-08, the owner's rule "seeds,
    # not typed lines"; ~~"we walked into the night" / "the lamp was burning
    # light"~~, typed). `draw_pairs` rhymes the end words on different
    # onsets, so each cross pair is a rhyme and each return the same word.
    from quality import corpus_lines as CL
    (_ra, _rb), = CL.draw_pairs(1, "test_verbs/§32 refrain", "rhyme", where=(
        CL.filter_from(words="4-8", plain=True, is_readable=True)))
    refrain = [_ra, _rb, _ra, _rb]
    # `_collisions_line` and NOT `next(... startswith("collisions"))`: against
    # the pre-fix tree the count lived at the END of the `mandated ...` row, so
    # a `next()` over lines STARTING with the word raised `StopIteration` and
    # killed the section after the isochrony checks -- turning a clean
    # two-sided FAIL into a crash that skipped the four checks below it. A
    # regression that ERRORS instead of FAILING on the defect it names cannot
    # be read as a verdict (doctrine 79: a crash is not a failure).
    def _collisions_line(text):
        for ln in text.splitlines():
            if "collisions" in ln:
                return ln
        return ""

    s = io.StringIO()
    r.report(refrain, [[1, 2], [3, 4]], stream=s)
    line = _collisions_line(s.getvalue())
    check("the `collisions` count is on its OWN line, not appended to the "
          "mandated/judged/refused row it shares no denominator with",
          line.strip().startswith("collisions"), line.strip() or "(no line)")
    check("the `collisions` count is BROKEN OUT by kind",
          "—" in line, line.strip() or "(no line)")
    check("...and a REFRAIN's returning lines are typed `same-word`, not "
          "folded in with the rhymes",
          "same-word 2" in line and "unasked-rhyme 2" in line, line.strip())
    # TWO-SIDED: the same report on a draft with no repeated end word must NOT
    # claim a `same-word` collision. A breakdown that always prints every
    # label is the same defect as a single number wearing more words.
    s2 = io.StringIO()
    r.report(refrain, [[1, 3], [2, 4]], stream=s2)
    line2 = _collisions_line(s2.getvalue())
    check("...and the labels are DERIVED, not decoration: the same lines "
          "under a mandate that makes the repeats intra-group report no "
          "`same-word` collision at all",
          "same-word" not in line2, line2.strip())
    # THE KINDS MUST ACCOUNT FOR THE TOTAL. Without this, a code added to
    # `_collision_code` and not to the header's label map would vanish from
    # the breakdown while the total still counted it -- a report whose parts
    # do not sum to its own whole, which is the defect one level in.
    import re as _re
    _m = _re.search(r"collisions (\d+)", line)
    total = int(_m.group(1)) if _m else -1
    parts = (sum(int(x) for x in _re.findall(r"\b(\d+)\b", line.split("—")[1]))
             if "—" in line else -2)
    check("the kinds SUM to the total — no collision falls outside every "
          "label",
          total == parts, f"total {total}, kinds sum {parts}: "
                          f"{line.strip() or '(no line)'}")


def test_every_report_names_the_draft_it_read():
    print("\n33. a report names WHAT it graded — line count and fingerprint, "
          "on every surface a figure gets quoted from (BUILT 2026-08-16)")
    # THE DEFECT THIS PINS WAS COMMITTED, NOT HYPOTHESISED: a 41-line fixture
    # was graded in place of the 41-line song a RESULTS document is about,
    # the 41-character mandate bound cleanly to the wrong draft, and the
    # complete, plausible report that came back was recorded as a drift in a
    # figure that had never moved. A length that matches is not an identity
    # that matches — and `report()` printed nothing else about its input, so
    # nothing on the page could have shown the difference. The fingerprint
    # is that missing coordinate (doctrine 1: an analysis states what it was
    # run under, and the INPUT is the first such coordinate).
    import hashlib
    import importlib
    import io
    RV = importlib.import_module("quality.revise")
    r = RV.Reviser()
    # EVERY LINE IN THIS SECTION IS DRAWN (2026-12-08, the owner's rule
    # "seeds, not typed lines"); each typed original is struck through where
    # its draw stands. ~~A = night/light, sung twice~~: a drawn rhyming pair,
    # sung twice.
    from quality import corpus_lines as CL
    _plain = CL.filter_from(words="4-8", plain=True, is_readable=True)
    (_ra, _rb), = CL.draw_pairs(1, "test_verbs/§33 refrain", "rhyme",
                                where=_plain)
    A = [_ra, _rb, _ra, _rb]
    # SAME LINE COUNT, different words — the exact shape that slipped
    # through: every structural check (mandate arity, line count) is
    # satisfied by both, and only content tells them apart.
    # ~~"a shadow crossed the empty wall" / "and nothing here can hold" /
    # "we sank right through the floor" / "the tide came back again"~~
    B = CL.lines(4, "test_verbs/§33 same length", where=_plain)

    def _draft_line(text):
        for ln in text.splitlines():
            if ln.strip().startswith("draft:"):
                return ln.strip()
        return ""

    def _rep(lines):
        s = io.StringIO()
        r.report(lines, [[1, 3], [2, 4]], stream=s)
        return s.getvalue()

    da, da2, db = _draft_line(_rep(A)), _draft_line(_rep(A)), \
        _draft_line(_rep(B))
    check("`Reviser.report()` prints a `draft:` line carrying the count of "
          "lines it graded",
          da.startswith("draft: 4 line(s)"), da or "(no draft line)")
    # RECOMPUTABLE BY A READER, or it is a decoration: the printed hex must
    # be re-derivable from the draft by the stated rule (md5 over the joined
    # lines, first 12), so a figure pinned in a document can be CHECKED
    # against a candidate text later, which is the entire use.
    want = hashlib.md5("\n".join(A).encode("utf-8")).hexdigest()[:12]
    check("...and the fingerprint is RECOMPUTABLE from the draft by the "
          "stated rule, not an opaque token",
          want in da, f"expected md5 {want} in: {da or '(no draft line)'}")
    check("two SAME-LENGTH drafts get DIFFERENT fingerprints — the 41=41 "
          "case that produced the false collisions-69 repin",
          bool(da) and bool(db) and da != db,
          f"{da or '(none)'}\n           {db or '(none)'}")
    check("...and the fingerprint is DETERMINISTIC: the same draft twice "
          "prints the same non-empty line",
          bool(da) and da == da2, f"{da!r} vs {da2!r}")

    # END TO END THROUGH THE CLI, on both report surfaces. `brief` (which
    # `song` shares) and `verify` — the verb least able to show its inputs,
    # because its whole output is a set difference and everything the wrong
    # draft changes on both sides cancels.
    d = tempfile.mkdtemp()
    fb, fa = os.path.join(d, "b.txt"), os.path.join(d, "a.txt")
    # ~~night/bright~~ before and ~~night/light~~ after: a drawn line and its
    # drawn rhyming partner before; the same first line and another drawn
    # line after.
    (_x, _yb), (_, _ya) = CL.draw_pairs(2, "test_verbs/§33 before and after",
                                        "rhyme", where=_plain)
    if _yb == _ya:
        raise AssertionError(f"PREMISE: the two drafts are the same: {_yb!r}")
    with open(fb, "w") as fh:
        fh.write(f"{_x}\n{_yb}\n")
    with open(fa, "w") as fh:
        fh.write(f"{_x}\n{_ya}\n")
    # GROUND TRUTH FOR THE CLI HALF, not just shape. This test WROTE these
    # files, so it can recompute what every surface must print — and it has
    # to, because without this an implementation that fingerprints the wrong
    # thing consistently (verify's AFTER computed off a different draft; the
    # raw file bytes instead of the graded lines) passes every shape and
    # agreement check below while committing exactly the wrong-identity
    # defect this section exists to close. Found by a hostile mutation
    # during review: `draft_fingerprint(after + ['x'])` at the AFTER print
    # went 13/13 green against the first draft of this section.
    fp_b = hashlib.md5(f"{_x}\n{_yb}".encode("utf-8")).hexdigest()[:12]
    fp_a = hashlib.md5(f"{_x}\n{_ya}".encode("utf-8")).hexdigest()[:12]
    bout = run("brief", fb, "AA")[1]
    check("`brief` prints the draft line — and the md5 is THIS file's, "
          "recomputed by the test that wrote it",
          _draft_line(bout) == f"draft: 2 line(s), md5 {fp_b}",
          f"{_draft_line(bout) or '(no draft line)'} vs expected md5 {fp_b}")
    vout = run("verify", fb, fa, "AA")[1]
    bef = next((ln.strip() for ln in vout.splitlines()
                if ln.strip().startswith("BEFORE:")), "")
    aft = next((ln.strip() for ln in vout.splitlines()
                if ln.strip().startswith("AFTER")), "")
    check("`verify` prints BOTH sides' fingerprints",
          "md5" in bef and "md5" in aft,
          f"{bef or '(no BEFORE)'} / {aft or '(no AFTER)'}")
    check("...BEFORE is the before FILE's fingerprint, recomputed — not any "
          "12 hex chars in the right place",
          bef.endswith(f"md5 {fp_b}"), f"{bef} vs expected md5 {fp_b}")
    check("...and AFTER is the after FILE's — each side hashed from its OWN "
          "draft, which is the half a shape check cannot see",
          aft.endswith(f"md5 {fp_a}"), f"{aft} vs expected md5 {fp_a}")
    check("...and the two sides DIFFER when the drafts differ — a verdict "
          "block that names neither input is the surface the wrong-draft "
          "error lived on",
          "md5" in bef and "md5" in aft
          and bef.split("md5")[-1] != aft.split("md5")[-1],
          f"{bef} / {aft}")
    check("...printed BEFORE the verdict, so a recorded verdict sits under "
          "the inputs it compared",
          "VERDICT" in vout and bool(bef)
          and vout.find("BEFORE:") < vout.find("VERDICT"),
          "the identity of the inputs is a precondition of the verdict, "
          "not a footnote to it")
    # ONE IDENTITY, TWO SURFACES: `verify`'s BEFORE fingerprint and
    # `brief`'s draft fingerprint on the same file must agree — two verbs
    # disagreeing about what one file's content IS would be the fingerprint
    # reproducing the defect it exists to close.
    bmd5 = _draft_line(bout).split("md5")[-1].strip()
    vmd5 = bef.split("md5")[-1].strip()
    check("`brief` and `verify` agree on the same file's fingerprint — one "
          "identity, not one per verb",
          bool(bmd5) and bmd5 == vmd5,
          f"brief {bmd5 or '(none)'} vs verify {vmd5 or '(none)'}")

    # AND THE LOOP — the one caller that CHANGES the draft, so `lines` on
    # its result identifies only what came OUT. Its disclosure must carry
    # BOTH ends or no reader can say what a run was asked to revise. Two
    # runs, one per direction of the (UNCHANGED) marker, because a marker
    # that always prints is a marker (doctrine 48).
    LP = importlib.import_module("quality.loop")
    # `night`/`bright` STOOD HERE UNTIL 2026-08-18 as the untouched draft —
    # then the two-tier ban made 'ight'/'ight' HOMEOTELEUTON, mandatorily
    # pursued, and the loop rightly started revising the very fixture whose
    # job is to NOT change. `bone`/`sown` is measured clean under the full
    # regime: a true rhyme, differently spelled ('one'/'own'), below the
    # frequency tier in both directions, both lines inside the meter bands.
    # ~~"your laugh still shakes me to the bone" / "the fields behind the
    # house are sown"~~: a drawn rhyming pair, spelled two ways as bone/sown.
    same = list(CL.draw_pairs(1, "test_verbs/§33 unchanged", "rhyme",
                              where=_plain, unlike_spelling=True)[0])
    kept = LP.revise_loop(r, same, "AA")
    kd = next((ln for ln in kept.disclosure() if "DRAFT" in ln), "")
    check("`revise_loop`'s result discloses the draft at BOTH ends — handed "
          "in and emitted",
          "handed in 2 line(s)" in kd and "emitted 2 line(s)" in kd,
          kd or "(no DRAFT line)")
    check("...the recorded input fingerprint IS the entry draft's — "
          "recomputable, like every other surface's",
          getattr(kept, "input_fingerprint", "")
          == hashlib.md5("\n".join(same).encode("utf-8")).hexdigest()[:12],
          f"recorded {getattr(kept, 'input_fingerprint', '(no field)')!r}")
    check("...a run that emitted its input verbatim SAYS SO at a glance — "
          "comparing two hex strings by eye is the step that gets skipped",
          "(UNCHANGED)" in kd, kd or "(no DRAFT line)")
    from quality.schemes import mandate
    # ~~"My kettle whistles by the stove" / "Your fingers brush a little
    # leaf"~~ and the answer ~~"Your fingers brush my heavy coat"~~: a drawn
    # assonant pair (line 1 and the answer, as stove/coat) and a drawn line 2.
    (_c1, answer), (_c2, _) = CL.draw_pairs(
        2, "test_verbs/§33 changing", "assonance", where=_plain,
        unlike_spelling=True)
    # Line 2 must not already answer line 1, or the loop has nothing to change.
    if CL.end_key(_c2, "assonance") == CL.end_key(_c1, "assonance"):
        raise AssertionError(f"PREMISE: line 2 already shares line 1's vowels: {_c2!r}")
    changing = [_c1, _c2]
    asked = []
    def propose_change(brief, current, attempt, reasons=None, whole=()):
        asked.append((brief.line_no, attempt))
        return answer if brief.line_no == 2 else None
    moved = LP.revise_loop(r, changing,
                          mandate("AA", n_lines=2, default_relation="class:ASSONANCE"),
                          propose=propose_change)
    check("the changing-identity control actually called and accepted its answer",
          asked and moved.lines == [changing[0], answer])
    md = next((ln for ln in moved.disclosure() if "DRAFT" in ln), "")
    in_fp = getattr(moved, "input_fingerprint", "")
    out_fp = RV.draft_fingerprint(moved.lines)
    check("...and a run that CHANGED the draft shows two different "
          "fingerprints with no (UNCHANGED) claim — the marker is derived, "
          "not decoration",
          bool(in_fp) and bool(out_fp) and in_fp != out_fp
          and "(UNCHANGED)" not in md, md or "(no DRAFT line)")
    # THE ABSENT-INPUT BRANCH, exercised — a hand-built `LoopResult` (the
    # dataclass docstring licenses them; tests build them) recorded no input,
    # and its disclosure must print that absence AS an absence. An absent
    # identity rendered as nothing would read exactly like the pre-fix
    # reports; an absent identity rendered as some default hash would be an
    # INVENTED identity, which is worse. Doctrine 20's shape, one branch in.
    hand = LP.LoopResult("success", same, [], [])
    hd = next((ln for ln in hand.disclosure() if "DRAFT" in ln), "")
    check("a result built WITHOUT an input names that absence — never an "
          "invented identity, never silence",
          "NOT RECORDED" in hd and "emitted 2 line(s)" in hd
          and "handed in" not in hd, hd or "(no DRAFT line)")


def test_the_title_a_lyric_declares_reaches_the_check_or_refuses():
    print("\n30. a `--- TITLE:` line in the LYRIC is not dropped in silence "
          "(FIXED 2026-08-15)")
    # `--- TITLE:` IS THIS REPO'S OWN ITEM CONVENTION: `grid.read_marked_songs`
    # parses it into `MarkedSong.title`, `audit_corpus` counts `--- TITLE:`
    # blocks as the unit every staged file writes, and `verify_entries` reads
    # it as the rule for what a song IS. On `song` it is apparatus, so
    # `load_lyric_lines` drops it — correctly, it is not sung — AND NOTHING
    # ELSE LOOKED AT IT. The title `hook_findings` grades comes from the
    # blueprint's `"title"` key alone, so a writer who named their song the way
    # the corpus does was graded against a title they never gave.
    d = tempfile.mkdtemp()
    # The example song is the drawn one (2026-12-08, the owner's rule "seeds,
    # not typed lines"; ~~fixtures/song.blueprint.json, fixtures/song.txt~~,
    # typed): `EXAMPLE_BP`/`EXAMPLE_TXT`, the same structure.
    bp, ly = EXAMPLE_BP, EXAMPLE_TXT
    titled = os.path.join(d, "titled.txt")
    with open(ly, encoding="utf-8") as fh:
        body = fh.read()
    # The title is four drawn words, capitalised (2026-12-08, the owner's
    # rule "seeds, not typed lines"; ~~The Whole Of My Wattage~~, typed).
    from quality import corpus_lines as CL
    title = " ".join(d_["word"].capitalize() for d_ in CL.draw_words(
        4, "test_verbs/§30 title", where=str.isalpha))
    with open(titled, "w", encoding="utf-8") as fh:
        fh.write(f"--- TITLE: {title}\n" + body)

    # THE CONTROL FIRST, and it is what makes the rest mean anything: with no
    # TITLE line the run is untouched.
    plain = run("song", bp, ly, "--cliques")
    check("a lyric with no `--- TITLE:` line reaches a graded report",
          _graded_song(plain) and "REFUSED" not in plain[1], f"rc {plain[0]}")

    rc, out, err = run("song", bp, titled, "--cliques", expect_rc=2)
    check("a title the lyric declares and the blueprint does not REFUSES "
          "rather than being dropped — MEASURED byte-identical before this "
          "(md5 d3ca7fb536), which is what a silent drop looks like",
          rc == 2 and "REFUSED" in out and "Traceback" not in err
          and not _graded_song((rc, out, err)),
          out.strip().splitlines()[:1])
    check("and it names BOTH spellings, so the caller can see which one the "
          "grader actually reads",
          title in out and "blueprint" in out
          and "(absent)" in out,
          "a coordinate declared twice and read once is doctrine 1's case")

    # THE OTHER SIDE: declared in BOTH and agreeing, the run proceeds. Without
    # this the section would pass against a build that refused every lyric
    # carrying a title, which is a different defect wearing the same rc.
    import json
    with open(bp, encoding="utf-8") as fh:
        obj = json.load(fh)
    obj["title"] = title
    match = os.path.join(d, "match.blueprint.json")
    with open(match, "w", encoding="utf-8") as fh:
        json.dump(obj, fh)
    rc2, out2, _ = run("song", match, titled, "--cliques")
    check("and a lyric title that AGREES with the blueprint's grades normally",
          _graded_song((rc2, out2, "")) and "REFUSED" not in out2, f"rc {rc2}")
    # The comparison is case-insensitive on purpose: a title is a NAME, and
    # the drawn title against its lower case (~~`The Whole Of My Wattage` /
    # `the whole of my wattage`~~, typed) is not two declarations disagreeing.
    if title.lower() == title:
        raise AssertionError(f"PREMISE: the title has no capital to drop: {title!r}")
    with open(titled, "w", encoding="utf-8") as fh:
        fh.write(f"--- TITLE: {title.lower()}\n" + body)
    rc3, out3, _ = run("song", match, titled, "--cliques")
    check("case alone is not a disagreement — a title is a name, not a token",
          _graded_song((rc3, out3, "")) and "REFUSED" not in out3
          and _machine_result(out3).get("final_draft") == _machine_result(out2).get("final_draft"), f"rc {rc3}")




def test_the_structures_spelling_reaches_the_verbs():
    """`--structures=` — SHIPPED BY THE KALEVALA ADOPTION (2026-08-18).

    The structures registration deferred the CLI spelling to the first
    calibration on purpose; that calibration adopted, so the spelling
    ships. The binding assertion is a DIFFERENCE between two runs (the
    §19 lesson: byte-identical output is the only shape that proves a
    silent drop): the same draft under the same groups grades sun/silver
    ~~unjudged~~ VIOLATED (any-reading rule, 2026-10-01) without the
    declaration and satisfied under the declared structure.
    """
    print("\n39. `--structures=` reaches the verbs — the Kalevala "
          "adoption's own spelling")
    import tempfile
    # Drawn by seed (2026-12-08, the owner's rule "seeds, not typed lines";
    # ~~"the night was cold and bright" / "we held each other tight" / "we
    # walked beneath the sun" / "and rivers ran with silver"~~, typed). L1/L2
    # rhyme on one spelled ending, as bright/tight. L3/L4 end on words that
    # alliterate and do nothing else, as sun/silver: one first consonant
    # sound, no shared rhyme, stressed vowel or last consonant sound (what
    # `draw_word_pairs` calls "alliteration"), and no vowel of L1's.
    from quality import corpus_lines as CL
    _plain = CL.filter_from(words="4-8", plain=True, is_readable=True)
    _end = lambda s: CL.words_of(s)[-1]
    (_l1, _l2), = CL.draw_pairs(1, "test_verbs/§39 banned rhyme", "rhyme",
                                where=_plain, like_spelling=True)
    _v1 = CL.end_key(_l1, "assonance")[:1]
    _alliterating = next(((a, b) for a, b in CL.draw_keyed_pairs(
        8, "test_verbs/§39 alliteration",
        lambda s: CL.initial_onset(_end(s)) or None,
        where=lambda s: (_plain(s) and CL.end_key(s, "rhyme") is not None
                         and CL.end_key(s, "assonance")[:1] != _v1))
        if CL.end_key(a, "rhyme") != CL.end_key(b, "rhyme")
        and CL.end_key(a, "assonance")[:1] != CL.end_key(b, "assonance")[:1]
        and CL.final_coda(_end(a)) != CL.final_coda(_end(b))), None)
    if _alliterating is None:
        raise AssertionError("PREMISE: none of 8 drawn pairs alliterates "
                             "and shares nothing else")
    _l3, _l4 = _alliterating
    lines = [_l1, _l2, _l3, _l4]
    with tempfile.NamedTemporaryFile("w", suffix=".txt",
                                     delete=False) as fh:
        fh.write("\n".join(lines) + "\n")
        path = fh.name
    try:
        rc1, out1, _ = run("brief", path, "--groups=1,2;3,4",
                           "--structures=B:kalevala-alliteration")
        rc0, out0, _ = run("brief", path, "--groups=1,2;3,4")
        declared = _machine_result(out1)
        default = _machine_result(out0)
        # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): the
        # broad default now JUDGES sun/silver -- no whole reading holds it,
        # so it is a SCHEME_VIOLATION flag on L3/L4 (certified, 2 of 2
        # judged) -- where the declared structure passes it. The difference
        # between the two runs is still what proves the flag is read, and it
        # is now a verdict difference rather than judged-vs-refused.
        # superseded (check named "...while the broad default stays
        # unjudged"): default uncertified, refused == ["rhyme:3:4:1"].
        check("the declared structure answers sun/silver while the broad default judges it violated",
              rc1 == rc0 == 0 and declared.get("coverage", {}).get("certified") is True
              and declared.get("coverage", {}).get("pairs_judged") == 2
              and default.get("coverage", {}).get("certified") is True
              and default.get("coverage", {}).get("pairs_judged") == 2
              and default.get("coverage", {}).get("refused_obligations") == []
              and any(f.get("code") == "SCHEME_VIOLATION" and f.get("severity") == "flag"
                      and f.get("locations") == [3, 4]
                      for f in default.get("findings", []))
              and not [f for f in declared.get("findings", [])
                       if f.get("code") == "SCHEME_VIOLATION"])
        check("the unchanged bright/tight pair is banned under both structure declarations",
              all([(f["code"], f["locations"]) for f in report.get("findings", [])
                   if f.get("severity") == "flag" and f.get("code") != "SCHEME_VIOLATION"]
                  == [("HOMEOTELEUTON", [1, 2])] for report in (declared, default)))
        check("...and the run that declared it carries the language-aware "
              "disclosure: fin-calibrated, this draft is eng, laziness is "
              "NOT graded",
              "STRUCTURE_UNCALIBRATED" in out1
              and "FOR THIS DRAFT'S LANGUAGE (eng)" in out1)
        rcr, outr, _ = run("brief", path, "--groups=1,2;3,4", "--relation=class:RHYME")
        rhymed = _machine_result(outr)
        check("CONTROL: asking the narrower rhyme question yields a judged sun/silver violation",
              rcr == 0 and rhymed.get("coverage", {}).get("certified") is True
              and [(f["code"], f["locations"]) for f in rhymed.get("findings", [])
                   if f.get("severity") == "flag" and f.get("code") == "SCHEME_VIOLATION"]
              == [("SCHEME_VIOLATION", [3, 4])])
        check("the narrower rhyme control also retains only the bright/tight ban",
              [(f["code"], f["locations"]) for f in rhymed.get("findings", [])
               if f.get("severity") == "flag" and f.get("code") != "SCHEME_VIOLATION"]
              == [("HOMEOTELEUTON", [1, 2])])
        rc2, out2, _ = run("brief", path, "--groups=1,2",
                           "--structures=A:vibes")
        check("an unknown structure name REFUSES through the catalog's "
              "own message, never defaulted",
              rc2 == 2 and "not a declared structure" in out2
              and "58 structures" in out2)
        rc3, out3, _ = run("brief", path, "--structures=A:qafiya")
        check("--structures= with no groups to annotate REFUSES and says "
              "what to declare",
              rc3 == 2 and "no groups to annotate" in out3)
        rc4, out4, _ = run("brief", path, "AABB",
                           "--structures=B:kalevala-alliteration")
        check("a letter scheme WITH --structures= is expressible — the "
              "letter determines the cover, structures annotate it",
              rc4 == 0 and "STRUCTURE_UNCALIBRATED" in out4)
    finally:
        os.unlink(path)




def test_what_the_command_line_prints_is_what_it_means():
    print("\n— an empty sweep window, the NEXT line, the screen's placement, "
          "a pasteable GRADE IT and a dropped mandate (2026-10-24)")
    rc, out, _ = run("plan", "--sweep=5-5")
    check("--sweep=5-5 names no seed and is refused as an argument, not as "
          "'the planner refused every seed'",
          rc != 0 and "names no seed" in out
          and "planner refused every seed" not in out, out[-300:])
    # ~~`--relation=type:assonance` among the declarations~~ (2026-12-07,
    # the owner: "Remove the setting"): a plan takes no whole-song kind.
    # The title is two drawn words of letters, capitalised, so it holds a
    # space and needs quoting (2026-12-08, the owner's rule "seeds, not typed
    # lines"; ~~Two Rivers~~, typed).
    from quality import corpus_lines as CL
    _title = " ".join(d_["word"].capitalize() for d_ in CL.draw_words(
        2, "test_verbs/NEXT line title", where=str.isalpha))
    rc, out, _ = run("plan", "--sweep=0-3",
                     f"--title={_title}", "--narrative=off")
    nxt = next((ln for ln in out.splitlines() if "NEXT:" in ln), "")
    check("the sweep's NEXT line carries every declaration it planned under",
          f"'--title={_title}'" in nxt and "--narrative=off" in nxt
          and "--relation" not in nxt, nxt)
    # THE WANTS RIDE THE NEXT LINE TOO (#671 C1): without them the printed
    # plan is not the request the sweep judged. Planned under them, the
    # accepted seed keeps the shape the sweep judged and the plan records
    # the want it was asked under.
    # ~~`_swept = make_plan(_seed, lines=12)`~~ (2026-11-17, stage 4): a
    # stated count is built into the draw, in the sweep and in the plan
    # alike, so the shape the sweep judged is the seed's plan WITH the
    # count (`plan.sweep` plans each seed under `_recurrence_wants`), not
    # the seed's plan without it. The want-free plan of the accepted seed
    # has other sections now, and comparing against it compared against a
    # plan nobody swept.
    import shlex as _shlex
    from quality import plan as _PLw
    rc, out, _ = run("plan", "--sweep=0-20", "--lines=12", "--want=sections>=3")
    nxt = next((ln for ln in out.splitlines() if "NEXT:" in ln), "")
    _argv = _shlex.split(nxt.split("NEXT: python3 lyric_harness.py ", 1)[-1])
    _seed = int(next(a for a in _argv if a.startswith("--seed="))[7:])
    _want = _PLw.parse_sweep_want("sections>=3")
    _swept = _PLw.make_plan(_seed, lines=12, _recurrence_wants=[_want])
    _next = _PLw.make_plan(_seed, lines=12, wants=["sections>=3"])
    check("the sweep's NEXT line carries its --want, and that plan keeps the "
          "swept seed's shape",
          "'--want=sections>=3'" in nxt
          and _PLw.sweep_holds(_swept, _want)
          and all(_next[k] == _swept[k]
                  for k in ("sections", "line_slots", "total_lines")), nxt)
    check("...and the plan records the want, in request and brief selection",
          _next["request"]["wants"] == ["sections>=3"]
          and _next["choices"]["brief_selection"]["wants"] == ["sections>=3"],
          _next["request"]["wants"])
    # ~~love / dove~~ (typed): a drawn pair rhyming on one spelled ending.
    (_w1, _w2), = CL.draw_word_pairs(1, "test_verbs/screen pair", "rhyme",
                                     like_spelling=True)
    rc, out, _ = run("screen", _w1, _w2, "--relation=schema:internal rhyme")
    # REPOINTED 2026-10-27 (end-of-day plan, #519 6448819660: the screen
    # tests the positions each type uses): ~~REFUSED for a schema two line
    # ends cannot place~~ — it is judged at the positions its placement
    # meets, and the answer NAMES them, so it is never an unqualified
    # line-end SATISFIES.
    check("screen judges a schema two line ends cannot place at the positions "
          "it uses and names them — never an unqualified line-end SATISFIES",
          rc == 0 and "schema:internal rhyme at head/head" in out
          and "SATISFIES schema:internal rhyme |" not in out, out[-300:])
    with tempfile.TemporaryDirectory() as d:
        song = os.path.join(d, "my song.txt")
        # Two drawn rhyming couplets, a blank line between (~~"I walked along
        # the river side / The water cold and running wide // I never thought
        # I would be here / But now the end is drawing near"~~, typed).
        (_a, _b), (_c, _d) = CL.draw_pairs(
            2, "test_verbs/recover couplets", "rhyme",
            where=CL.filter_from(words="4-8", plain=True, is_readable=True))
        with open(song, "w") as fh:
            fh.write(f"{_a}\n{_b}\n\n{_c}\n{_d}\n")
        rc, out, _ = run("recover", song)
        gi = next((ln for ln in out.splitlines() if "GRADE IT:" in ln), "")
        check("recover's GRADE IT quotes a path with a space, so it pastes",
              f"'{song}'" in gi, gi)
        for argv in (("brief", song, "--groups=1,2", "3,4"),
                     ("revise", song, "ABAB", "AABB", "--attempts=1")):
            rc, out, _ = run(*argv)
            check(f"{argv[0]} refuses a second positional mandate rather "
                  f"than grading the first alone",
                  rc != 0 and "unexpected positional" in out, out[-300:])


def test_a_refused_window_says_what_its_reasons_allow():
    print("\n62. A WINDOW THE PLANNER REFUSED SAYS WHAT ITS REASONS ALLOW — "
          "'another seed' only for a seed's own draw, with the bound that "
          "no plan in N seeds leaves (writer plan, stage 2)")
    # EVERY ROW OF THE ROSTER TABLE, ONE FUNCTION AT A TIME: a roster of one
    # function either plans or is refused, and each refused window is held
    # to the same four things. (1) The record carries the 95% bound on the
    # share of seeds that plan when none of N did, 1 - 0.05**(1/N). (2) The
    # last line says "may plan" only where a reason is about a seed's own
    # draw, and then states that bound. (3) A single plan on the window's
    # first seed records the same kind of refusal the sweep printed for it.
    # (4) No row is skipped: each one is counted as planned or refused.
    import quality.plan as _PLN
    _n, _lo = 3, 0
    _bound = round(1.0 - 0.05 ** (1.0 / _n), 4)
    _seen = {"planned": 0, "seed": 0, "request": 0}
    _wrong = []
    for _fn in sorted(_PLN.GENERATOR_ROSTER):
        rc, out, _ = run("plan", f"--sweep={_lo}-{_lo + _n}",
                         f"--functions={_fn}")
        rec = (_machine_result(out) or {}).get("sweep") or {}
        if rec.get("outcome") != "planner refused every seed":
            _seen["planned"] += 1
            if "plan_share_bound" in rec:
                _wrong.append((_fn, "a window that planned carries a bound"))
            continue
        scopes = {g["scope"] for g in rec.get("planner_refusals", [])}
        last = [l for l in out.splitlines() if "every reason" in l
                or "request-scope reason" in l]
        if rec.get("plan_share_bound") != _bound:
            _wrong.append((_fn, "bound", rec.get("plan_share_bound")))
        if scopes == {"request"}:
            _seen["request"] += 1
            if not last or "may plan" in last[0]:
                _wrong.append((_fn, "request window says may plan", last))
        else:
            _seen["seed"] += 1
            if not last or "may plan" not in last[0] or (
                    f"none of the {_n} seed(s) planned, so at most "
                    f"{100.0 * (1.0 - 0.05 ** (1.0 / _n)):.1f}% of seeds plan"
                    not in last[0]):
                _wrong.append((_fn, "seed window omits the bound", last))
        rc1, out1, _ = run("plan", f"--seed={_lo}", f"--functions={_fn}",
                           expect_rc=2)
        one = (_machine_result(out1) or {}).get("plan_refusal") or {}
        first = [g["scope"] for g in rec.get("planner_refusals", [])
                 if _lo in g.get("seeds", [])]
        if one.get("version") != 1 or [one.get("scope")] != first:
            _wrong.append((_fn, "plan record", one, first))
    check("...every one-function roster's window either plans or is refused "
          "with the bound recorded, 'may plan' said only for a seed's own "
          "draw, and a single plan recording the same kind of refusal",
          not _wrong and sum(_seen.values()) == len(_PLN.GENERATOR_ROSTER)
          and _seen["planned"] and (_seen["seed"] or _seen["request"]),
          (_seen, _wrong[:4]))


def test_the_seed_sweep_is_reachable_from_the_command_line():
    print("\n40. THE SEED SWEEP is a VERB, not a scratch script "
          "(`MISSING.md` M-82)")
    # THE POINT OF THIS SECTION IS REACHABILITY. `quality/test_plan.py` §10
    # exercises `sweep()` at the API; what CLAUDE.md's standing rule 3 is
    # about is whether a person can RUN it — "any measurement or step used in
    # producing a delivered song goes through a verb, and an improvised
    # script used twice is a defect report, not a convenience."
    # REPINNED 2026-09-04 (`MISSING.md` M-239/M-241): the envelope is
    # 12..447 lines now and a sweep for a song-shaped short song is RARE —
    # measured, 300 seeds each: `lines<=60` alone accepts 17.3%, adding
    # `sections<=6` 1.3%, adding `lines_per_section>=2` 0.3%, and the old
    # six-predicate WANT 0 of 1,600. The section-count draw favours many
    # thin sections at every length (M-241 names the site); this section's
    # claim is that the sweep RUNS and comes back with seeds, so the WANT
    # is the measured 1.3% one — ~21 hits expected in 1,600 — and the
    # length is DECLARED, which is the owner's ruling on how a song gets a
    # length at all. ~~sections<=6;lines_per_section>=2;group<=4;
    # uses=verse,chorus;before=verse,chorus;pins_per_line<=5~~
    WANT = "--want=lines<=60;sections<=6;uses=verse,chorus"
    # ~~`--sweep=0-120` and `" 108" in out`.~~ **REPINNED 2026-08-24
    # (`MISSING.md` M-106), the CLI mirror of `test_plan.py` §10's repin and
    # for the same reason.** The seed that satisfies a six-way conjunction is
    # a property of the PLANS, and the plans were re-derived when the length
    # envelope stopped being the union of three kinds of text; the VERB is
    # untouched and every predicate is still individually satisfiable. The
    # range is widened rather than the predicates loosened — loosening them
    # to keep a number would be tuning the question to preserve the answer.
    # ~~`--sweep=0-400`~~ **WIDENED AGAIN 2026-08-28, same rule, third rung
    # of the same ladder: M-52's patter row remapped all 60 measured seed
    # patterns, and 0..400 now holds NO seed satisfying the conjunction —
    # the sweep's own empty-set refusal (exit 2 with the rate) fired,
    # which is the verb working. Measured: 0..1600 accepts 2 (1105, 1540,
    # 0.1% of the planned), so the range is 0-1600 and the acceptance
    # stays read off the run, never remembered.**
    # WHAT THIS SECTION IS ABOUT IS REACHABILITY, so what it asserts is that
    # a person running the command GETS AN ANSWER: a non-empty accepted list
    # that agrees with the header's own count, which is a stronger property
    # than one remembered integer and cannot go stale when the planner moves.
    rc, out, _ = run("plan", "--sweep=0-1600", WANT, expect_rc=0)
    _acc = [l for l in out.splitlines() if "accepted" in l and "swept" in l]
    _n = int(re.search(r"accepted (\d+)", _acc[0]).group(1)) if _acc else 0
    # REPINNED 2026-09-08: bounded executable plans produce hundreds of
    # accepted seeds here. The verb prints its first40 and an explicit remaining
    # count; the old fixture mistook that honest summary for a complete list.
    _shown = (out.split("ACCEPTED (in seed order", 1)[1].splitlines()[1].strip()
              if "ACCEPTED (in seed order" in out else "")
    _listed = re.fullmatch(r"(\d+(?:,\s*\d+)*)(?: \.\.\. and (\d+) more)?", _shown)
    _seeds = [int(x) for x in _listed.group(1).split(",")] if _listed else []
    _remaining = int(_listed.group(2) or 0) if _listed else 0
    check("the sweep RUNS from the command line and comes back with seeds — "
          "and visible seeds plus the explicitly stated remainder match its accepted count",
          rc == 0 and _n > 0 and "ACCEPTED (in seed order" in out
          and _seeds and _seeds == sorted(set(_seeds))
          and len(_seeds) + _remaining == _n,
          f"{_n} accepted :: {_acc[:1]}")
    # REPINNED 2026-09-05 (`MISSING.md` M-239/M-241). ~~out.count("WANT ")
    # == 6 and "the SMALLEST sung section" in out~~ — the 6 was the old
    # six-predicate WANT's length and the gloss belonged to
    # `lines_per_section>=2`, which the repin above dropped because the
    # conjunction accepted 0 of 1,600 seeds under the derived envelope. A
    # literal count ties this check to HOW MANY predicates the declaration
    # happens to carry, when the claim is a CORRESPONDENCE: one echoed line
    # per declared predicate, each carrying its coordinate's gloss. Derived
    # from WANT itself now, so changing the declaration cannot make it stale
    # or vacuous — and the gloss half is asserted per line rather than by
    # one remembered phrase.
    _preds = WANT.split("=", 1)[1].split(";")
    _echoed = [l.strip() for l in out.splitlines() if l.strip().startswith("WANT ")]
    check("...and it ECHOES every predicate with the coordinate's own gloss, "
          "so a caller can see which declaration was applied rather than "
          "inferring it from the answer — one echoed line per DECLARED "
          "predicate, counted off the declaration and not off a remembered "
          "integer",
          len(_echoed) == len(_preds) == 3
          and all(any(e.startswith("WANT " + pr) for e in _echoed)
                  for pr in _preds)
          and all(" — " in e and len(e.split(" — ", 1)[1].strip()) > 20
                  for e in _echoed)
          and "the song's total line count" in out,
          f"{len(_echoed)} echoed for {len(_preds)} declared :: "
          f"{[e[:46] for e in _echoed]}")
    check("...and prints THREE COUNTS, never summed (doctrine 79)",
          "swept 1600" in out and "planned" in out
          and "REFUSED by the planner" in out and "accepted" in out,
          [l for l in out.splitlines() if "swept" in l][:1])
    check("...and says OUT LOUD that it does not rank, which is the whole "
          "refusal: doctrine 7 enforces a floor and does not order the "
          "permitted region",
          "does NOT rank" in out and "doctrine 19" in out)
    # THE FIRST ACCEPTED SEED, READ OFF THE OUTPUT — not the remembered 108
    # (M-106). What is under test is that the handover names a seed the sweep
    # ACTUALLY accepted, which is checkable against the list the same run
    # printed and is what a literal could never assert.
    _first = str(_seeds[0]) if _seeds else ""
    check("...and hands over the NEXT command rather than a plan, naming the "
          "FIRST accepted seed, because a plan is a pure function of its seed "
          "and nothing should carry over from the search",
          f"NEXT: python3 lyric_harness.py plan --seed={_first}" in out,
          f"first accepted {_first!r} :: "
          f"{[l for l in out.splitlines() if 'NEXT:' in l][:1]}")
    # NO DEFAULT PREDICATE — and the verb says so instead of quietly
    # accepting everything as though that had been asked for.
    rc, out, _ = run("plan", "--sweep=0-8", expect_rc=0)
    check("a sweep with NO predicate accepts everything and SAYS it is "
          "deciding nothing — a default here would be the instrument "
          "choosing what the caller wants",
          rc == 0 and "no predicate declared" in out
          and "there is no default" in out)
    # THE REFUSALS. Each is a way of putting a declaration wrong, and each
    # must be refused BY NAME rather than read as a filter that matched
    # nothing (doctrine 20).
    # ~~`--want=sections<=1`~~ (2026-11-17, stage 4): a stated count is
    # built into the draw now, so every seed of the window plans a
    # one-section song and that count no longer empties it (20 of 20 held,
    # was 0 of 20). The bound `test_plan.py` stands in with since stage 4,
    # one no plan's measure can meet, stands in here too.
    for args, needle in (
            (("plan", "--sweep=0-20", "--want=pins_per_line>=999"),
             "no seed in 0..19"),
            (("plan", "--sweep=0-20", "--seed=3"),
             "--seed OR --sweep"),
            (("plan", "--sweep=0-20", "--want=vibes<=3"),
             "not a coordinate"),
            (("plan", "--sweep=0-20", "--want=sections<3"),
             "carries none of"),
            (("plan", "--sweep=0-20", "--fill=x.txt"),
             "does not take --fill"),
            (("plan", "--sweep=nope"),
             "is not a range")):
        rc, out, err = run(*args, expect_rc=2)
        check(f"`{' '.join(args[1:])}` REFUSES at exit 2, naming the cause",
              rc == 2 and needle in (out + err), needle)
    # AND THE EMPTY WINDOW SAYS WHAT EMPTIED IT (P3 F1/F3, #519 6349551161):
    # each predicate's count on its own, the sweep's own record with its
    # outcome, and neither of the two overclaims it used to print
    # (~~"unreachable in this range"~~, ~~"the acceptance rate above is the
    # measurement that says which"~~: with nothing accepted the rate is 0).
    rc, out, _ = run("plan", "--sweep=0-20", "--want=pins_per_line>=999",
                     expect_rc=2)
    rec = _machine_result(out) or {}
    check("...and the empty accepted set REFUSES with each predicate's count "
          "on its own and a record naming the outcome, without the "
          "'unreachable' or 'acceptance rate' overclaims",
          "accepted 0" in out and "HELD ALONE" in out
          and "pins_per_line>=999 0" in out
          and "unreachable in this range" not in out
          and "acceptance rate above" not in out
          and (rec.get("sweep") or {}).get("outcome") == "no seed kept",
          [l for l in out.splitlines() if "HELD ALONE" in l][:1])
    # ~~`--functions=verse,prechorus`~~ (2026-12-07): a plan that names no
    # shape plans a catalog shape drawn by its seed, and a verse-only shape
    # meets that roster. No catalog shape is a pre-chorus alone, so every
    # seed is refused for what the request asked.
    rc, out, _ = run("plan", "--sweep=0-3", "--functions=prechorus",
                     expect_rc=2)
    rec = _machine_result(out) or {}
    check("...a window the planner refused whole NAMES the planner, with "
          "its reason marked as about the request",
          "the planner refused every seed" in out
          and "request — seed(s) 0, 1, 2" in out
          and (rec.get("sweep") or {}).get("outcome")
          == "planner refused every seed", (rec.get("sweep") or {}))
    # WHAT THE WINDOW SAYS NEXT FOLLOWS ITS REASONS (writer plan, stage 2).
    # Its last line used to end "or try other seeds" whatever the reasons
    # were, so a window refused for a fault in the request sent its caller
    # to sweep again. The window above was refused for the request.
    check("...a window refused for the request sends nobody to another seed",
          "other seeds are refused the same way" in out
          and "may plan" not in out and "try other seeds" not in out,
          [l for l in out.splitlines() if "every reason" in l][:1])
    rc, out, _ = run("plan", "--sweep=0-4", "--lines=16")
    rec = _machine_result(out) or {}
    check("...and a sweep that keeps seeds writes its own record, status "
          "'swept', outcome 'accepted'",
          rc == 0 and rec.get("status") == "swept"
          and (rec.get("sweep") or {}).get("outcome") == "accepted",
          {k: rec.get(k) for k in ("status", "exit")})


def test_fill_reads_a_draft_the_way_every_other_verb_does():
    print("\n41. `plan --fill` USES THE ONE DEFINITION OF SUNG TEXT — the "
          "SIXTH holdout from it (`MISSING.md` M-83)")
    # FOUND BY WRITING A SONG, not by reading the code. The planner's own
    # `writer_brief` prints a `[INTRO — 3 lines — ...]` header per section and
    # says "Write a song: N lines, M sections". `--fill` then read the draft
    # with a bare `open()` + `if l.strip()`, so those headers counted as
    # LYRIC and the draft was refused BY LINE COUNT — the refusal naming the
    # draft for a miscount the reader made (doctrine 20).
    #
    # WHY THE STANDING GREPS MISS IT. CLAUDE.md ends the apparatus paragraph
    # on `grep -rn 'startswith("--- ")'` and `grep -rn 'startswith("\[")'`.
    # Neither finds this site, because it tests no prefix at all. So the
    # check that the centralization is finished has to be a RUN, not a grep.
    # The declared line count comes from the verb's OWN artifact, never from
    # a literal — seed 108's shape is a property of the planner and a number
    # written here would go stale the next time a space is re-derived, which
    # is the defect `mcp/test.mjs` was repaired for (doctrine 58).
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as ph:
        plan_path = ph.name
    try:
        run("plan", "--seed=108", f"--out={plan_path}", expect_rc=0)
        with open(plan_path, encoding="utf-8") as fh:
            n = json.load(fh)["total_lines"]
    finally:
        os.unlink(plan_path)
    # n drawn sung lines (2026-12-08, the owner's rule "seeds, not typed
    # lines"; ~~f"line {i} holds its place in the count"~~, typed). A plain
    # line opens on a letter, so none reads as apparatus.
    from quality import corpus_lines as CL
    body = CL.lines(n, "test_verbs/§41 fill body",
                    where=CL.filter_from(words="4-12", plain=True))
    # ALL THREE APPARATUS SPELLINGS AT ONCE, which is the population the one
    # definition covers and the inline reader covered none of.
    marked = ["--- TITLE: the sixth holdout", "# a stage direction"]
    for i, text in enumerate(body):
        if i % 4 == 0:
            marked.append(f"[SECTION{i // 4}]")
        marked.append(text)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                     encoding="utf-8") as fh:
        fh.write("\n".join(marked) + "\n")
        path = fh.name
    try:
        rc, out, err = run("plan", "--seed=108", f"--fill={path}",
                           expect_rc=0)
        check("a draft carrying `[SECTION]`, `#` and `--- TITLE:` FILLS — "
              "the apparatus the plan's own brief tells a writer to put "
              "there is not counted as sung text",
              rc == 0 and "REFUSED" not in (out + err),
              [l for l in (out + err).splitlines() if "REFUSED" in l][:1]
              or f"rc={rc}")
        # THE MUTATION IS THE POINT: the pre-fix reader is re-created here and
        # must produce the refusal this section exists to end. Without this
        # the check above passes on any tree that happens to accept the file.
        raw = [l.rstrip("\n") for l in open(path, encoding="utf-8")
               if l.strip()]
        check("...and the pre-fix reader, re-created, MISCOUNTS it — so the "
              "check above is not passing on a draft that had nothing to "
              "drop", len(raw) > n and len(lh.load_lyric_lines(path)) == n,
              f"inline {len(raw)} vs one-definition "
              f"{len(lh.load_lyric_lines(path))}, plan declares {n}")
        # THE CONTROL, and it must hold on BOTH trees: a draft with no
        # apparatus is byte-identical either side of the repair. The fix adds
        # a drop rule; it changes nothing for a file with nothing to drop.
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                         encoding="utf-8") as fh2:
            fh2.write("\n".join(body) + "\n")
            bare = fh2.name
        try:
            rc2, out2, _ = run("plan", "--seed=108", f"--fill={bare}",
                               expect_rc=0)
            check("CONTROL — a headerless draft fills exactly as before, so "
                  "the repair moved only the apparatus case",
                  rc2 == 0 and all(b in out2 for b in body[:3]),
                  f"rc={rc2}")
        finally:
            os.unlink(bare)
    finally:
        os.unlink(path)


_BAN = []


def _ban_lines():
    """-> (first, banned, clean): three drawn lines of eight syllables,
    drawn once a process. `first` and `banned` end on one-syllable rhymes
    spelled alike that begin differently (HOMEOTELEUTON, not RIME_RICHE).
    `clean` is `banned` with its last word replaced by a drawn rhyme of
    `first`'s last word with the same syllable count and one dictionary
    reading, among the 10,000 commonest spoken words (`lex.freq_rank`,
    which keeps out old spellings and surnames), not a lone letter, spelled
    differently, and `_never_paired` with it, so neither ban tier can hold
    the pair."""
    if _BAN:
        return tuple(_BAN)
    rank = lh.Lexicon().freq_rank
    for l1, l2 in CL.draw_pairs(8, "test_verbs/§42 same-spelled pair",
                                "rhyme", where=_DB._where(8),
                                like_spelling=True):
        w1, w2 = CL.words_of(l1), CL.words_of(l2)
        a, b = w1[-1], w2[-1]
        if (CL.initial_onset(a) == CL.initial_onset(b)
                or CL.syllables(a) != 1 or CL.syllables(b) != 1):
            continue
        key = CL.end_key(a, "rhyme")

        def unbanned(w):
            return (len(w) > 1 and rank.get(w, 10_000) < 10_000
                    and _DB.one_reading(w)
                    and CL.syllables(w) == 1
                    and CL.spelled_end(w) != CL.spelled_end(a)
                    and CL.end_key(w, "rhyme") == key
                    and _never_paired(a, w))
        try:
            c = CL.draw_words(1, "test_verbs/§42 unbanned partner",
                              where=unbanned, min_files=1)[0]["word"]
        except CL.PoolTooSmall:
            continue
        _BAN.extend((" ".join(w1), " ".join(w2), " ".join(w2[:-1] + [c])))
        return tuple(_BAN)
    raise AssertionError("§42: no drawn same-spelled pair had an unbanned "
                         "rhyme to stand in for its second word")


def _ban_drafts():
    """-> (banned, clean): two two-line drafts that share line 1 and differ
    in line 2's last word alone (`_ban_lines`)."""
    first, banned, clean = _ban_lines()
    return f"{first}\n{banned}\n", f"{first}\n{clean}\n"


def test_the_ban_is_unskippable_at_the_grading_verb_too():
    print("\n42. Writing bans gate `song` as flags; a clean pair still passes")
    # FOUND BY BEING ASKED WHY A SONG HAD NOT GONE THROUGH `revise`. The
    # honest answer was that the session skipped it — and the sharper one is
    # that NOTHING STOPPED IT. `loop.MANDATORY_PURSUE` holds a line open
    # inside the loop; the grading verb read the same finding as a note and
    # exited 0. CLAUDE.md's own sentence — "the ban is unskippable at any
    # exit code" — was true of the loop and false of the verb.
    #
    # THE TWO DRAFTS DIFFER IN ONE WORD, the last of line 2, so the ban is
    # the only thing between them (`_ban_drafts`). The control must still
    # RHYME: a control that did not would exit 3 on SCHEME_VIOLATION and
    # pass this section for the wrong reason.
    banned, clean = _ban_drafts()
    # NO `function` on the section, and deliberately: declaring one REQUESTS
    # the song-function questions (report Q20), and a hookless verse then
    # leaves HOOK_UNDECLARED unjudged, which exits 2 before any exit-3 gate
    # is reached. This fixture tests the ban gate and nothing else.
    bp = {"sections": [{"name": "V1", "bars": 2,
                        "start_bar": 1,
                        "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
          "lines": [{"text": "x", "bar": 1, "beat": 1.0, "duration": 4.0},
                    {"text": "x", "bar": 2, "beat": 1.0, "duration": 4.0}]}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                     encoding="utf-8") as fh:
        json.dump(bp, fh)
        bpath = fh.name
    paths = [bpath]

    def _draft(text):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                         encoding="utf-8") as f2:
            f2.write(text)
            paths.append(f2.name)
            return f2.name
    try:
        # Writing restores mandatory enforcement without restricting the
        # corpus reader or reintroducing ranked candidate-word menus.
        rc, out, err = run("song", bpath, _draft(banned), "--groups=1,2",
                           expect_rc=3)
        blob = out + err
        check("a prohibited same-spelled rhyme exits 3 from the grading verb "
              "and is named as a writing flag",
              rc == 3 and "HOMEOTELEUTON" in blob
              and "FLAG" in blob, f"rc={rc}")
        # THE CONTROL, and it must pass on BOTH trees: an unbanned pair on the
        # identical fixture still exits 0. Without it this section would pass
        # on a build that refused every draft.
        rc2, _o2, _e2 = run("song", bpath, _draft(clean), "--groups=1,2",
                            expect_rc=0)
        check("CONTROL — the same two lines with an UNBANNED partner exit 0, "
              "so the gate fires on the ban and not on the fixture",
              rc2 == 0, f"rc={rc2}")
    finally:
        for q in paths:
            os.unlink(q)


def test_a_song_wide_relation_may_not_stand_beside_a_structure():
    """44. DECLARED, DISCLOSED, BAN-SKIPPED AND NEVER JUDGED.

    `_normalise_relations` refuses a GROUP that declares both a structure
    and a relation, on the argument that two judges over one set of pairs
    would let `grade()`'s branch order decide the mandate's meaning. That
    check reads the per-group tuple and cannot see `default_relation` —
    the coordinate `--relation=NAME` sets — while `relation_of` falls back
    to it for every group that declares none of its own. So the identical
    collision reappeared one coordinate over and nothing refused it.

    The binding assertion is the MEASUREMENT that named it: the same draft
    under the same groups grades 0 SCHEME_VIOLATION with the structure
    alone and 4 with a song-wide relation beside it — the structure never
    judged — while STRUCTURE_UNCALIBRATED fires in BOTH, so the disclosure
    vouched for a coordinate that graded nothing.
    """
    print("\n44. a song-wide relation beside a declared structure is JUDGED "
          "with it, never dropped")
    import tempfile
    # Drawn by seed as in §39 (2026-12-08; ~~"the night was cold and bright"
    # / "we held each other tight" / "we walked beneath the sun" / "and
    # rivers ran with silver"~~, typed): L1/L2 rhyme on one vowel, so they
    # are no pararhyme; L3/L4 alliterate and share no rhyme, stressed vowel
    # or last consonant sound, so the structure holds them and pararhyme
    # does not.
    from quality import corpus_lines as CL
    _plain = CL.filter_from(words="4-8", plain=True, is_readable=True)
    _end = lambda s: CL.words_of(s)[-1]
    (_l1, _l2), = CL.draw_pairs(1, "test_verbs/§44 rhyme", "rhyme",
                                where=_plain, like_spelling=True)
    _v1 = CL.end_key(_l1, "assonance")[:1]
    _alliterating = next(((a, b) for a, b in CL.draw_keyed_pairs(
        8, "test_verbs/§44 alliteration",
        lambda s: CL.initial_onset(_end(s)) or None,
        where=lambda s: (_plain(s) and CL.end_key(s, "rhyme") is not None
                         and CL.end_key(s, "assonance")[:1] != _v1))
        if CL.end_key(a, "rhyme") != CL.end_key(b, "rhyme")
        and CL.end_key(a, "assonance")[:1] != CL.end_key(b, "assonance")[:1]
        and CL.final_coda(_end(a)) != CL.final_coda(_end(b))), None)
    if _alliterating is None:
        raise AssertionError("PREMISE: none of 8 drawn pairs alliterates "
                             "and shares nothing else")
    _l3, _l4 = _alliterating
    lines = [_l1, _l2, _l3, _l4]
    with tempfile.NamedTemporaryFile("w", suffix=".txt",
                                     delete=False) as fh:
        fh.write("\n".join(lines) + "\n")
        path = fh.name
    try:
        rc_s, out_s, _ = run("brief", path, "--groups=1,2;3,4",
                             "--structures=B:kalevala-alliteration")
        check("the structure ALONE still grades — this section cannot pass "
              "by refusing everything",
              rc_s == 0 and "SCHEME_VIOLATION" not in out_s
              and "STRUCTURE_UNCALIBRATED" in out_s)
        rc, out, _ = run("brief", path, "--groups=1,2;3,4",
                         "--structures=B:kalevala-alliteration",
                         "--relation=type:pararhyme")
        # REPOINTED 2026-09-22 (the N-relation model, `quality/schemes.py`):
        # a song-wide relation beside a declared structure is a CONJUNCTION
        # now, not a refusal — the structured group's pairs must satisfy
        # BOTH, so neither coordinate can win in silence. Asserted by the
        # structured group B being CHARGED under the song-wide relation
        # while its structure is still disclosed.
        #
        # EXIT CODE CORRECTED 2026-09-24: the repoint above asserted `rc == 3`,
        # but `brief` is the advisory verb and exits 0 on a graded draft
        # whatever its flags — only `song`'s gates (and `plan`'s refusals)
        # exit 3; the CONTROL check in `test_the_structures_spelling_reaches_the_verbs`
        # already pins `rcr == 0` beside a SCHEME_VIOLATION flag. The charge
        # is asserted on the MACHINE RESULT instead: certified coverage and a
        # FLAG SCHEME_VIOLATION on exactly [3, 4] — the structured group —
        # so the check still fails if the relation is dropped for group B.
        _res = _machine_result(out)
        _flags = [(f["code"], f["locations"]) for f in _res.get("findings", [])
                  if f.get("severity") == "flag"]
        check("...and declaring a SONG-WIDE relation beside it JUDGES BOTH: "
              "the structured group's pair is charged under the relation "
              "while the structure is still graded and disclosed",
              rc == 0 and _res.get("coverage", {}).get("certified") is True
              and ("SCHEME_VIOLATION", [3, 4]) in _flags
              and "L3 and L4 are both in group B" in out
              and "'type:pararhyme'" in out
              and "STRUCTURE_UNCALIBRATED" in out)
        check("...naming both coordinates, so the caller can see which two "
              "were judged", "'type:pararhyme'" in out
              and "'kalevala-alliteration'" in out)
        check("...and the song-wide relation reaches the UNstructured group "
              "too — a relation beside a structure is never dropped",
              "L1 and L2 are both in group A" in out)
        check("nothing claims the caller declared nothing — they declared "
              "groups, a structure and a relation (doctrine 20)",
              "given nothing to check against" not in out)
        rc_e, out_e, _ = run("brief", path)
        check("...while a genuinely empty mandate DOES still say exactly "
              "that, which is the control that keeps the split honest",
              rc_e == 2
              and "given nothing to check against" in out_e)
        # A PER-GROUP relation beside a structure on ANOTHER group is still
        # reachable.
        rc_p, out_p, _ = run("brief", path, "--groups=1,2;3,4",
                             "--structures=B:kalevala-alliteration",
                             "--relations=A:type:pararhyme")
        check("...and the per-group spelling is ACCEPTED on its own",
              rc_p == 0 and "STRUCTURE_UNCALIBRATED" in out_p)
    finally:
        os.unlink(path)


def test_a_row_name_with_a_comma_is_still_reachable():
    """45. TWO OF 58 ROWS COULD NOT BE SPELLED THROUGH THE ONLY FLAG THAT
    REACHES THEM (`MISSING.md` M-103).

    `--structures=` split on EVERY comma, and two catalog rows carry one
    inside the name. The flag refused them naming the FRAGMENT --
    `--structures entry '-closed-syllable)' has no ':'` -- so the report
    blamed the caller's syntax for a name the catalog itself declares.

    The invariant is asserted over the WHOLE catalog rather than the two
    known rows: a later row whose name happens to contain `,LABEL:` would
    re-open this silently, and a test that names only today's two would
    not see it.
    """
    print("\n45. a catalog row whose name contains a comma is reachable")
    import re as _re
    import tempfile
    from quality import structures as _ST
    rows = sorted(_ST.STRUCTURES)
    check("the catalog is non-empty, so this section cannot pass by "
          "examining nothing", len(rows) > 1, f"{len(rows)} rows")
    commad = [n for n in rows if "," in n]
    check("...and at least one row name DOES contain a comma — the case the "
          "split used to tear in half", bool(commad), f"{commad}")
    # THE SPLIT RULE, ASSERTED OVER THE WHOLE VOCABULARY. A comma that
    # begins an entry is one followed by LABEL: — no row name may contain
    # that pattern, or the rule quietly starts tearing a different name.
    collide = [n for n in rows if _re.search(r",(?=[A-Za-z0-9]{1,3}:)", n)]
    check("...and NO row name contains the pattern the splitter treats as "
          "an entry boundary, so the rule is safe for every row and not "
          "only for today's two", not collide, f"collide: {collide or 'none'}")
    # Four drawn sung lines (2026-12-08, the owner's rule "seeds, not typed
    # lines"; ~~"the night was cold and bright" / "we held each other tight"
    # / "we walked beneath the sun" / "and rivers ran with silver"~~, typed):
    # these checks read the flag's parsing, not the pairs' verdicts.
    from quality import corpus_lines as CL
    lines = CL.lines(4, "test_verbs/§45 a draft", where=CL.filter_from(
        words="4-8", plain=True, is_readable=True, keyed=True))
    with tempfile.NamedTemporaryFile("w", suffix=".txt",
                                     delete=False) as fh:
        fh.write("\n".join(lines) + "\n")
        path = fh.name
    try:
        rc, out, _ = run("brief", path, "--groups=1,2;3,4",
                         f"--structures=A:{commad[0]}")
        check("...and the comma-bearing row is ACCEPTED by the flag rather "
              "than refused as a broken entry",
              rc == 0 and "has no ':'" not in out, f"rc {rc}")
        # THE CONTROL, because a splitter that stopped splitting would
        # also pass the check above.
        rc2, out2, _ = run("brief", path, "--groups=1,2;3,4",
                           "--structures=A:pararhyme,B:kalevala-alliteration")
        check("...while TWO entries still separate, so the fix did not buy "
              "the comma back by refusing to split at all",
              rc2 == 0 and "STRUCTURE_UNCALIBRATED" in out2, f"rc {rc2}")
        rc3, out3, _ = run("brief", path, "--groups=1,2",
                           "--structures=A:vibes")
        check("...and an unknown name still REFUSES through the catalog's "
              "own message", rc3 == 2 and "not a declared structure" in out3)
    finally:
        os.unlink(path)


def test_the_cynghanedd_verb_reaches_caesura_and_marks():
    """M-151 (2026-08-28). `check_cynghanedd` has implemented both caesura
    readings since 2026-08-15 and M-7 made the MARK SET declarable — and
    the verb passed only `language=`, so every CLI run was marked-mode by
    a default the caller could not see, and `positions_tried` (the k
    doctrine 19/56's correction needs) reached the command line through
    nothing. Both entrances now, `--lang`-shaped, with the coordinate and
    its k PRINTED on every cym run.

    The binding assertions are M-7's own measured contrasts driven through
    the verb: the same dash-printed line answers SAIN at k=15 under
    `--caesura=search` and NOTHING at k=1 under the marked default —
    a type that exists only because the boundary was swept — and the
    marked reading with the edition's dash DECLARED (`--marks=--`) reads
    the printed gwant where the default marks cannot.
    """
    print("\n46. the cynghanedd verb reaches --caesura and --marks (M-151)")
    ust = "Ust! y ffrwd,--pa sibrwd sydd?"
    rc_s, out_s, _ = run("cynghanedd", "--caesura=search", ust)
    check("`--caesura=search` is read, PRINTED, and reports its k — the "
          "doctrine 19/56 coordinate reaches the page",
          rc_s == 0 and "caesura: search" in out_s
          and "15 position(s) tried" in out_s and "SAIN" in out_s,
          [l for l in out_s.splitlines() if "caesura" in l][:1])
    rc_m, out_m, _ = run("cynghanedd", ust)
    check("the DEFAULT is marked-mode at k=1 and says so — the same line, "
          "no sain, because the type exists only under the sweep (M-7's "
          "own contrast, at the verb)",
          rc_m == 0 and "caesura: marked" in out_m
          and "1 position(s) tried" in out_m and "SAIN" not in out_m
          and "marks: / |" in out_m,
          [l for l in out_m.splitlines() if "caesura" in l][:1])
    och = "Och o'u swn!--yn gasach sydd;"
    rc_d, out_d, _ = run("cynghanedd", "--marks=--", och)
    check("`--marks=--` declares a dash-printed edition's own convention "
          "and the marked reading answers on the printed gwant",
          rc_d == 0 and "marks: --" in out_d
          and any(k in out_d for k in ("TRAWS", "CROES", "SAIN", "LLUSG")),
          [l for l in out_d.splitlines()][-2:])
    rc_b, out_b, _ = run("cynghanedd", "--caesura=bogus", "x")
    check("an undeclared caesura value REFUSES by vocabulary at exit 2",
          rc_b == 2 and "marked, search" in out_b)
    rc_e, out_e, _ = run("cynghanedd", "--marks=", "x")
    check("an EMPTY mark set REFUSES rather than matching nothing",
          rc_e == 2 and "EMPTY" in out_e)
    rc_c, out_c, _ = run("cynghanedd", "--lang=eng", "--marks=--", "a, b")
    check("`--lang=eng` with `--marks` REFUSES naming the conjunction — "
          "the imitation splits on commas and the coordinate would be "
          "consumed and ignored (doctrine 20)",
          rc_c == 2 and "--lang=eng" in out_c and "cym" in out_c)
    # A drawn English line with one comma inside it, where the imitation
    # splits (2026-12-08, the owner's rule "seeds, not typed lines"; ~~"the
    # cattle waded, the kettle boiled"~~, typed).
    from quality import corpus_lines as CL
    _plain = CL.filter_from(words="4-10", plain=True, is_readable=True)
    (_eng,) = CL.lines(1, "test_verbs/§46 an English line", where=lambda s: (
        _plain(s) and s.count(",") == 1 and s.rstrip(",.;:!?").count(",") == 1))
    rc_ok, out_ok, _ = run("cynghanedd", "--lang=eng", _eng)
    check("...and plain `--lang=eng` still runs — the refusal is the "
          "conjunction, never the language",
          rc_ok == 0 and "IMITATION" in out_ok)
    rc_h, out_h, _ = run("--help")
    check("the usage row names both flags — the three-sets-equal gate's "
          "own subject",
          "--caesura=marked|search" in out_h and "--marks=M,M" in out_h)


def test_every_workflow_file_is_parseable_yaml():
    print("\n43. THE CI WORKFLOW PARSES — checked HERE because a broken one "
          "cannot run the check that catches it (`MISSING.md` M-89)")
    # FOUND BY BEING TOLD TO GET CI GREEN. `.github/workflows/ci.yml` had been
    # INVALID YAML since `18835a4` — a `- name:` whose unquoted value contained
    # `": "`, which YAML reads as a nested mapping. GitHub could not parse the
    # workflow, so every run since started with ZERO JOBS and reported
    # `failure`. The repository had no CI signal at all for that stretch, and
    # the failure looked identical to a real one, so it trained everybody to
    # ignore the light.
    #
    # THE CHECK CANNOT LIVE IN CI, which is the whole point and the reason it
    # is in a local suite. A workflow that does not parse runs nothing —
    # including a step that would have validated it. The only place this can
    # fail usefully is before the push.
    #
    # AND THE FIRST SHIPPING OF THIS CHECK COULD NOT RUN IN CI — a bare
    # `import yaml` at the top of the body, on a runner with no PyYAML. It went
    # green on a developer machine that happened to carry the package, and in
    # CI it raised `ModuleNotFoundError` at MODULE level, so shard 1 died HERE
    # and every section after this one never ran. A check that takes out the
    # rest of the suite when its instrument is missing is worse than the defect
    # it names. The parser is installed by the job now (`verbs`, beside nltk),
    # and its ABSENCE is a FAILING CHECK that names the install rather than a
    # traceback that names a check nobody wrote: CANNOT RUN is never PASS
    # (doctrine 20), and it may not be silent either.
    import glob
    try:
        import yaml                                    # noqa: PLC0415
    except ImportError as exc:                         # noqa: BLE001
        yaml = None
        _why = f"{type(exc).__name__}: {exc}"
    check("the YAML parser this section grades with is REACHABLE — without it "
          "the question is not answered NO, it is NOT ASKED, and this suite "
          "must say so rather than skip (`python3 -m pip install PyYAML`)",
          yaml is not None, "PyYAML present" if yaml else _why)
    if yaml is None:
        return
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    files = sorted(glob.glob(os.path.join(root, "..", ".github", "workflows",
                                          "*.yml"))
                   + glob.glob(os.path.join(root, "..", ".github", "workflows",
                                            "*.yaml")))
    check("there are workflow files to check, so this section cannot pass by "
          "examining nothing", bool(files),
          [os.path.basename(f) for f in files])
    for f in files:
        name = os.path.basename(f)
        try:
            doc = yaml.safe_load(open(f, encoding="utf-8"))
            err = ""
        except Exception as exc:                        # noqa: BLE001
            doc, err = None, f"{type(exc).__name__}: {exc}"
        check(f"`{name}` is parseable YAML — GitHub starts ZERO jobs on one "
              f"that is not, and reports `failure`, which is "
              f"indistinguishable from a real red",
              not err, err or "parses")
        check(f"...and `{name}` declares at least one job, so a file that "
              f"parses to something structurally empty is not read as green",
              isinstance(doc, dict) and bool(doc.get("jobs")),
              f"{len((doc or {}).get('jobs', {}))} job(s)")


def test_finish_is_the_one_door_from_draft_to_rendered_song():
    print("\n44. `finish` — THE SEAM: no rendered song without a stop "
          "condition (`MISSING.md` M-154, owner's directive 2026-08-28)")
    # THE FAILURE THIS VERB CLOSES was never that a layer graded wrong — it
    # is that the revise loop was a step a writer COULD run, and every
    # enforcement downstream of "could" was disclosure. `finish` reads the
    # mandate, blueprint and subdivision off the PLAN the seed names, runs
    # the loop to a STOP CONDITION, and the render call sits AFTER the
    # loop's return — so a suspended run emits the writer's question and no
    # song, structurally. The checks here are the seam's own claims, and
    # the two load-bearing ones are 5 (a suspended run leaks NO render) and
    # 6 (the render exists exactly past a stop condition, stamped with the
    # exit code the process actually returns).
    #
    # COST DISCIPLINE: ~~seed 16 is the smallest shape in 1..80 (23 lines —
    # found by `plan --sweep=1-80 --want=lines<=23`, re-derivable)~~ —
    # REPINNED 2026-09-05 (`MISSING.md` M-239/M-240). The selection RULE is
    # unchanged and is what was re-run: the envelope moved to 12..447, so
    # seed 16 now draws 197 lines, and a 197-line draft is past the schema
    # door's pair guard — `finish` came back REFUSED at exit 2 and the four
    # stamp checks below had no render to read. Re-derived with the
    # fixture's own sweep, `plan --sweep=1-80 --want=lines<=18`: ONE seed
    # accepts, 31, at 18 lines / 7 sections, the smallest shape in 1..80
    # (next is 68 at 30 lines). Smaller than the old fixture and far under
    # the wall, so this section still costs about one grade. The
    # suspension run stops at the loop's FIRST question, and the
    # convergence run declares a zero budget (`--attempts=0 --backtrack=0`)
    # so it reaches NO_PROGRESS at roughly ONE grade's price — an honest
    # stop condition (the round asked nothing and fixed nothing), never a
    # shortcut through the gate.
    d = tempfile.mkdtemp()
    draft = os.path.join(d, "draft.txt")
    state = os.path.join(d, "state.json")

    # The draft is built from the PLAN'S OWN declared line count, never a
    # remembered one — the same rule the connector's two-block check
    # follows, and the reason this section survives a planner re-derivation.
    # A DECLARED LENGTH (2026-12-07). With no shape named, seed 31 draws a
    # catalog shape, and the one it draws plans 150 lines, which no seam
    # check needs and which a deferred run grades for more than the run
    # limit before its first question. Every call below declares the same
    # length, so `finish` re-derives the same plan.
    rc, out, _ = run("plan", "--seed=31", "--lines=12", expect_rc=0)
    m = re.search(r"-> (\d+) line\(s\)", out)
    check("the plan declares its own line count for the fixture to honor",
          rc == 0 and m is not None, f"rc {rc}")
    n = int(m.group(1))
    # DRAWN (2026-12-08, "seeds, not typed lines"): ~~f"we carry the morning
    # to the {bank[i]}"~~ over a typed word bank, now n sung lines whose every
    # word the dictionary reads. They differ, so a copy the plan returns is
    # not verbatim and the loop has a line to ask about.
    from quality import corpus_lines as CL
    _sung = CL.lines(n, "test_verbs/§44 draft", where=CL.filter_from(
        words="4-8", plain=True, is_readable=True, keyed=True))
    assert len(set(_sung)) == n, f"PREMISE: drawn lines repeat: {_sung}"
    with open(draft, "w") as fh:
        fh.write("\n".join(_sung) + "\n")

    # 1-4: THE REFUSALS, each pre-loop and each naming its own cause.
    rc, out, _ = run("finish", draft, expect_rc=2)
    check("no --seed REFUSES naming the flag — the plan is the mandate's "
          "one statement", rc == 2 and "--seed" in out, f"rc {rc}")
    rc, out, _ = run("finish", draft, "--seed=31", "--lines=12", "--blueprint=x.json",
                     expect_rc=2)
    check("--blueprint on finish REFUSES — a second statement of the meter "
          "layer beside the plan's own",
          rc == 2 and "--blueprint" in out, f"rc {rc}")
    rc, out, _ = run("finish", draft, "AABB", "--seed=31", "--lines=12", expect_rc=2)
    check("a positional mandate REFUSES — two statements of one cover",
          rc == 2 and "mandate" in out, f"rc {rc}")
    short = os.path.join(d, "short.txt")
    with open(short, "w") as fh:
        # ~~"one line\ntwo line\n"~~ (typed, 2026-12-08): two drawn lines.
        fh.write("\n".join(CL.lines(2, "test_verbs/§44 short draft",
                                    where=CL.filter_from(plain=True))) + "\n")
    rc, out, _ = run("finish", short, "--seed=31", "--lines=12", expect_rc=2)
    check("a draft of the wrong length REFUSES with the plan's own count",
          rc == 2 and str(n) in out, f"rc {rc}")

    # 5: THE SEAM ITSELF. A deferred run with no answers suspends at the
    # loop's first question, and NO render reaches the output — not the
    # frame, not a header, not the stamp. This is the check that the render
    # call sits after the loop's return rather than beside it.
    rc, out, _ = run("finish", draft, "--seed=31", "--lines=12",
                     f"--propose=defer:{state}", expect_rc=4)
    check("a deferred run with no answers SUSPENDS at exit 4",
          rc == 4 and "SUSPENDED" in out, f"rc {rc}")
    check("...and NO render reaches a suspended run — the seam holds",
          "[FINISHED" not in out and "THE SONG, PERFORMANCE ORDER" not in out,
          "the render exists only past a stop condition")
    check("...and the state file holds the question, so the run is resumable",
          os.path.exists(state)
          and json.load(open(state)).get("pending") is not None, state)
    # `MISSING.md` M-203, 2026-09-03 — FOUND BY READING `finish`'s OWN OUTPUT
    # on the first brief of a from-scratch song. The BLUEPRINT banner read
    # `sub_arg`, the `--subdivision` FLAG, and `finish` DOES NOT TAKE that
    # flag: it builds the coordinate from the plan artifact. So every
    # `finish` run printed "NO SUBDIVISION DECLARED — the slot questions
    # refuse rather than assume one" while the loop graded under the plan's
    # own subdivision and those questions were ANSWERED — the same output
    # carrying both halves of a contradiction one line apart, since the
    # MANDATE line directly above already says the subdivision is the plan's.
    # Two checks, because the defect was BOTH a false sentence and a pair of
    # sentences that disagreed.
    check("the BLUEPRINT banner names the subdivision the run is GRADED "
          "under — the plan's own — not the flag this verb does not take",
          "NO SUBDIVISION DECLARED" not in out
          and re.search(r"subdivision=\d+ \(the plan's own declared "
                        r"subdivision \(seed 31\)", out) is not None,
          next((l for l in out.splitlines() if "BLUEPRINT:" in l), "(none)"))
    check("...and it AGREES with the MANDATE line above it — one fact, one "
          "statement (doctrine 1), where the two used to contradict",
          "the subdivision is the plan's own" in out
          and "NO SUBDIVISION DECLARED" not in out,
          next((l for l in out.splitlines() if "MANDATE: read from" in l),
               "(none)")[:120])

    # 6: PAST A STOP CONDITION THE RENDER EXISTS, stamped with the exit the
    # process actually returns. The zero budget reaches NO_PROGRESS
    # honestly; whatever the stop, the stamp and the process must agree.
    rc, out, _ = run("finish", draft, "--seed=31", "--lines=12", "--attempts=0",
                     "--backtrack=0")
    stamp = re.search(r"\[FINISHED — seed 31 — exit (\d) — (\w+) after "
                      r"(\d+) round\(s\) — ([^\]]+)\]", out)
    check("a stop condition renders the song under its stamp",
          rc in (0, 3) and "THE SONG, PERFORMANCE ORDER" in out
          and stamp is not None, f"rc {rc}")
    check("...the stamp's exit code IS the process's — it cannot say "
          "finished about a run that is not",
          stamp is not None and int(stamp.group(1)) == rc,
          stamp.group(0) if stamp else "(no stamp)")
    # WIDENED 2026-09-01 (`MISSING.md` M-186): a 3 can now also be a
    # WHOLE-DRAFT FLAG with no open line, and the stamp names it as its own
    # clause — so "3 iff UNRESOLVED" became "3 iff UNRESOLVED or a
    # whole-draft flag", two counts never summed (doctrine 79).
    check("...and the stamp names the stop reason and the open lines (or "
          "the whole-draft flag), so a parked song cannot read as a clean "
          "one",
          stamp is not None
          and stamp.group(2) in ("SUCCESS", "NO_PROGRESS", "ROUND_LIMIT")
          and ((("UNRESOLVED" in stamp.group(4))
                or ("WHOLE-DRAFT FLAG" in stamp.group(4))) == (rc == 3)),
          stamp.group(0) if stamp else "(no stamp)")
    check("...and the render carries the plan's own bracket headers",
          re.search(r"\[[A-Z_]+ — \d+ lines? — ", out) is not None,
          "the section header format is the measurement carrier (M-97)")

    # 7: the budget flags are the loop's own and refuse elsewhere.
    rc, out, _ = run("brief", draft, "--groups=1,2", "--max-rounds=2",
                     expect_rc=2)
    check("--max-rounds on `brief` REFUSES — only the loop verbs own a "
          "budget", rc == 2 and "--max-rounds" in out, f"rc {rc}")


def test_a_missing_staged_resource_refuses_instead_of_crashing():
    print("\n47. a missing STAGED RESOURCE refuses at exit 2 on the verbs "
          "that need it, and the rest still answer (M-188)")
    # THE DEFECT, MEASURED 2026-09-01 at 54650e5 (before the fix) with the
    # same three hides used below, on `brief q.txt ABAB`: norms absent --
    # exit 1, zero stdout, one stderr line `run quality/fetch_data.py first`;
    # nltk unimportable -- exit 1, an ImportError traceback out of
    # `features._tagger`; tagger model absent -- exit 1, a LookupError
    # traceback AFTER the report's first line had printed. `score fire --
    # desire` exited 0 in the same tree. Exit 1 is outside the 0/2/3/4
    # contract, and `mcp/lyric_tools.js` reads it as a crashed subprocess
    # (CI run #555, 2026-08-18, is the precedent ci.yml cites).
    #
    # THE HIDES NEVER TOUCH THE SHARED TREE. `data/concreteness.txt` and
    # `data/nltk` are symlinks every worktree on the box reads, so the norms
    # are hidden by `LYRIC_STAGED_DATA` (read in ONE place,
    # `quality/features.py`, and named in the refusal), the model by nltk's
    # own `NLTK_DATA`, and the package by a stub on `PYTHONPATH` whose
    # `__init__` refuses to import -- the same `env=` overlay §17 uses.
    from quality.features import STAGED_RESOURCES, STAGING_COMMANDS
    cases, quat, bp = _every_verb_fixture()
    d = tempfile.mkdtemp()
    empty = os.path.join(d, "empty")
    os.makedirs(empty)
    stub = os.path.join(d, "stub")
    os.makedirs(os.path.join(stub, "nltk"))
    with open(os.path.join(stub, "nltk", "__init__.py"), "w") as fh:
        fh.write('raise ImportError("nltk hidden by test_verbs.py section 47")\n')
    real_nltk = os.path.abspath(os.environ.get("NLTK_DATA", os.path.join(ROOT, "data", "nltk")))
    # Production admission follows the requested features. The floor has no
    # concreteness-dependent metric; research's all-feature extractor still
    # requires the norms. Hiding a mandatory tagger tests floor refusal.
    HEAD = (f"REFUSED — the requested quality features need "
            f"{len(STAGED_RESOURCES) - 1} staged resources")
    norms, package, model = STAGED_RESOURCES

    def refused(rc, out, err):
        # exit 2, the ONE refusal shape, no traceback -- and nothing on
        # stderr at all: the refusal is an ANSWER and goes where answers go.
        return rc == 2 and HEAD in out and "Traceback" not in err

    def first(out):
        return (out.strip().splitlines() or ["(no stdout)"])[0][:110]

    # -- the three faces, one at a time -----------------------------------
    rc_norms, out_norms, err_norms = run("brief", quat, "ABAB",
                       env={"LYRIC_STAGED_DATA": empty, "NLTK_DATA": real_nltk})
    check("norms absent: `brief` still measures its requested floor features",
          rc_norms in (0, 3) and "REFUSED" not in out_norms
          and "Traceback" not in err_norms,
          f"rc {rc_norms}; {first(out_norms)}")
    research = subprocess.run(
        [sys.executable, "-c", "from quality.features import QualityFeatures; QualityFeatures()"],
        cwd=ROOT, capture_output=True, text=True,
        env=dict(os.environ, LYRIC_STAGED_DATA=empty, NLTK_DATA=real_nltk), timeout=60)
    check("CONTROL: all-feature research still REFUSES missing norms before extraction, "
          "names the missing resource and both staging commands",
          research.returncode == 2
          and f"need {len(STAGED_RESOURCES)} staged resources" in research.stdout
          and "1 of them is missing" in research.stdout
          and f"MISSING     {norms}" in research.stdout
          and f"PRESENT     {package}" in research.stdout
          and f"PRESENT     {model}" in research.stdout
          and STAGING_COMMANDS in research.stdout and "pip install nltk" in research.stdout
          and "quality/fetch_data.py" in research.stdout and not research.stderr,
          f"rc {research.returncode}; {first(research.stdout)}")
    rc, out, err = run("brief", quat, "ABAB", env={"PYTHONPATH": stub})
    check("package absent: REFUSES naming `nltk`, and reports the model NOT "
          "PROBED rather than missing — doctrine 28, none is not cannot-tell",
          refused(rc, out, err) and "1 of them is missing" in out
          and f"MISSING     {package}" in out
          and f"NOT PROBED  {model}" in out
          and norms not in out,
          f"rc {rc}; {first(out)}")
    rc, out, err = run("brief", quat, "ABAB", env={"NLTK_DATA": empty})
    check("model absent: REFUSES before a line of the report prints — the "
          "lazy first-tag LookupError no longer arrives mid-report",
          refused(rc, out, err) and "1 of them is missing" in out
          and f"MISSING     {model}" in out
          and out.lstrip().startswith("REFUSED") and "BLUEPRINT:" not in out
          and err == "",
          f"rc {rc}; {first(out)}; stderr {len(err)} byte(s)")
    rc, out, err = run("brief", quat, "ABAB",
                       env={"LYRIC_STAGED_DATA": empty, "PYTHONPATH": stub})
    check("norms and package absent together: floor reports only its mandatory "
          "package MISSING, model NOT PROBED, and no unrequested norm failure",
          refused(rc, out, err) and "1 of them is missing" in out
          and out.count("MISSING     ") == 1
          and out.count("NOT PROBED  ") == 1
          and out.count("PRESENT     ") == 0,
          f"rc {rc}; {first(out)}")
    rc, out, err = run("brief", quat, "ABAB")
    check("CONTROL: the same command with the resources present answers "
          "(rc 0 or 3) and prints no refusal — the hides are what refused",
          rc in (0, 3) and HEAD not in out and "Traceback" not in err,
          f"rc {rc}; {first(out)}")
    check("removing optional norms leaves the entire brief unchanged",
          (rc, out, err) == (rc_norms, out_norms, err_norms))

    # -- the partition, MEASURED: every verb, everything hidden ----------
    # `python3 quality/test_verbs.py` runs this; the roster is §7's own.
    hidden = {"LYRIC_STAGED_DATA": empty, "NLTK_DATA": empty}
    refusing, answering, bad = [], {}, []
    for verb, argv in sorted(cases.items()):
        rc, out, err = run(*argv, env=hidden)
        if "Traceback" in err or rc not in (0, 2, 3):
            bad.append(f"{verb} (rc {rc})")
        if HEAD in out:
            refusing.append(verb)
            if rc != 2 or STAGING_COMMANDS not in out:
                bad.append(f"{verb} refused for resources without exit 2 "
                           f"and the commands (rc {rc})")
        else:
            answering[verb] = rc
    check(f"every one of the {len(cases)} dispatched verbs stays inside the "
          f"0/2/3 contract with all three resources hidden — no exit 1, no "
          f"traceback",
          not bad and len(refusing) + len(answering) == len(cases),
          f"outside the contract: {bad or 'none'}")
    # EMPIRICALLY VERIFIED 2026-09-01 -- this is the partition the run
    # above produced, pinned, and it corrected a guess: `readability` was
    # expected on the grading side and answers at 0 without the floor.
    # `finish` is on the answering side HERE only because §7's row is the
    # no-seed refusal, which comes before the floor; the seeded row below
    # is where it reaches it. Moving a verb across this line is a real
    # change to what a fresh checkout can run, so it should fail here.
    NEED = ["brief", "revise", "screen", "song", "verify"]
    check(f"exactly these {len(NEED)} verbs reach the floor and refuse for "
          f"resources: {' '.join(NEED)}",
          refusing == NEED,
          f"refusing: {refusing}")
    check("the verbs the ruling names -- score, candidates, plan -- and "
          "readability and coordinate comparison answer CLEAN (rc 0) without any of the three",
          all(answering.get(v) == 0
              for v in ("score", "candidates", "plan", "readability", "normalize-numbering")),
          f"answering: {sorted(answering.items())}")
    # `recover` joined §7's roster 2026-09-02 (M-195) and answers WITHOUT
    # the floor at its OWN exit 3: the bare quatrain has no mark and no
    # blank block, so its sectioning is REFUSED — a work order, never a
    # failure, and never a resource refusal. Its 3 is declared here beside
    # `finish`'s 2 (CI's verbs (4) at 551e8e8 caught the omission).
    # `tryline` joined the roster 2026-09-19 (M-302/M-303) and rides
    # `finish`'s block, so on the bare quatrain it gives `finish`'s own
    # --seed refusal, rc 2 -- declared here for the same reason `recover`'s
    # 3 is (CI's verbs (4) at 5790ae49 caught the roster omission; this
    # twin would have caught the exit one run later).
    OWN = {"finish": 2, "recover": 3, "tryline": 2}
    check(f"the other {len(cases) - len(NEED)} answer, and every one but "
          f"`finish` and `tryline` (their own --seed refusal, rc 2) and "
          f"`recover` (its own REFUSED-coordinate work order, rc 3) at rc 0",
          len(answering) == len(cases) - len(NEED)
          and all(answering.get(v) == rc for v, rc in OWN.items())
          and all(rc == 0 for v, rc in answering.items() if v not in OWN),
          f"non-zero: {sorted((v, rc) for v, rc in answering.items() if rc)}")
    rc, out, err = run("plan", "--sweep=1-4", env=hidden)
    check("`plan --sweep=` answers without the floor",
          rc == 0 and HEAD not in out and "Traceback" not in err
          and "SWEEP:" in out, f"rc {rc}; {first(out)}")
    rc, out, err = run("finish", quat, "--seed=31", env=hidden)
    check("`finish --seed=` reaches the floor and REFUSES for resources -- "
          "past its own no-seed refusal, it is the sixth grading verb",
          refused(rc, out, err) and STAGING_COMMANDS in out,
          f"rc {rc}; {first(out)}")
    rc, out, err = run("song", bp, quat, "ABAB", env=hidden)
    check("`song` with a mandate REFUSES for resources too -- the floor is "
          "built before the mandate is read, so the resource refusal is "
          "the first thing a fresh checkout hears from it",
          refused(rc, out, err) and STAGING_COMMANDS in out,
          f"rc {rc}; {first(out)}")


def test_the_loop_verbs_exit_on_what_stands_at_the_stop():
    print("\n48. `revise`/`finish` exit 3 on a WHOLE-DRAFT flag and print the "
          "findings standing at the stop (`MISSING.md` M-186)")
    # THE DEFECT, probed by the 2026-09-01 audit: `song` exits 3 on a
    # whole-draft FLAG (TITLE_NOT_IN_HOOK, STACKED_DRAFT, HOOK_ABSENT name no
    # line), and the shared revise/finish exit block read `result.unresolved`
    # alone — so `revise` on the same draft under the same blueprint returned
    # 0 with the flag disclosed in prose under "NO STOP CONDITION ABOVE CAN
    # SEE", and `finish` stamped `exit 0 — no flag stands`. CLAUDE.md
    # promised the 3 for `song`/`revise` alike. The second half: the loop's
    # own text names the open LINES and the RULE holding each, never the
    # findings, so the connector's `extractBannedPairs` read [] off every
    # `lyric_revise` result and the chat surface could not count the ban on
    # the finishing verb (M-168's drift into night/light/sight/might).
    #
    # THE WHOLE-FLAG HALF, on a banked song's shape: until 2026-10-27 this
    # read the bank's `keep_the_light.txt`, an AI-written song deleted with
    # the bank (owner-approved). It reads its PHONOLOGICAL TWIN now,
    # `fixtures/twin_bank_17.txt` (`fixtures/phonological_twin.py`: every
    # content word a seeded dictionary draw with the same syllables, stress
    # and rime; the same sections, returns and blueprint), under its
    # blueprint retitled to a phrase its hook does not carry. The mandate is
    # the bank README's, unchanged, because the twin keeps every position.
    bp = json.load(open(os.path.join(HERE, "fixtures",
                                     "twin_bank_17.blueprint.json"),
                        encoding="utf-8"))
    bp["title"] = "zebra confetti"
    d = tempfile.mkdtemp()
    bpath = os.path.join(d, "retitled.blueprint.json")
    with open(bpath, "w", encoding="utf-8") as fh:
        json.dump(bp, fh)
    song = os.path.join(HERE, "fixtures", "twin_bank_17.txt")
    mand = ("--groups=1.T3,3.T7,4.T7;2.headrime,3;1.T7,2;11.T5,12.T2;"
            "10.T6,12.endword;16.head,17.T1;15.T7,16,17.T3;"
            "15.headrime,16.T3,17")
    rc, out, _ = run("revise", song, mand, "--returns=6,9;6,14",
                     f"--blueprint={bpath}", "--subdivision", "2",
                     "--max-rounds=1", "--attempts=0", "--backtrack=0")
    check("`revise` exits 3 with the whole-draft flag and mandatory writing bans",
          rc == 3, f"rc {rc}")
    check("...and prints that flag at the stop in the report's own "
          "FINDING spelling, marked as the whole draft's",
          "WHOLE-DRAFT: FINDING [FLAG] TITLE_NOT_IN_HOOK" in out,
          out[out.find("STANDING AT THE STOP"):][:300])
    # THE PRINTED STAMP CLAUSE, END TO END (added 2026-09-02 — the tier-A
    # verification found no pin discriminated it: §44's fixture always has
    # lines open, and this section read the STANDING block, not the stamp).
    # Under `defer:` the same run renders and stamps; the clause must name
    # the flag. M-304 also keeps this historical fixture's text-dependent
    # unknown lines open; clearing the title still cannot certify them.
    # Section 53 separately pins a fully judged whole-flag-only control.
    # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): on the
    # banked song itself nothing is unresolved any more. Group G (15.T7
    # 'plea', L16 'quay', 17.T3 'tree') HOLDS under the K IY1 reading of
    # 'quay', so (15,16) and (16,17) are judged; and L4/L8 were open only on
    # the prominence band, deleted the same day. That run stamps `exit 3 —
    # WHOLE_DRAFT_UNRESOLVED after 0 round(s) — no line flag stands —
    # WHOLE-DRAFT FLAG: TITLE_NOT_IN_HOOK — COVERAGE UNCERTIFIED:
    # meter:COUNT_IS_A_LOWER_BOUND:L4, meter:COUNT_IS_A_LOWER_BOUND:L15,
    # meter:PROMINENCE_UNDECIDED:L8` with `unresolved_lines == []`.
    # superseded: `UNRESOLVED: L4, L8, L15, L16, L17` with rhyme:15:16:6 and
    # rhyme:16:17:6 refused. The subject needs a genuinely unresolved
    # reading target BESIDE the whole-draft flag, so L16's end word is
    # replaced by one no dictionary reads (`qzzxv`) in a copy; both runs
    # below grade that same copy and differ only in the title. (On the twin
    # the words are 'bier', 'prix' and the tree line's twin; L16 ends
    # `down to the prix`.)
    with open(song, encoding="utf-8") as fh:
        _song_text = fh.read()
    _swapped = _song_text.count("down to the prix\n")
    song_q = os.path.join(d, "twin_bank_17.unread.txt")
    with open(song_q, "w", encoding="utf-8") as fh:
        fh.write(_song_text.replace("down to the prix\n",
                                    "down to the qzzxv\n"))
    st = os.path.join(d, "state.json")
    rc3, out3, _ = run("revise", song_q, mand, "--returns=6,9;6,14",
                       f"--blueprint={bpath}", "--subdivision", "2",
                       "--max-rounds=1", "--attempts=0", "--backtrack=0",
                       f"--propose=defer:{st}")
    # ~~UNRESOLVED: L4, L8~~ -> ~~L4, L8, L15, L16, L17 (2026-09-23,
    # N-relation model)~~ -> L16 (2026-10-01, the unread copy above: G's
    # (15,16) and (16,17) are REFUSED because L16 has no reading at all).
    _R3 = _machine_result(out3)
    # Restored writing policy also keeps ~~four/lore and~~ all three
    # brake/snake/shake obligations open, independent of the unknown prix.
    # REPINNED 2026-11-22 (owner's ruling: the common-partner ban takes the
    # top 3 partners, ~~6~~ 3): ~~("MODAL_RHYME", (1, 2))~~ and ~~L2~~ in
    # the unresolved lines. `four` is sixth in `lore`'s partner ranking
    # (yore, door, war, roar, pour, four), so four/lore is no longer banned
    # and line 2 has nothing open.
    expected_bans = {("HOMEOTELEUTON", (15, 16)),
                     ("HOMEOTELEUTON", (15, 17)),
                     ("HOMEOTELEUTON", (16, 17))}

    def standing_bans(result):
        return {(f["code"], tuple(f["locations"]))
                for f in result.get("findings", [])
                if f.get("severity") == "flag"
                and f.get("code") in {"HOMEOTELEUTON", "MODAL_RHYME"}}

    m3 = re.search(r"\[FINISHED — declared mandate — exit (\d) — (\w+) after "
                   r"(\d+) round\(s\) — UNRESOLVED: L16, L17 — "
                   r"WHOLE-DRAFT FLAG: "
                   r"([^\]—]+) — COVERAGE UNCERTIFIED: [^\]]+\]", out3)
    check("under defer: the stamp carries `— WHOLE-DRAFT FLAG: "
          "TITLE_NOT_IN_HOOK` beside the unresolved reading targets and "
          "uncertified coverage, and its exit is the process's 3",
          _swapped == 1
          and rc3 == 3 and m3 is not None and m3.group(1) == "3"
          and m3.group(4).strip() == "TITLE_NOT_IN_HOOK"
          and _R3.get('unresolved_lines') == [16, 17]
          and standing_bans(_R3) == expected_bans
          and _R3.get('coverage', {}).get('certified') is False
          and {"rhyme:15:16:6", "rhyme:16:17:6"}
          <= set(_R3.get('coverage', {}).get('refused_obligations') or ()),
          m3.group(0) if m3 else out3[-300:])
    st0 = os.path.join(d, "state0.json")
    bp0 = os.path.join(HERE, "fixtures", "twin_bank_17.blueprint.json")
    rc4, out4, _ = run("revise", song_q, mand, "--returns=6,9;6,14",
                       f"--blueprint={bp0}", "--subdivision", "2",
                       "--max-rounds=1", "--attempts=0", "--backtrack=0",
                       f"--propose=defer:{st0}")
    m4 = re.search(r"\[FINISHED — declared mandate — exit (\d) — [^\]]*\]",
                   out4)
    _R4 = _machine_result(out4)
    check("CONTROL: the committed title clears only the whole-draft flag, retaining the same bans and unknown coverage",
          rc4 == 3 and m4 is not None and m4.group(1) == "3"
          and "WHOLE-DRAFT FLAG" not in m4.group(0)
          and _R4.get("whole_flags") == []
          and _R4.get("unresolved_lines") == [16, 17]
          and standing_bans(_R4) == expected_bans
          and _R4.get("coverage", {}).get("certified") is False
          and _R4.get("coverage", {}).get("refused_obligations")
          == _R3.get("coverage", {}).get("refused_obligations"),
          m4.group(0) if m4 else out4[-300:])
    # The canonical tier-1 pair remains a mandatory writing flag when no
    # attempts are allowed. Optional pursuit does not change its severity.
    banned = os.path.join(d, "banned.txt")
    # DRAWN (2026-12-08, "seeds, not typed lines"): ~~"I ran my fingers
    # through her hair" / "and set the bottle on the chair"~~ (typed) are now
    # two sung lines whose one-syllable end words rhyme on one spelled ending.
    from quality import corpus_lines as CL
    (_h1, _h2), = CL.draw_pairs(1, "test_verbs/§48 same-spelled pair",
                                "rhyme", where=CL.filter_from(plain=True),
                                like_spelling=True)
    with open(banned, "w", encoding="utf-8") as fh:
        fh.write(f"{_h1}\n{_h2}\n")
    rc2, out2, _ = run("revise", banned, "--groups=1,2", "--attempts=0",
                       "--backtrack=0", "--pursue=HOMEOTELEUTON", expect_rc=3)
    result2 = _machine_result(out2)
    check("the same-spelled rhyme remains a standing flag with no attempts",
          rc2 == 3 and re.search(r"FINDING \[FLAG\] HOMEOTELEUTON", out2)
          and 2 in result2.get("unresolved_lines", [])
          and result2.get("stop") != "success"
          and "STANDING AT THE STOP" in out2,
          f"rc {rc2}; " + out2[out2.find("STANDING"):][:200])

    # THE FLAGGED SUBSET, ON THE REAL HARNESS (Refs #665): a line held open
    # by an unjudged check stands beside a flagged one, and `flagged_lines`
    # names the flagged one alone wherever a record publishes it. Filler
    # tokens drawn by seed; under groups 1,3 and 2,4, L3 ends on a token no
    # dictionary reads (its pair cannot be judged) and L2/L4 end on words
    # that do not rhyme (a judged violation, flagged on L4).
    import random
    rng = random.Random(875)
    # DRAWN (2026-12-08, "seeds, not typed lines"): ~~the filler list "stone
    # river lamp ... of"~~ and ~~the ends "door", "bread", "qzzxv", "lamp"~~
    # (typed) are now drawn words; L3 ends on a drawn non-word, and L2/L4 on
    # a pair sharing no phone, so no rhyme, vowel or consonant relates them.
    _ph = lambda w: {re.sub(r"\d", "", p) for p in CL.cmudict()[w]}  # noqa: E731
    filler = [x["word"] for x in CL.draw_words(14, "test_verbs/§48 filler")]
    _e1 = CL.draw_words(1, "test_verbs/§48 first end",
                        where=lambda w: w not in filler)[0]["word"]
    _e2, _e4 = next(p for p in CL.draw_word_pairs(
        40, "test_verbs/§48 unrelated ends", "none",
        where=lambda w: w not in filler) if not _ph(p[0]) & _ph(p[1]))
    _unread = CL.nonword("test_verbs/§48 unread end")
    mixed_lines = [" ".join(rng.sample(filler, 4) + [end])
                   for end in (_e1, _e2, _unread, _e4)]
    for attempts, want_rc in (("0", 3), ("1", 4)):
        sub = tempfile.mkdtemp(dir=d)
        mixed = os.path.join(sub, "mixed.txt")
        with open(mixed, "w", encoding="utf-8") as fh:
            fh.write("\n".join(mixed_lines) + "\n")
        state = os.path.join(sub, "state.json")
        rc_m, out_m, _ = run("revise", mixed, "--groups=1,3;2,4",
                             f"--attempts={attempts}", "--backtrack=0",
                             f"--propose=defer:{state}", expect_rc=want_rc)
        res_m = _machine_result(out_m)
        with open(state, encoding="utf-8") as fh:
            st_m = json.load(fh)
        if attempts == "0":
            check("a finished run with a flagged line beside an unjudged one "
                  "publishes the flagged line alone as `flagged_lines`, in "
                  "its result and in the state's `complete`",
                  rc_m == 3 and res_m.get("unresolved_lines") == [3, 4]
                  and "L3 (unjudged required check)" in out_m
                  and res_m.get("flagged_lines") == [4]
                  and st_m["complete"]["unresolved"] == [3, 4]
                  and st_m["complete"]["flagged_lines"] == [4]
                  and "pass_flagged_lines" not in st_m,
                  f"rc {rc_m}; {res_m.get('unresolved_lines')} "
                  f"{res_m.get('flagged_lines')}")
        else:
            check("the same draft suspended at exit 4 keeps the flagged line "
                  "alone as `pass_flagged_lines`",
                  rc_m == 4 and st_m.get("pending") is not None
                  and st_m.get("pass_flagged_lines") == [4],
                  f"rc {rc_m}; {st_m.get('pass_flagged_lines')}")


def test_finish_exits_3_on_a_whole_draft_flag_alone():
    """A certified draft with only a whole-song flag exits3; clearing it exits0.

    Re-cut 2026-09-28 for seed 176 at a DECLARED 12 lines: the 31-line cap
    that made 12 its draw is deleted (owner ruling), so the length is stated
    and the lines are rewritten for the plan it now draws (1.T6/2.head/3,
    4.T5/5.T4, 6.T5/7.T4 and the three end pairs, 6->8 and 7->9 returned).
    REPINNED 2026-10-04: the plan now ties rhymes only at line ends
    (1,2,3;4,5;6,7), so L3's ~~'cheap cologne'~~ (bound to L1's T6 and L2's
    head before) ends on 'afternoon' to stand with 'balloon'/'June'.
    REPINNED 2026-11-08: balloon/afternoon shares the banned -oon ending.
    L3 now ends on 'strewn': balloon/June/strewn rhyme with distinct spelled
    endings and no modal ban, keeping the whole-draft-only control clean.
    Lines using 'into' and 'towels' have disputed pronunciation; the explicit
    negative below ensures those cannot acquire the certified control's
    success by sharing its flags.
    """
    print("\n53. finish distinguishes certified whole flags, clean success, and uncertainty")
    d = tempfile.mkdtemp()
    draft = os.path.join(d, "whole176.txt")
    lines = ['Buttons gleam where wheat was sown by a balloon',
             "Bone cold, my mother's herbs came up in June",
             'The kettle smells of smoke where leaves lie strewn',
             'Blue shadows drag the doubt across the floor',
             'Before the long drought we kept salt in the drawer',
             'Each night the slow crawl wakes the rain',
             'Those rough hands haul nets and mend the vein',
             'Each night the slow crawl wakes the rain',
             'Those rough hands haul nets and mend the vein',
             'Bright napkins fold around a chipped blue plate',
             'She swept the porch while winter filled the lane',
             'A quiet lamp still burns beside the gate']
    with open(draft, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    # Written for seed 176's verse-chorus plan; declared since #671 took
    # away the CLI's own default form.
    # ~~--seed=176~~ -> 10067 (2026-11-13, measured): the planner draws from
    # all 22 section functions, so seed 176 re-deals; 10067 is the first
    # verse-chorus seed at 12 lines these unchanged lines grade clean on
    # (ends tied 1,2,3;6,7, with 6->8 and 7->9 returned).
    # REPINNED 2026-12-07 (owner's ruling, "Remove the setting"): a plan
    # takes no rhyme kind for the whole song, so ~~`--relation=RHYME`~~ is
    # gone and each of the plan's groups is set to perfect rhyme through the
    # per-group choice the website offers (`--group-types`), as section 60
    # does. Under it the planner lays the groups out afresh, and these
    # unchanged lines fit seed 10067's plan no longer (it returns line 1 as
    # 8): ~~10067~~ -> SEED53. Walked from seed 1 under the same declaration
    # (verse-chorus, 12 lines, every group perfect rhyme), SEED53 is the
    # first plan that, like 10067's, returns 6 as 8 and 7 as 9 and makes
    # line 6 (where "wakes the rain" stands) the hook, and it grades these
    # lines with no flag and no refused pair: it ties only 6,7 (rain/vein).
    # Of the 53 seeds to 21000 that grade them clean, the three before it
    # (189, 871, 1690) have their hook on line 7 or return only line 6
    # (measured 2026-12-08).
    SEED53 = 3836
    from quality import plan as _P53
    from quality import relations as _RL53
    _perfect53 = list(_RL53.REGISTRY).index("perfect rhyme")
    _p53 = _P53.make_plan(SEED53, form="verse-chorus", lines=12)
    REL53 = "--group-types=" + json.dumps(
        [{"group": g + 1, "type": _perfect53}
         for g in range(len(_p53.get("relations") or {}))])
    common = [f"--seed={SEED53}", "--form=verse-chorus", "--lines=12", REL53,
              "--attempts=0", "--backtrack=0", "--max-rounds=1"]
    rc, out, _ = run("finish", draft, "--title=zebra confetti", *common)
    result = _machine_result(out)
    st = re.search(r"\[FINISHED — seed " + str(SEED53) + r" — exit (\d) — "
                   r"(\w+) after (\d+) round\(s\) — ([^\]]+)\]", out)
    check("the current seed plan is filled and every requested obligation is judged",
          result.get("status") == "finished" and result.get("final_draft") == lines
          and result.get("coverage", {}).get("certified") is True)
    check("the whole-draft flag alone drives exit3, with no unresolved line",
          rc == 3 and result.get("stop_reason") == "WHOLE_DRAFT_UNRESOLVED"
          and result.get("whole_flags") == ["TITLE_NOT_IN_HOOK"]
          and result.get("unresolved_lines") == []
          and not [f for f in result.get("findings", [])
                   if f.get("severity") == "flag" and f.get("locations")]
          and st is not None and st.group(1) == "3"
          and st.group(2) == "WHOLE_DRAFT_UNRESOLVED",
          st.group(0) if st else out[-300:])
    check("the stamp distinguishes line flags from the standing whole-draft flag",
          st is not None and st.group(4) ==
          "no line flag stands — WHOLE-DRAFT FLAG: TITLE_NOT_IN_HOOK")
    check("the standing report prints the actual whole-draft flag",
          "WHOLE-DRAFT: FINDING [FLAG] TITLE_NOT_IN_HOOK" in out)
    rc0, out0, _ = run("finish", draft, "--title=wakes the rain", *common)
    clean = _machine_result(out0)
    check("CONTROL: matching the actual hook clears the sole flag and certifies exit0",
          rc0 == 0 and clean.get("stop_reason") == "SUCCESS"
          and clean.get("coverage", {}).get("certified") is True
          and clean.get("whole_flags") == [] and clean.get("unresolved_lines") == []
          and clean.get("final_draft") == lines
          and not [f for f in clean.get("findings", []) if f.get("severity") == "flag"],
          str((rc0, clean.get("stop_reason"), clean.get("whole_flags"))))
    uncertain = list(lines)
    uncertain[3] = uncertain[3].replace("across the floor", "into the floor")
    uncertain[9] = uncertain[9].replace("napkins", "towels")
    with open(draft, "w", encoding="utf-8") as fh:
        fh.write("\n".join(uncertain) + "\n")
    rcu, outu, _ = run("finish", draft, "--title=wakes the rain", *common)
    refused = _machine_result(outu)
    check("overwriting the completed workflow's file without a brief refuses the unbriefed edit",
          rcu == 2 and refused.get("status") == "refused"
          and "unbriefed revision" in refused.get("refusal", "")
          and "[4, 10]" in refused.get("refusal", ""))
    # A separate path declares the independent negative fixture. Reusing the
    # completed song's path is a continuation and correctly invokes its guard.
    fresh = os.path.join(d, "ambiguous-fresh.txt")
    with open(fresh, "w", encoding="utf-8") as fh:
        fh.write("\n".join(uncertain) + "\n")
    rca, outa, _ = run("finish", fresh, "--title=wakes the rain", *common)
    judged = _machine_result(outa)
    # REPINNED 2026-10-04, THE ANY-READING RULE reaches the meter (HANDBOOK.md
    # standing rule 5): 'into' (L4) and 'towels' (L10) are judged on one whole
    # reading, so the draft with them certifies (SUCCESS, exit 0) -- the
    # refusals the paragraph below describes are gone. The uncertified
    # control keeps a GENUINE unknown: L10's 'towels' becomes a word no
    # dictionary reads, which still refuses. ~~the 'into'/'towels' draft
    # stays uncertified, exit 2~~
    check("ANY READING: the formerly disputed readings are judged and the "
          "draft certifies exit0",
          rca == 0 and judged.get("stop_reason") == "SUCCESS"
          and judged.get("coverage", {}).get("certified") is True
          and judged.get("coverage", {}).get("refused_obligations") == []
          and not [f for f in judged.get("findings", []) if f.get("severity") == "flag"],
          str((rca, judged.get("stop_reason"),
               judged.get("coverage", {}).get("refused_obligations"))))
    uncertain[9] = uncertain[9].replace("towels", "qzzxv")
    fresh = os.path.join(d, "unreadable-fresh.txt")
    with open(fresh, "w", encoding="utf-8") as fh:
        fh.write("\n".join(uncertain) + "\n")
    rcu, outu, _ = run("finish", fresh, "--title=wakes the rain", *common)
    unjudged = _machine_result(outu)
    # 2026-10-01, CLAUDE.md standing rule 5: the prominence band [2, 7] is
    # deleted, so its `prominence:L4`/`prominence:L10` refusals are gone and
    # neither line is an unresolved target any more (stop UNCERTIFIED after
    # 0 rounds, was NO_PROGRESS with UNRESOLVED: L4, L10). The disputed
    # readings still leave the METER layer (fit.py) undecided -- 'into'
    # (stress on either syllable) on L4, 'towels' (T AW1 AH0 L Z / T AW1 L
    # Z) on L10 -- and those refusals stood before the ruling too, so the draft
    # still cannot certify. superseded: {"prominence:L4", "prominence:L10"}
    # among the refused obligations.
    _uref = unjudged.get("coverage", {}).get("refused_obligations", [])
    # ~~"the prior ambiguous readings stay uncertified", with
    # meter:PROMINENCE_UNDECIDED:L4 among the refusals~~ (2026-10-04, above).
    check("CONTROL: an unreadable word stays uncertified despite zero flags",
          rcu == 2 and unjudged.get("whole_flags") == []
          and unjudged.get("coverage", {}).get("certified") is False
          and unjudged.get("unresolved_lines") == []
          and not [f for f in unjudged.get("findings", []) if f.get("severity") == "flag"]
          and _uref == ["meter:COUNT_IS_A_LOWER_BOUND:L10"]
          and not any(x.startswith("prominence:") for x in _uref),
          str(_uref))
    shutil.rmtree(d, ignore_errors=True)


def test_the_pasted_song_has_the_same_door_as_a_planned_one():
    print("\n49. `recover` is a verb, and `revise` under defer: renders and "
          "stamps a pasted song's stop (`MISSING.md` M-195)")
    # THE OWNER'S RULING (2026-08-23, quality/recover.py's docstring): a
    # pasted song goes through every step a planned one does, and the first
    # step is to STRUCTURE it. `quality/recover.py` did that and had no verb
    # and no tool — `python3 quality/recover.py` was the only door, and it
    # printed no mandate spelling a caller could hand on. And a pasted song
    # could be LOOPED (`revise --propose=defer:`) but never FINISHED: only
    # `finish` rendered and stamped, and `finish` needs a seed.
    d = tempfile.mkdtemp()
    # The bank song this read is deleted (2026-10-27); its phonological twin
    # keeps the sections, the returns (6,9;6,14) and the shape.
    # ~~song = fixtures/twin_bank_17.txt~~ (typed; 2026-12-08, "seeds, not
    # typed lines"): the twin's shape drawn by `drawn_blueprints.build` --
    # its eleven marked sections and line counts, the one-line chorus at
    # L6 returning word for word at L9 and L14 -- and written with
    # `drawn_blueprints.write`, whose `[section]` rows are the marks.
    _m = {"beats": 4, "unit": 4, "groups": [2, 2]}
    _bp = _DB.build((("verse1", _m, (8, 8, 8, 8)), ("prechorus1", _m, (8,)),
                     ("chorus1", _m, (8,)), ("false_ending1", _m, (8,)),
                     ("prechorus2", _m, (8,)), ("chorus2", _m, ("chorus1",)),
                     ("tag1", _m, (8, 8, 8)), ("prechorus3", _m, (8,)),
                     ("chorus3", _m, ("chorus1",)),
                     ("postchorus1", _m, (8, 8, 8)), ("coda1", _m, (8,))),
                    "test_verbs/§49 pasted song")
    song = _DB.write(_bp, d, "pasted")[1]
    rc, out, _ = run("recover", song)
    check("`recover` on a banked song exits 3 — the meter is REFUSED, a "
          "work order and not a failure — and prints the two declarations",
          rc == 3 and "MANDATE SPELLING" in out
          and re.search(r"^\s*groups: \S+", out, re.M)
          and re.search(r"^\s*returns: 6,9;6,14", out, re.M)
          and "EXIT 3" in out and "meter" in out,
          f"rc {rc}; " + out[out.find("MANDATE SPELLING"):][:160])
    rc, out, _ = run("recover", song, "--bogus", expect_rc=2)
    check("an unknown flag refuses at exit 2, like every verb",
          rc == 2 and "REFUSED" in out, f"rc {rc}")
    rc, out, _ = run("recover", expect_rc=2)
    check("no file refuses with the usage", rc == 2 and "recover LYRIC.txt" in out,
          f"rc {rc}")
    # THE STAMP ON A PASTED SONG'S LOOP: no seed, a declared mandate, the
    # same [FINISHED — …] shape `finish` prints, with `declared mandate`
    # where a seed would stand, so the connector reads both.
    # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): on
    # the noisy song's first four lines (typed then, drawn by `_noisy_lines`
    # since 2026-12-08) L2~L3 (four/own) held under one reading,
    # so that run stamps `exit 0 — SUCCESS after 0 round(s) — no line flag
    # stands`, certified. superseded: exit 2, COVERAGE UNCERTIFIED:
    # rhyme:2:3:0. Both checks below are about an UNCERTIFIED stop, so L3's
    # end word is replaced by one no dictionary reads (`qzzxv`): the stamp
    # is `exit 2 — NO_PROGRESS after 1 round(s) — UNRESOLVED: L3 — COVERAGE
    # UNCERTIFIED: rhyme:2:3:0`.
    pasted = _noisy_lines()[:4]
    # ~~qzzxv~~ (a typed non-word; 2026-12-08): a drawn one.
    _nw = CL.nonword("test_verbs/§49 unread end word")
    if _nw[:-1] in CL.cmudict():
        raise AssertionError(f"PREMISE: the non-word {_nw!r} is read")
    pasted[2] = " ".join(pasted[2].split()[:-1] + [_nw])
    draft = os.path.join(d, "draft.txt")
    with open(draft, "w", encoding="utf-8") as fh:
        fh.write("\n".join(pasted) + "\n")
    state = os.path.join(d, "state.json")
    rc, out, _ = run("revise", draft, "--groups=2,3;1,4", "--attempts=0",
                     "--backtrack=0", f"--propose=defer:{state}")
    m = re.search(r"\[FINISHED — declared mandate — exit (\d) — (\w+) after "
                  r"(\d+) round\(s\) — ([^\]]+)\]", out)
    result = _machine_result(out)
    check("`revise --propose=defer:` renders the lines in order under a "
          "[FINISHED — declared mandate — …] stamp at a stop condition",
          pasted[2].endswith(f" {_nw}")
          and rc == 2 and result.get("status") == "finished"
          and result.get("coverage", {}).get("certified") is False
          and result.get("final_draft") == pasted
          and "THE SONG, PERFORMANCE ORDER" in out
          and m is not None and int(m.group(1)) == rc
          and "COVERAGE UNCERTIFIED" in m.group(4),
          f"rc {rc}; " + (m.group(0) if m else "(no stamp)"))
    rc2, out2, _ = run("revise", draft, "--groups=2,3;1,4", "--attempts=0",
                       "--backtrack=0")
    stub = _machine_result(out2)
    check("the stub exposes the same accepted artifact and honest uncertified stop",
          rc2 == rc and stub.get("status") == "finished"
          and stub.get("final_draft") == result.get("final_draft")
          and stub.get("coverage") == result.get("coverage")
          and stub.get("presentation_text") == result.get("presentation_text")
          and "[FINISHED — declared mandate — exit 2" in stub.get("presentation_text", "")
          and not any(line.strip().startswith("[FINISHED") for line in out2.splitlines())
          and "THE SONG, PERFORMANCE ORDER" not in out2,
          f"rc {rc2}")


def test_the_plan_report_discloses_density_and_audibility():
    print("\n50. the `plan` report says what DENSITY it drew and how much of "
          "its end-web is HEARD as rhyme (`MISSING.md` M-191, M-192)")
    # Two coordinates the planner discloses in `choices` and the CLI had to
    # PRINT, because the connector returns this report and nothing else:
    # the density cap (M-191) and the audible / bare / inaudible partition
    # of the end-bound groups (M-192). Both are records — the report of a
    # draw, never a gate — and both are asserted against the plan's own
    # numbers rather than a remembered figure.
    import json as _json
    d = tempfile.mkdtemp()
    bp = os.path.join(d, "bp.json")
    rc, out, _ = run("plan", "--seed=31", f"--out={bp}", expect_rc=0)
    with open(bp, encoding="utf-8") as fh:
        plan = _json.load(fh)
    # ~~au = plan["choices"]["audible"]~~ — REPINNED 2026-10-27 (owner-
    # approved plan, D5): the audible / END RHYME record is gone from planner
    # output ("NOT heard as end rhyme" was one of the labels removed), so
    # the plan carries no `audible` choice and the report prints no AUDIBLE
    # line. What replaced it is the per-group type draw, disclosed in
    # `choices.relations`.
    # ~~the report prints the density cap the plan drew~~ — REPINNED
    # 2026-10-04: the density draw is gone (owner's ruling: rhymes tie only
    # line ends), so the plan carries no `density` and prints no DENSITY line.
    check("the plan draws no density cap and the report prints no DENSITY "
          "line (removed 2026-10-04)",
          rc == 0 and "density" not in plan["choices"]
          and not re.search(r"^\s*DENSITY:", out, re.M),
          f"rc {rc}")
    check("...and no AUDIBLE / END RHYME record: the plan carries no "
          "`audible` choice and the report prints no AUDIBLE line (D5, "
          "2026-10-27)",
          "audible" not in plan["choices"]
          and not re.search(r"^\s*AUDIBLE:", out, re.M)
          and "END RHYME" not in out, f"rc {rc}")
    _rels = plan["choices"]["relations"]
    check("...and each group's type is disclosed where the draw is recorded: "
          "one schema:<name> per group, each with its proposals and "
          "rejections",
          len(plan["relations"]) == len(plan["groups"].split(";"))
          and all(v.startswith("schema:") for v in plan["relations"].values())
          and len(_rels["groups"]) == len(plan["relations"])
          and all("proposed" in g and "rejected" in g
                  for g in _rels["groups"]),
          str(plan["relations"])[:120])
    # ~~A declared global relation is carried, and named as declared.~~
    # 2026-12-07, the owner: "Remove the setting". A song plan takes no one
    # rhyme kind for the whole song: the plan verb refuses one, by name.
    rc_declared, out_declared, _ = run(
        'plan', '--seed=31', '--relation=class:CONSONANCE')
    check('a whole-song rhyme kind is refused by the plan verb, which names '
          'the rule and writes no plan',
          rc_declared == 2
          and 'takes no single rhyme kind for the whole song' in out_declared,
          out_declared[-200:])
    # THE WEBSITE'S PER-GROUP TYPE (2026-10-28): `--group-types=JSON` reaches
    # `make_plan(group_types=...)`, the request records it, the report says
    # how many groups were chosen, and the planner's refusals stay refusals.
    from quality import relations as _RL
    _perfect = list(_RL.REGISTRY).index("perfect rhyme")
    _gt = _json.dumps([{"group": 1, "type": _perfect}])
    rc_gt, out_gt, _ = run('plan', '--seed=31', f'--group-types={_gt}',
                           f'--out={bp}', expect_rc=0)
    with open(bp, encoding='utf-8') as fh:
        typed = _json.load(fh)
    check('--group-types makes group A the chosen type, the request records '
          'it, and the RELATION line counts it as chosen',
          rc_gt == 0
          and typed['relations'].get('A') == 'schema:perfect rhyme'
          and typed['request'].get('group_types')
          == [{"group": 1, "type": _perfect}]
          and re.search(r"RELATION: each of the \d+ mandated group\(s\) is "
                        r"judged by its own type alone \(1 chosen", out_gt)
          and f"--group-types={_gt}" in out_gt,
          str(typed['relations'])[:120])
    refused_gt = [run('plan', '--seed=31', f'--group-types={v}')
                  for v in ('[{"group": 1, "type": 1.5}]', '{"group": 1}',
                            '[{"group": 1, "type": 9999}]')]
    check('...and a bad --group-types entry is refused by name, never '
          'coerced or dropped',
          all(rc == 2 for rc, _, _ in refused_gt)
          and "not rounded or coerced" in refused_gt[0][1]
          and "JSON list" in refused_gt[1][1]
          and "registry's indices" in refused_gt[2][1],
          str([o[-200:] for _, o, _ in refused_gt])[:300])
    # ~~BOTH DECLARED (BB8, #519): a group the request typed keeps its own
    # type over the song-wide relation, and the RELATION line names it as
    # the exception~~. 2026-12-07 (owner: "Remove the setting"): there is no
    # song-wide relation to be an exception to. A per-group type beside a
    # whole-song kind does not let the whole-song kind through.
    _asson = list(_RL.REGISTRY).index("assonance")
    rc_both, out_both, _ = run(
        'plan', '--seed=7', '--relation=schema:pararhyme',
        f'--group-types=[{{"group":1,"type":{_asson}}}]')
    check('with --relation and --group-types both given, the whole-song kind '
          'is still refused, by name',
          rc_both == 2
          and 'takes no single rhyme kind for the whole song' in out_both,
          out_both[-200:])
    rc_far, out_far, _ = run('plan', '--seed=7',
                             f'--group-types=[{{"group":99,"type":{_asson}}}]')
    check('...and a type chosen for a group no draw reaches is refused naming '
          'the group and the most groups any candidate drew',
          rc_far == 2 and re.search(r"group\(s\) 99, and no candidate draw "
                                    r"for seed 7 has that many groups \(the "
                                    r"most any drew: \d+\)", out_far),
          out_far[-300:])
    brief = plan.get("writer_brief", "")
    # REPINNED 2026-10-04 from ~~"Where a binding sits" in brief~~: the plan
    # binds every member at its line's end now (owner's ruling), and the
    # legend prints only when a binding sits somewhere else.
    check("the writer brief carried in the blueprint has the capacity line "
          "the writer reads (M-192), and no placement legend when every "
          "binding is a line end",
          "Where a binding sits" not in brief
          # ~~No relation is drawn (N-relation model)~~ — 2026-10-27 (D1,
          # D5): each group draws a type, and the brief states its rule
          # ~~with no type name~~ (since 2026-11-20 the type's name stands
          # beside it).
          and "What each named relation asks" not in brief
          and "must stand in at least one relation" not in brief
          and re.search(r"must satisfy rule R\d+", brief) is not None
          # REPINNED 2026-11-21 from ~~"a line after the pickup"~~: the
          # ceiling counts every syllable of the line (bug hunt F4).
          and re.search(r"^\s+up to \d+ syllables in the whole line$",
                        brief, re.M) is not None
          # The syllable band is deleted (owner ruling 2026-09-28), so the
          # brief no longer asks for a minimum.
          and "the calibrated band asks" not in brief)


def test_the_batch_door_asks_independent_lines_together():
    """M-236: under `defer:` the loop asks every open line that cannot change
    another's answer in ONE suspension, folds the `L<n>:` row set as
    per-line records, writes what verify made of each, and under one
    attempt per line carries the rejection into the next round's question."""
    print("\n54. the BATCH DOOR under `--propose=defer:` — independent lines "
          "are asked together, folded apart, judged on the record, and the "
          "rejection reaches the next round (M-236)")
    d = tempfile.mkdtemp()
    draft = os.path.join(d, "draft.txt")
    state = os.path.join(d, "state.json")
    # Four pairs, none of which rhymes under a declared plain RHYME, so every
    # even line is flagged and no two flagged lines share a group.
    # DRAWN (2026-12-08, "seeds, not typed lines"): ~~"we carried every box
    # across the yard" ... "and nobody remembered where the soap"~~ (eight
    # typed lines) are now sung lines whose end words the dictionary keys,
    # each pair's two ends on different stressed vowels (RHYME needs vowel
    # identity). (~~bench~~ -> floor, 2026-09-23, was chosen for an L3 whose
    # perfect field is not all one spelling; drawn ends are not checked for
    # that.)
    from quality import corpus_lines as CL
    _pool = CL.lines(24, "test_verbs/§54 draft", where=CL.filter_from(
        words="6-10", plain=True, is_readable=True, keyed=True))
    _vowel = lambda l: CL.end_key(l, "assonance")[0]  # noqa: E731
    _lines = []
    for _l in _pool:
        if len(_lines) % 2 == 0 or _vowel(_l) != _vowel(_lines[-1]):
            _lines.append(_l)
    _lines = _lines[:8]
    assert len(_lines) == 8, f"PREMISE: too few unrhymed pairs: {_pool}"
    with open(draft, "w") as fh:
        fh.write("\n".join(_lines) + "\n")
    mand = ["--groups=1,2;3,4;5,6;7,8", "--relation=RHYME"]
    rc, out, _ = run("revise", draft, *mand, f"--propose=defer:{state}",
                     expect_rc=4)
    st = json.load(open(state))
    pend = st["pending"]
    asked = [r["line"] for r in pend["record"].get("records", [])]
    check("the first suspension is ONE batch of the four independent open "
          "lines, not four questions",
          rc == 4 and pend["kind"] == "propose_batch" and asked == [2, 4, 6, 8],
          f"rc {rc} kind {pend['kind']} lines {asked}")
    check("the prompt says how many lines, names the answer shape, and "
          "carries one full brief per member",
          "REVISE 4 LINES AT ONCE" in pend["prompt"]
          and "ANSWER SHAPE" in pend["prompt"]
          and all(f"═ L{n} ═" in pend["prompt"] for n in asked)
          and pend["prompt"].count("REVISE ONE LINE") == 0,
          pend["prompt"][:120])
    check("every batch member records its round and the draft it was asked "
          "against, like a single question does (M-183)",
          all(r.get("round") == 1 and len(r.get("draft", "")) == 12
              and r["attempt"] == 0 for r in pend["record"]["records"]),
          pend["record"]["records"])

    # A row set missing a member REFUSES, and nothing is folded.
    # ~~"L2: the morning light was thin and hit us hard" ...~~ (typed,
    # 2026-12-08): three drawn lines.
    _rows = CL.lines(3, "test_verbs/§54 short answer",
                     where=CL.filter_from(words="6-10", plain=True))
    st["pending"]["answer"] = "\n".join(
        f"L{n}: {line}" for n, line in zip((2, 4, 6), _rows))
    json.dump(st, open(state, "w"))
    rc2, out2, _ = run("revise", draft, *mand, f"--propose=defer:{state}",
                       expect_rc=2)
    check("a batch answer missing a member REFUSES rather than folding the "
          "rows it did get", rc2 == 2 and "REFUSED" in out2
          and "L<n>: line" in out2, f"rc {rc2}")

    # Every member answered with ITS OWN LINE, which verify rejects as
    # "nothing was fixed", under ONE attempt per line and no backtrack: the
    # batch folds as four records, verify's verdict on each is on the record,
    # and round 2 asks the same four lines again, each carrying its round-1
    # rejection. REPINNED 2026-10-27 (D6 on #519): the answers were the
    # modal candidates, which the grader no longer rejects for being
    # predictable, so three of four were accepted and the round was not
    # barren.
    st["pending"]["answer"] = "\n".join(
        f"L{n}: {_lines[n - 1]}" for n in (2, 4, 6, 8))
    json.dump(st, open(state, "w"))
    one = os.path.join(d, "one.json")
    shutil.copy(state, one)
    rc3, out3, _ = run("revise", draft, *mand, "--attempts=1",
                       "--backtrack=0", f"--propose=defer:{one}",
                       expect_rc=4)
    st3 = json.load(open(one))
    folded = [(r["line"], r["attempt"], r["round"])
              for r in st3["answered"]["propose"]]
    check("the batch answer folded as FOUR per-line records, the replay "
          "file's own shape", folded == [(2, 0, 1), (4, 0, 1), (6, 0, 1),
                                         (8, 0, 1)], folded)
    outs = {(o["line"], o["attempt"], o["round"]): o
            for o in st3.get("outcomes", [])}
    check("what verify made of each answer is ON THE RECORD, with the "
          "grader's reasons", set(outs) == set(folded)
          and all(o["accepted"] is False and o["reasons"]
                  for o in outs.values()),
          {k: (o["accepted"], o["reasons"][:1]) for k, o in outs.items()})
    p3 = st3["pending"]
    check("under attempts=1 a barren round is not yet NO_PROGRESS: round 2 "
          "asks the same four lines again, as one batch",
          rc3 == 4 and p3["kind"] == "propose_batch"
          and [r["line"] for r in p3["record"]["records"]] == [2, 4, 6, 8]
          and p3["record"]["round"] == 2,
          f"rc {rc3} pending {p3['kind']} round {p3['record'].get('round')}")
    # REPINNED 2026-10-27 (D8 on #519): the rejection's REASONS reach the
    # next round, the rejected TEXT does not. superseded: "quotes its
    # ROUND-1 rejection, verbatim" (the rejected line was quoted).
    check("...and each member's brief carries its ROUND-1 rejection reasons, "
          "and never quotes the rejected text",
          p3["prompt"].count("in ROUND 1 was REJECTED.") == 4
          and "was REJECTED: '" not in p3["prompt"]
          and "PREVIOUS attempt was REJECTED" not in p3["prompt"],
          p3["prompt"].count("in ROUND 1 was REJECTED"))

    # CONTROL: under the default budget the re-ask inside the round is
    # unchanged — L2 attempt 2, alone, with the reasons.
    rc4, out4, _ = run("revise", draft, *mand, f"--propose=defer:{state}",
                       expect_rc=4)
    st4 = json.load(open(state))
    p4 = st4["pending"]
    check("CONTROL: under the default budget the rejected line is re-asked "
          "at once, alone, at attempt 2 — the single question as it was",
          rc4 == 4 and p4["kind"] == "propose"
          and p4["record"]["line"] == 2 and p4["record"]["attempt"] == 1
          and "PREVIOUS attempt was REJECTED" in p4["prompt"],
          f"rc {rc4} {p4['kind']} {p4['record']}")


def test_brief_prints_the_group_backtrack_pointer():
    """Actual empty conjunction and nonempty independent field render differently."""
    print("\n55. M-246 — actual ban-empty field prints the group-backtrack pointer")
    d = tempfile.mkdtemp()
    q = os.path.join(d, "empty-and-offered.txt")
    # DRAWN (2026-12-08, "seeds, not typed lines"): ~~help / kelp / yelp~~ and
    # ~~throat / float~~ (five typed lines) are now sung lines in two groups
    # whose one-syllable end words rhyme on one spelled ending, so L2 and L5
    # stand open (HOMEOTELEUTON) and the brief prints both.
    from quality import corpus_lines as CL
    _plain = CL.filter_from(plain=True)
    (_t1, _t2), (_p1, _p2) = CL.draw_pairs(
        2, "test_verbs/§55 same-spelled", "rhyme", where=_plain,
        like_spelling=True)
    _w1, _w2 = CL.words_of(_t1)[-1], CL.words_of(_t2)[-1]
    _t3 = CL.lines(1, "test_verbs/§55 third member", min_files=1,
                   where=lambda l: (_plain(l) and CL.readable(l)
                                    and CL.words_of(l)[-1] not in (_w1, _w2)
                                    and CL._like_spelled(_w1,
                                                         CL.words_of(l)[-1])
                                    and CL.end_key(l, "rhyme")
                                    == CL.end_key(_t1, "rhyme")))[0]
    with open(q, "w") as fh:
        fh.write("\n".join([_t1, _t2, _t3, _p1, _p2]) + "\n")
    rc, out, err = run("brief", q, "--groups=1,2,3;4,5",
                       "--relation=schema:perfect rhyme")
    empty = out.split("  L2:", 1)[1].split("  L3:", 1)[0] if "  L2:" in out else ""
    offered = out.split("  L5:", 1)[1].split("  WHOLE DRAFT", 1)[0] if "  L5:" in out else ""
    # REPINNED 2026-10-27 (D6 on #519): a brief carries no word lists, so
    # neither line prints a FORBIDDEN list, an offer, or the ban-emptied
    # pointer that named the backtrack. superseded: "the actual help/yelp
    # conjunction has forbidden answers but no offer …" and "the independent
    # throat field actually offers wrote/quote …".
    check("neither the help/yelp conjunction nor the independent throat line "
          "prints a word list or the ban-emptied pointer",
          rc == 0 and "  L2:" in out and "  L5:" in out
          and not any(t in empty + offered for t in
                      ("FORBIDDEN", "offered:", "NOTHING OFFERED")),
          f"rc {rc}; {(empty + offered)[:400] or err[-300:]}")


def test_a_slotted_pair_is_rendered_on_its_own_spans():
    print("\n— a pair bound at a mid-line word is rendered on the spans that "
          "JUDGED it, and the verb's NO JOINT CANDIDATE sentence is the "
          "brief's own, strike and all (`MISSING.md` M-253)")
    # REPORTED FROM THE CONNECTOR, 2026-09-06: `left is \`lies\`, not
    # \`Gauge\`` on a group bound at word 1 — the verdict's slot word printed
    # beside the END-WORD matrix cell's spans. Reproduced on M-184's own
    # probe: HEAD's renderer printed `right is \`lamp\`, not \`left\`` on
    # L2-L3 (group A at 3.T2); the fix prints the judging spans.
    d = tempfile.mkdtemp()
    draft = os.path.join(d, "probe.txt")
    # DRAWN (2026-12-08, "seeds, not typed lines"): ~~"she shut the door" /
    # "and walked into the night" / "i left my keys beside the lamp"~~ (typed)
    # are now sung lines, as their words. L1 and L3 end on two words after
    # the same word (the typed pair's "the door" / "the lamp", which the
    # control's MOSAIC span reaches over); the end words of L1/L3 and L2's
    # end word with L3's second word (T2) rest on different stressed vowels,
    # so neither pair rhymes; those two are one syllable each, so the span
    # label prints each as a whole word.
    from quality import corpus_lines as CL
    _vowel = lambda w: CL.end_key(w, "assonance")[0]  # noqa: E731
    _plain = CL.filter_from(words="4-8", plain=True, is_readable=True,
                            keyed=True)
    _l1, _l3 = next(
        (" ".join(CL.words_of(a)), " ".join(CL.words_of(b)))
        for a, b in CL.draw_keyed_pairs(
            20, "test_verbs/§slotted pair L1 L3",
            lambda l: CL.words_of(l)[-2], where=_plain)
        if _vowel(CL.words_of(a)[-1]) != _vowel(CL.words_of(b)[-1])
        and CL.end_key(CL.words_of(b)[1], "rhyme") is not None
        and CL.syllables(CL.words_of(b)[1]) == 1)
    _left = _l3.split()[1]
    _l2 = " ".join(CL.words_of(CL.lines(
        1, "test_verbs/§slotted pair L2",
        where=lambda l: _plain(l) and CL.end_key(l, "assonance")[0]
        != _vowel(_left) and CL.syllables(CL.words_of(l)[-1]) == 1)[0]))
    _night = _l2.split()[-1]
    with open(draft, "w") as fh:
        fh.write(f"{_l1}\n{_l2}\n{_l3}\n")
    # The broad relation default leaves these obligations unjudged. This
    # rendering test needs actual judged violations, so declare its comparator.
    rc, out, _ = run("brief", draft, "--groups=2,3.T2;1,3",
                     "--relation=class:RHYME")
    findings = _machine_result(out).get("findings", [])
    check("the span controls are actual judged violations on both declared pairs",
          {tuple(f.get("locations", [])) for f in findings
           if f.get("code") == "SCHEME_VIOLATION" and f.get("severity") == "flag"}
          == {(1, 3), (2, 3)})
    lines = out.splitlines()
    def _block(head):
        i = next((k for k, ln in enumerate(lines) if head in ln), None)
        return "\n".join(lines[i:i + 3]) if i is not None else ""
    slotted = _block("FAILS L2-L3")
    check("the slotted pair's FAILS block scores `night ~ left` — the T2 "
          "word, which is what the grader judged",
          rc == 0 and f"scored on: {_night}  ~  {_left}" in slotted, slotted)
    check("...and carries NO attribution banner: label and evidence agree",
          slotted and "NAMED PAIR IS NOT THE EVIDENCE" not in slotted,
          slotted)
    dflt = _block("FAILS L1-L3")
    check("CONTROL: the default-slot pair still discloses its MOSAIC reach "
          "with the banner, byte-for-byte the §27 invariant",
          "MOSAIC (" in dflt and "NAMED PAIR IS NOT THE EVIDENCE" in dflt,
          dflt)
    # ONE SENTENCE, TWO RENDERERS (doctrine 1). `Brief.__str__` struck
    # "the MANDATE is what needs revising" on 2026-09-03 (M-202); the verb
    # kept printing it live, directly above the brief's struck copy on the
    # connector — a tool contradicting itself in adjacent lines.
    src = open(os.path.join(ROOT, "lyric_harness.py"), encoding="utf-8").read()
    i = src.find('"      NO JOINT CANDIDATE: nothing in the "')
    verb = src[i:i + 500]
    check("the verb's NO JOINT CANDIDATE line carries the strike and the "
          "M-202 note, as the brief's does",
          i >= 0 and "~~The MANDATE is what needs" in verb
          and "STRUCK 2026-09-03" in verb, verb[:240])
    check("...and no live copy of the old sentence survives in either "
          "renderer",
          "revising, not the line.\")" not in src
          and 'is what needs revising, not the line."' not in src)


def test_the_group_verdict_is_on_the_state_and_quoted_next_round():
    print("\n— a rejected joint rewrite is ON THE STATE with the grader's "
          "reasons, and the next group question quotes it (`MISSING.md` "
          "M-253)")
    # THE SHAPE A WRITER SAW, 2026-09-06: the same group question three
    # rounds running, every answer gone, no reason given. Tier 2 had no
    # `record` hook and no `prior`; tier 1 has had both since M-236.
    from quality.test_loop import ANCHOR_HAS_A_LIVE_GROUP, LIVE_GROUPS
    d = tempfile.mkdtemp()
    draft = os.path.join(d, "live.txt")
    with open(draft, "w") as fh:
        fh.write("\n".join(ANCHOR_HAS_A_LIVE_GROUP) + "\n")
    state = os.path.join(d, "st.json")
    groups = "--groups=" + ";".join(",".join(str(n) for n in g)
                                   for g in LIVE_GROUPS)
    mand = (groups, "--relation=class:RHYME", "--attempts=1",
            "--backtrack=1", "--max-rounds=3", f"--propose=defer:{state}")
    rejected, asked_group, quoted = None, 0, ""
    for _ in range(14):
        rc, out, _ = run("revise", draft, *mand, expect_rc=None)
        if rc != 4:
            break
        st = json.load(open(state))
        pend = st.get("pending") or {}
        kind = pend.get("kind")
        rec = pend.get("record") or {}
        gos = [o for o in st.get("group_outcomes", [])
               if o.get("accepted") is False and o.get("reasons")]
        if kind == "propose_group":
            asked_group += 1
            if gos and "rewrite of this group in ROUND" in pend.get("prompt", ""):
                rejected, quoted = gos[0], pend["prompt"]
                break
            members = rec.get("members") or []
            pend["answer"] = "\n".join(
                f"L{n}: {ANCHOR_HAS_A_LIVE_GROUP[n - 1]}" for n in members)
        elif kind == "propose_batch":
            pend["answer"] = "\n".join(
                f"L{r['line']}: {ANCHOR_HAS_A_LIVE_GROUP[r['line'] - 1]}"
                for r in rec.get("records", []))
        elif kind == "propose":
            pend["answer"] = ANCHOR_HAS_A_LIVE_GROUP[rec["line"] - 1]
        else:
            break
        st["pending"] = pend
        json.dump(st, open(state, "w"))
    check("a group question was asked on the deferred path", asked_group > 0,
          asked_group)
    check("a rejected joint rewrite is recorded on `group_outcomes` with "
          "members, round, the answer and the grader's reasons",
          rejected is not None and rejected.get("members")
          and rejected.get("text", "").startswith("L")
          and any("nothing was fixed" in r for r in rejected["reasons"]),
          rejected)
    check("...and the NEXT group question quotes that rejection, round, "
          "text and reasons, verbatim",
          "rewrite of this group in ROUND" in quoted
          and "nothing was fixed" in quoted,
          quoted[quoted.find("ATTEMPT"):quoted.find("ATTEMPT") + 320])



def test_types_can_declare_its_position_and_names_the_missing_axis():
    """57. `types --position=` REACHES THE 31 NAMES THAT NEED ONE, AND THE
    BARE VERB STOPS BLAMING THE VOCABULARY (`MISSING.md` M-34).

    `night`/`light` is a masculine rhyme and the verb printed `UNNAMED at
    this coordinate — the space is larger than the vocabulary`, which was a
    true sentence about the wrong thing: 31 of the 49 NAMED keys need a
    non-None `position`, `classify_pair` takes two bare words and no line,
    and nothing on the command line could declare one. The mandate path was
    fixed in August (`grade()` passes 'end'); the writer's own entry point
    was not.
    """
    print("\n57. `types --position=` names a masculine rhyme, and the bare "
          "verb names the MISSING AXIS rather than the space (M-34)")
    from quality import rhyme_types as RT
    from quality import corpus_lines as CL
    # DRAWN (2026-12-08, "seeds, not typed lines"): ~~night -- light~~,
    # ~~mother -- brother~~, ~~cat -- dog~~ and ~~cat -- hat~~ (typed) are now
    # rhyme pairs of one and of two syllables, the two-syllable pair stressed
    # on its first syllable, and a pair of one-syllable words sharing no phone.
    (_m1, _m2), (_c1, _c2) = CL.draw_word_pairs(
        2, "test_verbs/§57 masculine", "rhyme",
        where=lambda w: CL.syllables(w) == 1)
    (_f1, _f2), = CL.draw_word_pairs(
        1, "test_verbs/§57 feminine", "rhyme",
        where=lambda w: (CL.syllables(w) == 2
                         and len(CL.end_key(w, "assonance") or ()) == 2))
    _ph = lambda w: {re.sub(r"\d", "", p) for p in CL.cmudict()[w]}  # noqa: E731
    _u1, _u2 = next(p for p in CL.draw_word_pairs(
        40, "test_verbs/§57 unnamed", "none",
        where=lambda w: CL.syllables(w) == 1) if not _ph(p[0]) & _ph(p[1]))
    rc0, bare, _ = run("types", _m1, "--", _m2)
    check("bare `types night -- light` is UNNAMED (the premise still holds)",
          rc0 == 0 and "NAMES: UNNAMED" in bare,
          [l for l in bare.splitlines() if "NAMES" in l][:1])
    need = sum(1 for k in RT.NAMED if k[RT.AXIS_INDEX["position"]] is not None)
    check("...and the message names the MISSING COORDINATE, not the "
          "vocabulary: `--position=` is absent, and the count of names "
          "needing it is derived from NAMED at print time",
          "INCOMPLETE" in bare and "--position=" in bare
          and "larger than the vocabulary" not in bare
          and f"{need} of {len(RT.NAMED)}" in bare,
          [l for l in bare.splitlines() if "NAMES" in l][:1])
    rc1, end, _ = run("types", _m1, "--", _m2, "--position=end")
    check("`--position=end` NAMES it — masculine rhyme, from the same table "
          "the mandate path reaches",
          rc1 == 0 and "masculine rhyme" in end and "position: end" in end,
          [l for l in end.splitlines() if "NAMES" in l or "position" in l][:2])
    rc2, fem, _ = run("types", _f1, "--", _f2, "--position=end")
    check("...and a feminine pair names feminine rhyme under the same flag "
          "(the coordinate is read, not a label)",
          rc2 == 0 and "feminine rhyme" in fem,
          [l for l in fem.splitlines() if "NAMES" in l][:1])
    rc3, still, _ = run("types", _u1, "--", _u2, "--position=end")
    check("a pair that IS unnamed at a COMPLETE coordinate gets the old "
          "sentence — the space is larger than the vocabulary — because now "
          "that sentence is true of it",
          rc3 == 0 and "NAMES: UNNAMED at this coordinate" in still
          and "INCOMPLETE" not in still,
          [l for l in still.splitlines() if "NAMES" in l][:1])
    rc5, mono, _ = run("types", _c1, "--", _c2, "--position=end")
    names = next((l for l in mono.splitlines() if "NAMES:" in l), "")
    check("two single words name no type whose span crosses a word "
          "boundary — mosaic, compound, broken, split and phrasal rhyme need "
          "one, and the boundary was DECLARED onto the pair, not measured "
          "(song run A, 2026-09-30)",
          rc5 == 0 and "masculine rhyme" in names
          and not any(n in names for n in ("mosaic rhyme", "compound rhyme",
                                             "broken rhyme", "split rhyme",
                                             "phrasal rhyme")), names)
    rc4, help_, _ = run("--help")
    check("`--help` spells the flag beside the verb (the map, the usage and "
          "the dispatch are one set — `wiring`'s rule)",
          "[--position=]" in help_,
          [l for l in help_.splitlines() if "types" in l][:1])



def test_density_declares_its_line_window():
    """58. `density --window=N` — THE LINE DISTANCE IS A DECLARED COORDINATE,
    PRINTED ON EVERY RUN, AND THE SYLLABLE CAP STOPS SHARING ITS NAME
    (`MISSING.md` E-3).

    `rhyme_density` asked cross-line matches at distance 1 by the shape of
    one loop; `relations.py`'s `internal rhyme` schema asks song-wide; and
    `internal_matches(max_window=)` capped SPAN LENGTH in syllables under
    the same word. Two answers to one question, three readers, no coordinate.
    """
    print("\n58. `density --window=N` is read, printed and refused in one "
          "shape; `max_span` is the syllable cap's own name (E-3)")
    import inspect
    import tempfile
    import lyric_harness as LH
    sig = inspect.signature(LH.internal_matches)
    check("`internal_matches` caps the span as `max_span` (syllables) and "
          "has NO parameter called window — the line window is not its "
          "coordinate", "max_span" in sig.parameters
          and "max_window" not in sig.parameters
          and "window" not in sig.parameters, list(sig.parameters))
    sig2 = inspect.signature(LH.rhyme_density)
    check("`rhyme_density` declares `window=1` — the default that keeps "
          "every earlier reading byte-identical",
          sig2.parameters["window"].default == 1, sig2)
    tmp = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                      encoding="utf-8")
    # L1 and L3 share two internal families (lamp/damp, out/stout); L2 shares
    # nothing with either, so distance 1 finds no cross-line match and
    # distance 2 does.
    # DRAWN (2026-12-08, "seeds, not typed lines"; ~~"the lamp is out" /
    # "some quiet road" / "the damp is stout"~~, typed): L1 `a1 b1`, L2
    # `c d`, L3 `a3 b3`, where a1/a3 and b1/b3 are one-syllable rhyme pairs
    # ending on a consonant and no two of a1, b1, c, d (nor a3, b3, c, d)
    # share a phone, so only distance 2 reaches the two families.
    from quality import corpus_lines as CL
    _ph = lambda w: {re.sub(r"\d", "", p) for p in CL.cmudict()[w]}  # noqa: E731
    _apart = lambda *ws: all(not _ph(x) & _ph(y) for i, x in enumerate(ws)  # noqa: E731
                             for y in ws[i + 1:])
    _fam = CL.draw_word_pairs(
        40, "test_verbs/§58 families", "rhyme",
        where=lambda w: (CL.syllables(w) == 1
                         and not CL.cmudict()[w][-1][-1].isdigit()))
    _a1, _a3 = _fam[0]
    _b1, _b3 = next(p for p in _fam[1:] if _apart(_a1, p[0])
                    and _apart(_a3, p[1]) and _apart(_a1, p[1])
                    and _apart(_a3, p[0]))
    _c, _d = [x["word"] for x in CL.draw_words(
        2, "test_verbs/§58 middle line",
        where=lambda w: _apart(w, _a1, _b1) and _apart(w, _a3, _b3))]
    tmp.write(f"{_a1} {_b1}\n{_c} {_d}\n{_a3} {_b3}\n")
    tmp.close()
    try:
        rc1, w1, _ = run("density", tmp.name)
        rc2, w2, _ = run("density", tmp.name, "--window=2")
        rc0, w0, _ = run("density", tmp.name, "--window=0")
        check("every run PRINTS its window, default included",
              rc1 == 0 and "window: 1 line(s)" in w1
              and rc2 == 0 and "window: 2 line(s)" in w2
              and rc0 == 0 and "window: 0 line(s)" in w0,
              [l for l in (w1 + w2 + w0).splitlines() if "window" in l][:3])
        def dens(out):
            return [l.split(":")[1].strip() for l in out.splitlines()
                    if l.strip().startswith("L")]
        check("`--window=2` reaches the L1~L3 matches that distance 1 cannot "
              "— the coordinate is READ, not labelled",
              dens(w2) != dens(w1) and dens(w2)[0] > dens(w1)[0]
              and dens(w2)[2] > dens(w1)[2],
              f"w1 {dens(w1)} w2 {dens(w2)}")
        check("...and `--window=0` is within-line only, no larger than "
              "distance 1 anywhere",
              all(float(a) <= float(b) for a, b in zip(dens(w0), dens(w1))),
              f"w0 {dens(w0)} w1 {dens(w1)}")
        rcx, outx, errx = run("density", tmp.name, "--window=two")
        rcn, outn, _ = run("density", tmp.name, "--window=-1")
        rcf, outf, _ = run("density", tmp.name, "--nope")
        check("a bad window, a negative one and an unknown flag each REFUSE "
              "at exit 2 in the one shape",
              rcx == 2 and outx.lstrip().startswith("REFUSED")
              and "Traceback" not in errx
              and rcn == 2 and outn.lstrip().startswith("REFUSED")
              and rcf == 2 and outf.lstrip().startswith("REFUSED"),
              f"{rcx} {rcn} {rcf}")
        res = LH.rhyme_density(LH.Lexicon(), LH.load_lyric_lines(tmp.name),
                               LH.Declaration(), window=2)
        check("the API returns the window it read, beside the numbers",
              res["window"] == 2, res["window"])
        # PER RELATION (the N-relation model): each relation a match stands
        # in gets its own coverage; `overall` is their union, so no
        # relation's share exceeds it. lamp/damp and out/stout are perfect
        # rhymes, so RHYME, ASSONANCE and CONSONANCE each carry them.
        br = res["by_relation"]
        check("density is reported PER RELATION — a perfect-rhyme match "
              "counts toward RHYME, ASSONANCE and CONSONANCE alike — and no "
              "relation's share exceeds the union `overall`",
              br and set(br) <= set(LH.ADMITTABLE_RELATIONS) | {"REPEAT"}
              and {"RHYME", "ASSONANCE", "CONSONANCE"} <= set(br)
              and max(br.values()) <= res["overall"],
              f"{br} overall {res['overall']}")
    finally:
        os.unlink(tmp.name)
    from quality import relations as RL
    note = RL.REGISTRY["internal rhyme"].note
    check("the `internal rhyme` schema note STATES its frame — song-wide — "
          "and names the other reader's declared window, so the two answers "
          "carry their coordinates",
          "WHOLE SONG" in note and "window=" in note and "E-3" in note,
          note[-160:])



def test_tryline_is_the_loops_own_acceptance_decision():
    """60. THE PRE-FLIGHT ANSWERS WITH THE LOOP'S OWN VERDICT, OVER THE
    LOOP'S OWN DEFINITION OF WHAT AN ANSWER MOVES (`MISSING.md` M-302).

    WHY THE VERB EXISTS, measured 2026-09-19. A `finish` cycle on the
    seed-1000 case ran 8, 11 then 15 minutes and lengthening; the acceptance
    decision alone runs in 31 s, and 9 s on the twelve-line fixture below. So
    a writer could learn a candidate's fate only by SPENDING a cycle on it,
    and two independent agent writers driving `--propose=defer:` answered
    that by building their own pre-flight rigs — a syllable counter, a
    density/prominence band checker, a schema prober, and a shell wrapper
    around this very verdict — 1,495 tool calls between them. Standing rule 3
    names it exactly: *an improvised script used twice is a defect report,
    not a convenience.*

    WHAT IS PINNED, and it is the seam rather than the wording. (a) The verb
    calls `Reviser.verify` — the loop's own acceptance decision — and decides
    nothing itself. (b) What an answer MOVES comes from
    `loop.apply_candidate`, extracted in this lot so the loop and the
    pre-flight cannot disagree about a declared verbatim return (doctrine 1).
    (c) `_try_tier1` no longer spells that inline, so there is ONE definition
    and not two. (d) The mirroring is not a no-op on the fixture: it is the
    difference between fixing `RETURN_NOT_VERBATIM` and leaving it standing,
    which is what a hand-rolled pre-flight gets wrong — measured while
    building the verb, editing L7 of the seed-1000 draft without its return
    class reported TWO new flags where the loop's own apply reports ONE.
    """
    print("\n60. `tryline` is the loop's acceptance decision, over the "
          "loop's definition of what an answer moves (M-302)")
    import ast
    import io as _io
    import tempfile
    from quality import loop as LP
    from quality import schemes as SC

    # (a) ONE DEFINITION — the loop calls it, and no longer spells it inline.
    src = _io.open(os.path.join(ROOT, "quality", "loop.py"),
                   encoding="utf-8").read()
    tree = ast.parse(src)
    tier1 = next((n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == "_try_tier1"),
                 None)
    check("`_try_tier1` exists to be asked about", tier1 is not None)
    calls = {getattr(n.func, "id", getattr(n.func, "attr", ""))
             for n in ast.walk(tier1) if isinstance(n, ast.Call)}
    check("the loop CALLS `apply_candidate` rather than spelling the "
          "mirror inline", "apply_candidate" in calls, sorted(calls)[:12])
    inline = [n for n in ast.walk(tier1)
              if isinstance(n, ast.Subscript)
              and isinstance(n.value, ast.Name) and n.value.id == "after"]
    check("and the inline `after[...] = candidate` spelling is GONE — a "
          "second copy is how two readers start disagreeing (doctrine 1)",
          not inline, f"{len(inline)} inline subscript(s) of `after`")

    # (b) THE CONTRACT, on a mandate built here: a verbatim return moves as a
    #     CLASS, and a line in none moves alone.
    # DRAWN (2026-12-08, "seeds, not typed lines"): ~~"one two three four" /
    # "five six seven eight" (twice) / "nine ten eleven twelve"~~ and the
    # candidates ~~"a wholly new line"~~ and ~~"another line"~~ (typed) are
    # now five different sung lines, L3 a copy of L2.
    from quality import corpus_lines as CL
    _five = CL.lines(5, "test_verbs/§60 apply_candidate",
                     where=CL.filter_from(words="3-8", plain=True))
    assert len(set(_five)) == 5, f"PREMISE: drawn lines repeat: {_five}"
    lines = [_five[0], _five[1], _five[1], _five[2]]
    m = SC.mandate([[1, 4]], n_lines=4, returns=[[2, 3]])
    from quality import revise as RV2
    rv = RV2.Reviser()
    after, targets = LP.apply_candidate(rv, lines, m, 2, _five[3])
    check("a line in a declared verbatim return moves its WHOLE class",
          targets == {2, 3}, str(sorted(targets)))
    check("...and the draft carries the answer at every member",
          after[1] == after[2] == _five[3], str(after[1:3]))
    naive = list(lines)
    naive[1] = _five[3]
    check("MUTATION: the naive one-line apply is a DIFFERENT draft, so the "
          "mirror is not a no-op on this fixture", naive != after)
    after2, targets2 = LP.apply_candidate(rv, lines, m, 1, _five[4])
    check("a line in NO return moves alone", targets2 == {1},
          str(sorted(targets2)))
    check("...and its mates are untouched", after2[1:] == lines[1:])

    # (c) THE VERB ITSELF, on a real plan. Seed 566 under `verse-chorus`
    #     (declared since #671 took away the CLI's own default form)
    #     declares RETURNS 2,3, so
    #     asking about L3 must move L2 with it — the mirroring reaching the
    #     command line, not just the library.
    #     RE-MEASURED 2026-11-13: the planner draws from the whole section
    #     table now (owner's ruling: refrain and burden are ordinary
    #     sections), so every seed plans a different song. Seed 566 plans
    #     the six sections seed 7 used to plan, at the same sizes
    #     (prechorus, chorus, chorus, two-line postchorus, six-line verse,
    #     coda) with the same single return; every value below is measured
    #     on it. Superseded: seed 7 throughout this test.
    tmpd = tempfile.mkdtemp()
    draft = os.path.join(tmpd, "d12.txt")
    _io.open(draft, "w", encoding="utf-8").write(
        "the water holds the light\nthe morning turns to grey\n"
        "nothing here is still\nand i will find a way\n"
        "keep the low knot tight\nsay what the river wrote\n"
        "hold the door for rain\nnothing turns about\n"
        "carry the cold stone\nmarry the old bone\n"
        "quiet folds a wing\ngrief is a small thing\n")
    # RE-MEASURED 2026-12-07: ~~RETURNS 2,3~~. With no whole-song rhyme kind
    # and no four-line stanza size (owner's rulings) seed 566 re-deals, so
    # the return class is read off its plan rather than pinned. L3 must be
    # in one (the premise), and the draft's lines in it must differ.
    from quality import plan as _PL60
    _p566 = _PL60.make_plan(566, form="verse-chorus", lines=12)
    _classes = [[int(x) for x in r.split(",")]
                for r in (_p566.get("returns") or "").split(";") if r]
    klass = next((c for c in _classes if 3 in c), [])
    _dl = _io.open(draft, encoding="utf-8").read().splitlines()
    check("PREMISE: seed 566's plan returns L3, and the draft's lines in that "
          "class differ", len(klass) >= 2
          and len({_dl[i - 1] for i in klass}) > 1, str(_classes))
    rc, out, _ = run("tryline", draft, "3", "nothing here is very still",
                     "--seed=566", "--form=verse-chorus", "--lines=12", expect_rc=0)
    row = _machine_result(out)
    check("the verb ACCEPTS a good candidate at exit 0", rc == 0, out[-400:])
    check("...and reports the return class as what it MOVED",
          row.get("moves") == sorted(klass), str(row.get("moves")))
    check("...and says so in the report a human reads",
          "a declared verbatim return moves as a class" in out)
    # THE FIX THAT ONLY THE MIRROR EARNS. The fixture's L2 and L3 differ, so
    # the draft opens carrying RETURN_NOT_VERBATIM; answering BOTH clears it
    # and answering L3 alone cannot. This is the measurable difference
    # between the shared definition and a hand-rolled pre-flight.
    fixed = {tuple(x) for x in (row.get("fixed") or ())}
    # The finding sits on the class's later line, the copy (~~3~~, the copy
    # of 2, until 2026-12-07).
    check("the mirror is what FIXES the return, which a line-only apply "
          "leaves standing", (max(klass), "RETURN_NOT_VERBATIM") in fixed,
          str(sorted(fixed)))

    # A REJECTION IS AN ANSWER, AND IT EXITS 3 — the code `revise`/`song`
    # already use for "a gate said no" — never 2, which this file reserves
    # for a question the harness could not answer at all. The three counts
    # ride out separately (doctrine 79): what was fixed, what new FLAG
    # rejected it, and what new NOTE did not.
    # One hundred syllables ("area" x33, then "king") in a bar of ~~99/8
    # with a one-beat pickup~~ ~~11/64 with a half-beat pickup~~ (re-measured
    # 2026-10-21: the beat count is drawn under the owner's equal-weight
    # default now, and the unit last) a 23-beat line, eight bars of 3/16
    # with a one-beat pickup (re-measured 2026-11-13 on seed 566): more
    # syllables than slots, so the
    # meter layer's
    # SLOTS_EXCEEDED rejects it, and the end word newly collides with the
    # free L11/L12 ('wing', 'thing') — a new NOTE beside the new FLAG.
    # (Re-measured 2026-10-01: "a king" was rejected only by the prominence
    # band, which the owner deleted that day; before that, "a" by the
    # syllable band, deleted 2026-09-28.)
    long_line = " ".join(["area"] * 33 + ["king"])
    rc, out, _ = run("tryline", draft, "1", long_line, "--seed=566", "--form=verse-chorus",
                     "--lines=12", expect_rc=3)
    row = _machine_result(out)
    check("a candidate that trades one defect for another is REJECTED at "
          "exit 3", rc == 3 and row.get("accepted") is False, out[-300:])
    check("...naming the new FLAGS that rejected it",
          {tuple(x) for x in (row.get("new_flags") or ())}
          >= {(1, "SLOTS_EXCEEDED")},
          str(row.get("new_flags")))
    check("...while still reporting what it DID fix — a rejection is not a "
          "verdict that nothing happened", len(row.get("fixed") or ()) > 0,
          str(row.get("fixed")))
    check("...and the new NOTE is carried separately, never summed into the "
          "flags that rejected (doctrine 79)",
          len(row.get("new_notes") or ()) > 0 and
          not ({tuple(x) for x in (row.get("new_notes") or ())}
               & {tuple(x) for x in (row.get("new_flags") or ())}),
          str(row.get("new_notes")))

    # (d) THE REFUSALS — a question about a line that does not exist is not a
    #     rejected candidate (doctrine 20), so it refuses rather than says no.
    # ~~"some line"~~ (typed, 2026-12-08): a drawn line; each refusal below
    # comes before any line is read.
    rc, out, _ = run("tryline", draft, "99", _five[4],
                     "--seed=566", "--form=verse-chorus", "--lines=12", expect_rc=2)
    check("a line number outside the draft REFUSES at 2, never 'rejected'",
          rc == 2 and "REFUSED" in out, out[-200:])
    rc, out, _ = run("tryline", draft, "notanumber", _five[4],
                     "--seed=566", "--form=verse-chorus", "--lines=12", expect_rc=2)
    check("a non-numeric line number REFUSES by name", rc == 2, out[-200:])
    rc, out, _ = run("tryline", draft, "3", "  ",
                     "--seed=566", "--form=verse-chorus", "--lines=12", expect_rc=2)
    check("an empty candidate REFUSES — it is not a revision", rc == 2,
          out[-200:])

    # (e) PAST THE LOOP'S FIRST ACCEPTED ANSWER (`MISSING.md` M-303). The
    #     loop's current draft lives in the deferred state and in no file —
    #     `finish` never writes the draft back and the ledger refuses a
    #     hand-edit of it — so a pre-flight that reads only the file is a
    #     round-one instrument. Measured on the first song written through
    #     the verb: L5 ACCEPTED, applied by hand, and the next question
    #     REFUSED as an unbriefed revision. `--propose=defer:PATH` asks
    #     against the state's current draft instead, and the parity claim
    #     is checked here the only way it can be: the verdict the verb
    #     gives BEFORE an answer is folded is the verdict the loop records
    #     when it folds it.
    #     THE BATCH MOVED under `MISSING.md` M-305 (~~[3, 5, 8]~~ [3, 5, 7]).
    #     The brief now reads the grade's incident verdict for BOTH endpoints
    #     of a violated pair, where before a pair finding was reported only
    #     on its later endpoint. So L7 — the earlier endpoint of the violated
    #     pair (7, 8) — now carries group C [7, 8] as VIOLATED (beside D and
    #     F) and wins the batch's independence walk over L8, which used to
    #     stand in the batch only because the (7, 8) finding sat on it alone.
    #     Every value below is re-measured on that trajectory; none is loosened.
    # THE RELATION IS DECLARED (2026-09-23, N-relation model). The planner
    # no longer DRAWS a relation per group (seed 7 used to draw perfect /
    # interlaced / internal rhyme, pantun, light, family), so under the
    # default every group here is satisfied by some schema or REFUSED as
    # undecided, and the loop's only open question is L3's return (a single
    # `propose`, measured). Declaring `--relation=RHYME` on every call
    # restores violated groups on L5 and L7, which is what this parity
    # check needs: the batch below is re-measured under it, not assumed.
    # ~~REL = "--relation=RHYME"~~ (2026-12-07): a plan takes no whole-song
    # rhyme kind (owner's ruling, "Remove the setting"). Each of the plan's
    # groups is set to perfect rhyme through the per-group choice the
    # website offers (`--group-types`), which leaves the fixture's groups
    # violated, as the declared kind did.
    from quality import relations as _RL60
    _perfect = list(_RL60.REGISTRY).index("perfect rhyme")
    REL = "--group-types=" + json.dumps(
        [{"group": g + 1, "type": _perfect}
         for g in range(len(_p566.get("relations") or {}))])
    R = max(klass)
    st = os.path.join(tmpd, "state.json")
    rc, out, _ = run("finish", draft, "--seed=566", "--form=verse-chorus", "--lines=12", REL,
                     f"--propose=defer:{st}", expect_rc=4)
    with _io.open(st, encoding="utf-8") as fh:
        stj = json.load(fh)
    pend = stj.get("pending") or {}
    members = [int(r["line"]) for r in
               (pend.get("record") or {}).get("records") or ()]
    # RE-MEASURED 2026-09-28: the 31-line cap and the 12-beat line ceiling
    # are deleted (owner ruling), so seed 7 at 12 lines draws 99-beat lines
    # and a denser web. The batch is ~~[3, 5, 7]~~ [3, 5]: L7's groups no
    # longer leave it independent of the others, so the M-305 member it
    # carried is not reproduced by this fixture and its parity checks go.
    # RE-MEASURED 2026-10-04: the plan ties rhymes only at line ends now
    # (4,5;6,7,10,11;8,9 — owner's ruling), so L9's 'stone' no longer stands
    # with L8's 'about' and joins the batch: ~~[3, 5]~~ [3, 5, 9].
    # RE-MEASURED 2026-10-21: the beat count is drawn under the owner's
    # equal-weight default (`plan.beats_weights`), so seed 7 at 12 lines
    # draws 11-beat lines in 11/64 (~~99~~) with the same sections, and the
    # ends tie 4,5;6,8,9 under the declared relation: L9 stands with L6 and
    # L8 and leaves the batch, ~~[3, 5, 9]~~ [3, 5].
    # RE-MEASURED 2026-10-27 (D6 on #519): a note no longer makes a group
    # violated, so L8 is independent of L3 and L5 again and joins the batch:
    # ~~[3, 5]~~ [3, 5, 8].
    # RE-MEASURED 2026-11-13 on seed 566 (above): the ends tie 4,5;6,8,11;9,10
    # under the declared relation, and L10 stands independent of the other
    # three, so it joins the batch: ~~[3, 5, 8]~~ [3, 5, 8, 10].
    # RE-MEASURED 2026-12-07: ~~[3, 5, 8, 10]~~ [6, 10]. Seed 566 re-deals
    # (above): one group, 5,6 ('tight' / 'wrote'), set to perfect rhyme,
    # and the return 3,10. The batch holds the group's later line and the
    # return's copy R, read off the plan.
    # THE ANSWER FOR THE GROUP IS FIXED, NOT DRAWN, as before (review of
    # 2026-11-27): ~~'Stay by the door until the ballet'~~ answered L5 of
    # the old plan. Measured on this plan for L6: 'write' and 'white' are
    # each MODAL_RHYME against 'tight'; 'spite' draws neither ban and the
    # line is ACCEPTED.
    G, G_LINE = 6, "say what the river wrote in spite"
    check("the loop suspends on the fixture with a batch open: the group's "
          "L6 and the return's copy",
          rc == 4 and pend.get("kind") == "propose_batch"
          and sorted(members) == sorted({G, R}),
          f"{rc} {pend.get('kind')} {members} (copy L{R})")
    # while nothing has moved, the state and the file are the same draft.
    rc, out, _ = run("tryline", draft, str(G), G_LINE,
                     "--seed=566", "--form=verse-chorus", "--lines=12", REL, f"--propose=defer:{st}",
                     expect_rc=0)
    row = _machine_result(out)
    check("asked through the state, the verb says WHICH draft it read and "
          "that nothing has moved yet",
          rc == 0 and row.get("against") == "state"
          and row.get("moved_since_handed_in") == []
          and row.get("open_question") == members
          and "AGAINST: the loop's CURRENT draft" in out
          and ("OPEN   : the loop's open question is "
               + ", ".join(f"L{m}" for m in members)) in out,
          out[-600:])
    g_before = bool(row.get("accepted"))
    rc, out, _ = run("tryline", draft, "3", "nothing here is very still",
                     "--seed=566", "--form=verse-chorus", "--lines=12", REL, "--propose=stub",
                     expect_rc=2)
    check("a proposer spelling on tryline REFUSES — defer:PATH is the one "
          "value it takes", rc == 2 and "defer:PATH" in out, out[-300:])
    other = os.path.join(tmpd, "d12_other.txt")
    with _io.open(draft, encoding="utf-8") as fh:
        ol = fh.read().splitlines()
    ol[0] = _five[0]  # ~~"the water holds the night"~~ (typed, 2026-12-08)
    _io.open(other, "w", encoding="utf-8").write("\n".join(ol) + "\n")
    rc, out, _ = run("tryline", other, "3", "nothing here is very still",
                     "--seed=566", "--form=verse-chorus", "--lines=12", REL, f"--propose=defer:{st}",
                     expect_rc=2)
    check("a state started on a DIFFERENT handed-in draft REFUSES by name",
          rc == 2 and "DIFFERENT handed-in draft" in out, out[-300:])
    rc, out, _ = run("tryline", draft, "3", "nothing here is very still",
                     "--seed=566", "--form=verse-chorus", "--lines=12", REL,
                     f"--propose=defer:{os.path.join(tmpd, 'nope.json')}",
                     expect_rc=2)
    check("a state that does not exist REFUSES — nothing has been briefed",
          rc == 2 and "nothing has been briefed" in out, out[-300:])
    # ANSWER THE BATCH with lines the verb accepted, and let the loop fold
    # ~~"L8: A shore as old as the vein"~~ — L8 is no longer in the batch
    # since M-305; the third row answers L7 with the candidate accepted above
    # L9 joined the batch 2026-10-04; its answer is REJECTED (measured), so
    # the fold below is unchanged: L3 and L5 accepted, L2 riding with L3.
    # ~~"L9: carry the cold stones out"~~ — L9 left the batch 2026-10-21
    # (above), so its row goes; the fold is unchanged (measured).
    # L8 joined the batch 2026-10-27; it is answered with its own line,
    # which verify rejects as fixing nothing, so the fold is L3 and L5.
    # L10 joined the batch 2026-11-13 (seed 566, above); it too is answered
    # with its own line, and the fold is unchanged (measured): L3 and L5
    # accepted, L8 rejected as fixing nothing and asked again.
    # 2026-12-07: L6 is answered with the line asked about above, and the
    # return's copy with (c)'s rejected candidate, a line too long for its
    # slot, so the fold rejects it and leaves it open: answering both well
    # finishes the song, and the checks below need an open question. Its
    # own line would not do: the mirror copies any answer onto the whole
    # class, which fixes the return (measured). The mirror's fix is folded
    # last, below.
    stj["pending"]["answer"] = "\n".join(
        f"L{m}: " + (G_LINE if m == G else long_line) for m in members)
    with _io.open(st, "w", encoding="utf-8") as fh:
        json.dump(stj, fh)
    rc, out, _ = run("finish", draft, "--seed=566", "--form=verse-chorus", "--lines=12", REL,
                     f"--propose=defer:{st}", expect_rc=4)
    with _io.open(st, encoding="utf-8") as fh:
        stj = json.load(fh)
    moved = [i + 1 for i, (a, b) in enumerate(zip(stj["input_draft"],
                                                  stj["accepted_lines"]))
             if a != b]
    verdicts = {int(o["line"]): bool(o["accepted"])
                for o in stj.get("outcomes") or ()}
    # measured: moved=[2, 3, 5] (L2 rides with L3 as its return class),
    # verdicts {3: True, 5: True}
    # ~~moved == [2, 3, 5]~~ (2026-12-07): L6 moved; the copy stays open.
    check("the loop folded the answers and moved past the file",
          rc == 4 and moved == [G] and verdicts.get(R) is False,
          f"{rc} moved={moved} verdicts={verdicts}")
    check("PARITY: the verb's verdict before the fold is the loop's verdict "
          "at the fold (L6)", verdicts.get(G) is g_before is True,
          f"{verdicts} vs tryline {g_before}")
    # NOW the file is a draft the loop no longer holds
    # ~~"carry the cold light"~~ (typed, 2026-12-08): a drawn line every word
    # of which the dictionary reads, asked about L9 below.
    _l9 = CL.lines(1, "test_verbs/§60 L9 candidate", where=CL.filter_from(
        words="3-8", plain=True, is_readable=True))[0]
    rc, out, _ = run("tryline", draft, "9", _l9,
                     "--seed=566", "--form=verse-chorus", "--lines=12", REL, expect_rc=2)
    check("asked against the FILE once the state has moved past it, the "
          "verb REFUSES and names the state to ask instead",
          rc == 2 and "past this file" in out and st in out, out[-400:])
    # ~~L9, "carry the cold light"~~ — RE-MEASURED 2026-10-21: L9 is a
    # member of the group the fold opens now (below), so the line asked
    # about here moves to L10, which the loop does not have open; that is
    # what the second check is about.
    # ~~L10~~ (2026-12-07): L10 is the open re-ask now, so the line asked
    # about here is L9, which the loop does not have open.
    rc, out, _ = run("tryline", draft, "9", _l9,
                     "--seed=566", "--form=verse-chorus", "--lines=12", REL, f"--propose=defer:{st}")
    row = _machine_result(out)
    check("asked through the state, it answers against the CURRENT draft "
          "and says which lines moved",
          rc in (0, 3) and row.get("against") == "state"
          and row.get("moved_since_handed_in") == moved, out[-500:])
    check("...and a line the loop does not have open is answered as a "
          "verdict, not an answer — said in so many words",
          9 not in (row.get("open_question") or [])
          and "NOT among them" in out,
          out[-500:])
    # a state whose pending brief and current draft disagree is refused
    bad = os.path.join(tmpd, "state_bad.json")
    bj = dict(stj)
    bj["accepted_lines"] = list(stj["accepted_lines"])
    # the open question is a GROUP on ~~[6, 7, 10, 11]~~ [6, 8, 9] — a group
    # record names its draft by its members' texts, so the tamper lands on a
    # member.
    # Re-measured 2026-09-28: after the fold the loop opens the group on
    # [6, 7, 10, 11] (`propose_group`), so the tamper on L6 is pinned here
    # rather than assumed.
    # Re-measured 2026-10-21: under the equal-weight beat draw the fold opens
    # the group on [6, 8, 9] (the 6,8,9 end tie above); L6 is still a member,
    # so the tamper is unchanged and its text is the one pinned.
    post = stj.get("pending") or {}
    # RE-MEASURED 2026-10-27 (D6 on #519): L8 joined the batch and was
    # answered with its own line, so after the fold the open question is
    # L8's re-ask (attempt 2), not the group; its record names the draft by
    # fingerprint, so the tamper on L6 below still moves it. superseded:
    # "the open question is the GROUP on [6, 8, 9]".
    # ~~L8's re-ask~~ (2026-12-07): the re-ask is of the copy, rejected.
    check(f"after the fold the open question is L{R}'s re-ask, keyed on the "
          "draft's fingerprint, which is what the tamper below relies on",
          post.get("kind") == "propose"
          and (post.get("record") or {}).get("line") == R
          and (post.get("record") or {}).get("attempt") == 1
          and len((post.get("record") or {}).get("draft") or "") == 12,
          f"{post.get('kind')} {(post.get('record') or {}).get('line')}")
    bj["accepted_lines"][5] = _five[3]  # ~~"a line nobody accepted"~~ (typed)
    with _io.open(bad, "w", encoding="utf-8") as fh:
        json.dump(bj, fh)
    rc, out, _ = run("tryline", draft, "9", _l9,
                     "--seed=566", "--form=verse-chorus", "--lines=12", REL, f"--propose=defer:{bad}",
                     expect_rc=2)
    check("a state whose open brief was asked on a different draft than "
          "it now holds REFUSES rather than reads a verdict off it",
          rc == 2 and "open question was asked on draft" in out, out[-300:])
    # THE MIRROR AT THE FOLD (2026-12-07; it was the batch's L3 before).
    # The open re-ask is the return's copy; the verb asked through the state
    # and the loop folding the same answer agree, and the fold moves the
    # whole return class.
    rc, out, _ = run("tryline", draft, str(R), "nothing here is very still",
                     "--seed=566", "--form=verse-chorus", "--lines=12", REL,
                     f"--propose=defer:{st}", expect_rc=0)
    r_before = bool(_machine_result(out).get("accepted"))
    with _io.open(st, encoding="utf-8") as fh:
        stj = json.load(fh)
    stj["pending"]["answer"] = "nothing here is very still"
    with _io.open(st, "w", encoding="utf-8") as fh:
        json.dump(stj, fh)
    rc, out, _ = run("finish", draft, "--seed=566", "--form=verse-chorus", "--lines=12", REL,
                     f"--propose=defer:{st}")
    with _io.open(st, encoding="utf-8") as fh:
        stj = json.load(fh)
    moved = [i + 1 for i, (a, b) in enumerate(zip(stj["input_draft"],
                                                  stj["accepted_lines"]))
             if a != b]
    verdicts = {int(o["line"]): bool(o["accepted"])
                for o in stj.get("outcomes") or ()}
    check(f"...and for L{R}, whose fix only the return mirror earns: the "
          "verb's verdict before the fold is the loop's at the fold, and the "
          "fold moves the whole class",
          verdicts.get(R) is r_before is True
          and moved == sorted(set(klass) | {G}),
          f"rc={rc} moved={moved} {verdicts} vs tryline {r_before}")


def test_a_proposer_that_cannot_reach_its_writer_refuses_by_name():
    """59. THE `call:` SEAM'S ONE DECLARED FAILURE IS A REFUSED, NOT A
    TRACEBACK (`MISSING.md` M-254).

    A `call:` proposer whose far side cannot be reached at all — no
    credential, no model, transport exhausted — raises
    `quality.propose.ProposerUnavailable`, and the verb turns it into
    `REFUSED — the declared proposer could not answer: …` at exit 2 naming
    the seam. Before this clause the only shape was Python's exit 1 and a
    traceback, which the connector reports as "subprocess failure" with no
    reason. A module written here, on PYTHONPATH, stands in for the kitchen.
    """
    print("\n59. a `call:` proposer that cannot reach its writer REFUSES at "
          "exit 2, naming the seam (M-254)")
    import tempfile
    import subprocess
    tmpd = tempfile.mkdtemp()
    with open(os.path.join(tmpd, "zz_unreachable.py"), "w", encoding="utf-8") as f:
        f.write("from quality.propose import ProposerUnavailable\n"
                "def make():\n"
                "    def call(prompt):\n"
                "        raise ProposerUnavailable('no writer behind this seam (planted)')\n"
                "    return call\n")
    declined_calls = os.path.join(tmpd, "declined-calls.txt")
    with open(os.path.join(tmpd, "zz_declines.py"), "w", encoding="utf-8") as f:
        f.write("def make():\n"
                "    def call(prompt):\n"
                f"        with open({declined_calls!r}, 'a', encoding='utf-8') as seen:\n"
                "            seen.write('called\\n')\n"
                "        return ''\n"
                "    return call\n")
    draft = os.path.join(tmpd, "draft.txt")
    # The pins below were measured on seed 2003's verse-chorus plan; the
    # CLI has no default form of its own since #671, so it is declared.
    rc0, plan, _ = run("plan", "--seed=2003", "--form=verse-chorus", "--lines=12")
    n = int(re.search(r"seed=2003 -> (\d+) line", plan).group(1))
    # DRAWN (2026-12-08, "seeds, not typed lines"): ~~"the lantern swung and
    # lit the stony road" ... "the map was torn along the river bend"~~
    # (fourteen typed lines) are now sung lines whose every word and end key
    # the dictionary reads, so every mandated pair is judged. The one word
    # the typed L6 held that no dictionary read (~~hummed~~) is a drawn
    # non-word, set inside L6 where no group binds, so the meter alone
    # refuses it.
    from quality import corpus_lines as CL
    pool = [" ".join(CL.words_of(l)) for l in CL.lines(
        14, "test_verbs/§59 draft", where=CL.filter_from(
            words="5-9", plain=True, is_readable=True, keyed=True))]
    _l6 = pool[5].split()
    _l6[2] = CL.nonword("test_verbs/§59 unread word")
    pool[5] = " ".join(_l6)
    with open(draft, "w", encoding="utf-8") as f:
        f.write("\n".join(pool[:n]) + "\n")
    env = dict(os.environ, PYTHONPATH=tmpd + os.pathsep + os.environ.get("PYTHONPATH", ""))
    budget = ["--max-rounds=1", "--attempts=1", "--backtrack=1"]
    try:
        r = subprocess.run([sys.executable, "lyric_harness.py", "finish", draft,
                            "--seed=2003", "--form=verse-chorus", f"--lines={n}",
                            "--propose=call:zz_unreachable:make", *budget],
                           capture_output=True, text=True, env=env, timeout=CLI_TIMEOUT_SECONDS)
        check("an unreachable writer is REFUSED at exit 2, naming the seam and "
              "the planted reason — never Python's exit 1",
              r.returncode == 2 and "REFUSED" in r.stdout
              and "declared proposer could not answer" in r.stdout
              and "planted" in r.stdout and "Traceback" not in r.stderr,
              f"rc={r.returncode} {(r.stdout.strip().splitlines() or [''])[-1][:120]}")
        check("...and the refusal says the draft was NOT decided — no verdict "
              "stands, the same command answers once the far side is reachable",
              "no verdict stands" in r.stdout
              and _machine_result(r.stdout).get("status") == "refused"
              and not re.search(r"^\s*\[FINISHED\b", r.stdout, re.M),
              [l for l in r.stdout.splitlines() if "verdict" in l][:1])
        r2 = subprocess.run([sys.executable, "lyric_harness.py", "finish", draft,
                             "--seed=2003", "--form=verse-chorus", f"--lines={n}",
                             "--propose=call:zz_declines:make", *budget],
                            capture_output=True, text=True, env=env, timeout=CLI_TIMEOUT_SECONDS)
        completed = _machine_result(r2.stdout)
        calls = (open(declined_calls, encoding="utf-8").read().splitlines()
                 if os.path.exists(declined_calls) else [])
        check("CONTROL: the writer actually receives requests and DECLINES; "
              "the loop finishes at its round limit without a transport refusal",
              bool(calls) and set(calls) == {"called"}
              and r2.returncode == 3 and completed.get("status") == "finished"
              and completed.get("stop_reason") == "ROUND_LIMIT"
              and re.search(r"^\s*\[FINISHED\b", r2.stdout, re.M)
              and "could not answer" not in r2.stdout,
              f"rc={r2.returncode}; actual declined calls={len(calls)}")
        coverage = completed.get("coverage", {})
        check("a completed declined run preserves every accepted line and "
              "reports its actual unjudged obligations without certifying the song",
              completed.get("final_draft") == pool[:n]
              and coverage.get("certified") is False
              and bool(coverage.get("refused_obligations"))
              # REPINNED 2026-09-28, MEASURED by this run: ~~9 mandated,
              # 2/7~~ -> 10 mandated, 3/7. The 12-beat line ceiling and the
              # syllable band are deleted (owner ruling), so seed 2003 at 12
              # lines draws longer lines and a different web; the claim —
              # the declined run is not certified and names its refusals —
              # is unchanged.
              # REPINNED 2026-10-04, MEASURED: ~~10~~ -> 4 mandated, 4/0. The
              # plan ties rhymes only at line ends now (2,3;4,5;8,9;10,11 —
              # owner's ruling); the two meter refusals still stand.
              # REPINNED 2026-11-13, MEASURED by this run: ~~4 mandated,
              # 4/0~~ -> 5 mandated, 5/0. The planner draws from all 22
              # section functions (`refrain` and `burden` are ordinary
              # sections, owner ruling), so seed 2003 at 12 lines re-deals
              # (intro-verse-chorus-chorus-postchorus-coda, ends tied
              # 3,4;8,11 and heads 9,10,12). The claim is unchanged: the
              # declined run is not certified and names its one refusal.
              # REPINNED 2026-12-07, MEASURED by this run: ~~5 mandated,
              # 5/0~~ -> 3 mandated, 3/0. The plan of seed 2003 re-deals
              # (no whole-song rhyme kind and no four-line stanza size,
              # owner's rulings). The count is the plan's, not the claim's,
              # so the check now reads it off the run: some pair is
              # mandated and every mandated pair is judged.
              and (coverage.get("pairs_mandated") or 0) > 0
              # REPINNED 2026-09-22 (N-relation model), MEASURED by this
              # run: ~~3/6~~ -> 2/7. The reading-consensus check is
              # membership over the pair's relation SET now, so one more
              # pair whose endpoint readings disagree on a relation is
              # refused rather than judged (the battery moved 28 -> 39 the
              # same way).
              # REPINNED 2026-10-01, THE ANY-READING RULE (CLAUDE.md
              # standing rule 5), MEASURED by this run: ~~3/7~~ -> 10/0.
              # Every mandated pair is judged now (a pair holds if one whole
              # reading of its words holds it), and the deleted prominence
              # band takes `prominence:L2` with it. The song still cannot
              # certify: the meter layer's two refusals, present before the
              # ruling too, are what stand. superseded: judged 3, refused 7
              # (rhyme:2:3:0/1, 8:9:4/5/6, 10:11:7/9) plus prominence:L2.
              and coverage.get("pairs_judged") == coverage.get("pairs_mandated")
              and coverage.get("pairs_refused") == 0
              # REPINNED 2026-10-04, THE ANY-READING RULE reaches the meter,
              # MEASURED by this run: L2's `every` is judged on one whole
              # reading; L6's `hummed`, which no dictionary reads, still
              # refuses, so the song still cannot certify.
              # ~~["meter:COUNT_IS_A_LOWER_BOUND:L2", ...:L6]~~
              and coverage.get("refused_obligations")
              == ["meter:COUNT_IS_A_LOWER_BOUND:L6"],
              f"final lines={len(completed.get('final_draft', []))}; "
              f"judged/refused={coverage.get('pairs_judged')}/"
              f"{coverage.get('pairs_refused')}")
    finally:
        import shutil
        shutil.rmtree(tmpd, ignore_errors=True)


def test_group_types_land_on_the_group_the_page_meant():
    """`--group-types` on a pasted song numbers the groups AS SENT (3PO,
    #519). The website numbers each link by its place in the `groups` it
    sends (`lyDeclarationsOf`), duplicates included, and the mandate
    collapses a repeated untyped group. A type keyed by a label computed
    after that collapse was refused, or landed on the next surviving group.
    Each type now rides its own group before the collapse, so two links
    with the same members keep a type each, and a type for a group past
    the ones sent is refused by name."""
    print("\n61. `--group-types` lands on the group the page sent")
    import tempfile
    from quality import relations as _RL
    names = list(_RL.REGISTRY)
    perfect, anaphora = names.index("perfect rhyme"), names.index("anaphora")
    d = tempfile.mkdtemp()

    def grade(lines, groups, types):
        path = os.path.join(d, "draft.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        rc, out, _ = run("brief", path, f"--groups={groups}",
                         f"--group-types={json.dumps(types)}")
        return rc, out, _machine_result(out)

    def flags(result):
        return sorted((f.get("code"), f.get("line"))
                      for f in result.get("findings", [])
                      if f.get("code") == "SCHEME_VIOLATION")

    try:
        # A duplicate BEFORE the typed group: group 3 is lines 3 and 4 as
        # sent. The words at 5 and 6 stand in assonance and not in perfect
        # rhyme, so a type that slid onto them would charge them.
        # DRAWN (2026-12-08, "seeds, not typed lines"): ~~"we walked along
        # the road all day" / "and sang the songs along the way" / "a
        # sleeping cat" / "beneath a hat" / "he wore a cap" / "the news was
        # bad"~~ (typed) are now sung lines, as their words: two rhyme pairs
        # opening on different words, and an assonance pair whose ends do
        # not rhyme.
        from quality import corpus_lines as CL
        _plain = CL.filter_from(words="3-8", plain=True, is_readable=True)
        _bare = lambda l: " ".join(CL.words_of(l))  # noqa: E731
        (_r1, _r2), (_r3, _r4) = [
            (_bare(a), _bare(b)) for a, b in CL.draw_pairs(
                2, "test_verbs/§61 rhyme pairs", "rhyme", where=_plain)]
        _s5, _s6 = next(
            (_bare(a), _bare(b)) for a, b in CL.draw_pairs(
                20, "test_verbs/§61 assonance", "assonance", where=_plain)
            if CL.end_key(a, "rhyme") != CL.end_key(b, "rhyme"))
        assert _r1.split()[0] != _r2.split()[0], \
            f"PREMISE: the rhyme pair opens on one word: {_r1!r} / {_r2!r}"
        song = [_r1, _r2, _r3, _r4, _s5, _s6]
        rc, out, res = grade(song, "1,2;1,2;3,4;5,6",
                             [{"group": 3, "type": perfect}])
        check("a type for the group after a duplicate is judged on that "
              "group, not refused and not moved onto the next one",
              rc in (0, 3) and res.get("status") == "graded"
              and not flags(res)
              and "judged under 'schema:perfect rhyme'" in out,
              f"rc {rc} {res.get('refusal') or flags(res)}")
        # Two links with the same members, each with its own type.
        # ~~"we sang the songs along the way"~~ (typed): L2 opening on L1's
        # first word, as the typed twin did.
        twin = [_r1, " ".join(_r1.split()[:1] + _r2.split()[1:])]
        rc2, out2, res2 = grade(twin, "1,2;1,2",
                                [{"group": 1, "type": perfect},
                                 {"group": 2, "type": anaphora}])
        rc3, _, res3 = grade([twin[0], _r2],
                             "1,2;1,2", [{"group": 1, "type": perfect},
                                         {"group": 2, "type": anaphora}])
        check("...two links with the same members keep a type each: both "
              "hold, and the second fails alone when its own type fails",
              res2.get("status") == "graded" and not flags(res2)
              and res3.get("status") == "graded" and len(flags(res3)) >= 1
              and "'schema:anaphora'" in out2,
              f"{res2.get('refusal') or flags(res2)} / "
              f"{res3.get('refusal') or flags(res3)}")
        rc4, out4, _ = grade(twin, "1,2;1,2", [{"group": 3, "type": perfect}])
        check("...and a type for a group past the ones sent is refused, "
              "naming the group and how many were sent",
              rc4 == 2 and "group 3" in out4 and "2 group(s)" in out4,
              out4[-300:])
        # 3PO's reproduction (#519 6470833052): the type meant for the
        # second `1,2` stays on it and does not move onto `3,4`.
        # ~~"never say the word aloud" / "never leave the room" / "the cat" /
        # "the hat"~~ (typed): the twin and the second rhyme pair.
        heads = twin + [_r3, _r4]
        _, _, res5 = grade(heads, "1,2;1,2;3,4",
                           [{"group": 2, "type": anaphora}])
        m5 = (res5.get("schema_instance_evidence", {}).get("identity", {})
              .get("declarations", {}).get("mandate", {}))
        check("...a type for a repeated group's second occurrence stays on "
              "that occurrence: three groups, the type on the second",
              m5.get("groups") == [[1, 2], [1, 2], [3, 4]]
              and m5.get("relations") == ["", "schema:anaphora", ""],
              str((res5.get("refusal"), m5.get("groups"),
                   m5.get("relations"))))
        # A type and a `--relations=` entry on one group are refused alike
        # whether the group is spelled by its letter or its number.
        refusals = []
        for key in ("A", "1"):
            path = os.path.join(d, "draft.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(heads) + "\n")
            rc6, out6, _ = run("brief", path, "--groups=1,2;3,4",
                               f"--relations={key}:schema:perfect rhyme",
                               "--group-types="
                               + json.dumps([{"group": 1, "type": anaphora}]))
            refusals.append((rc6, _machine_result(out6).get("refusal")))
        check("...and a type beside a --relations= entry for the same group "
              "refuses the same way under its letter and its number",
              all(rc == 2 for rc, _ in refusals)
              and refusals[0][1] == refusals[1][1]
              and "stated twice" in (refusals[0][1] or ""),
              str(refusals)[:300])
        # 3PO's reproduction (#519 6471846289): a typed group on one line,
        # beside a valid group, was dropped as free and took its type with
        # it, grading exit 0. It is refused by name, whether the one line is
        # written once or twice.
        lone = []
        for groups in ("1;2,3", "1,1;2,3"):
            rc7, out7, res7 = grade(heads[:3], groups,
                                    [{"group": 1, "type": anaphora}])
            lone.append((groups, rc7, res7.get("refusal") or ""))
        check("...and a type on a group that names fewer than two lines is "
              "refused by name, not dropped with the group",
              all(rc == 2 and "group 1" in why
                  and "fewer than two lines" in why for _, rc, why in lone),
              str(lone)[:400])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_no_script_entrance_grades_typed_lines():
    """No module's script entrance runs a draft typed into the program.

    The owner ruled on 2026-12-01 that no typed writing, human- or
    AI-written, belongs in the engine. The `demo` verb went with that
    ruling (section 7's roster no longer lists it). Five modules also ran
    four typed lines through themselves when started as a script with no
    file: `floor.py`, `revise.py`, `features.py`, `within_item.py` and
    `figures.py`. This reads every non-test module's `__main__` block and
    fails on a list or tuple that holds two or more strings of three or
    more words, which is the shape each of those drafts had. A printed
    message is a single string in a call, so it is not that shape.
    """
    print("\n63. no script entrance grades lines typed into the program "
          "(the owner's ruling, 2026-12-01)")
    files = sorted(glob.glob(os.path.join(ROOT, "*.py"))
                   + glob.glob(os.path.join(HERE, "*.py"))
                   + glob.glob(os.path.join(HERE, "*", "*.py"))
                   + glob.glob(os.path.join(ROOT, "map", "*.py")))
    found, read = [], 0
    for path in files:
        if os.path.basename(path).startswith("test_"):
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                tree = ast.parse(fh.read())
        except SyntaxError:
            continue
        read += 1
        for node in tree.body:
            if not (isinstance(node, ast.If)
                    and isinstance(node.test, ast.Compare)
                    and isinstance(node.test.left, ast.Name)
                    and node.test.left.id == "__name__"):
                continue
            for sub in ast.walk(node):
                if not isinstance(sub, (ast.List, ast.Tuple)):
                    continue
                lines = [e.value for e in sub.elts
                         if isinstance(e, ast.Constant)
                         and isinstance(e.value, str)
                         and len(e.value.split()) >= 3]
                if len(lines) >= 2:
                    found.append(f"{os.path.relpath(path, ROOT)}:{sub.lineno}")
    check("the sweep read the harness's modules", read > 100, f"read {read}")
    check("no `__main__` block holds a typed draft", not found,
          f"typed drafts at: {found or 'none'}")


if __name__ == "__main__":
    # Rebalance the existing eight residue partitions when section costs
    # shift. The hosted profiles from runs 47443735458 and 47437304748 put
    # several of the slowest sections together in shards 3 and 6. Four
    # exchanges reduce the largest sum of observed section costs from 611s
    # to 426s, before runner admission and setup. Every section remains here.
    _SECTIONS = (
        test_the_comparator_and_the_meter_flags_reach_the_graders,
        test_what_the_command_line_prints_is_what_it_means,
        test_the_seed_sweep_is_reachable_from_the_command_line,
        test_both_meter_coordinates_are_disclosed_and_collisions_are_typed,
        test_a_refused_window_says_what_its_reasons_allow,
        test_no_script_entrance_grades_typed_lines,
        test_blueprint_mismatch_refuses_on_every_verb,
        test_propose_selects_who_writes_the_line,
        test_the_title_a_lyric_declares_reaches_the_check_or_refuses,
        test_finish_is_the_one_door_from_draft_to_rendered_song,
        test_the_report_rolls_up_without_dropping_anything,
        test_finish_exits_3_on_a_whole_draft_flag_alone,
        test_a_near_miss_flag_refuses_on_the_reviser_verbs,
        test_every_verb_runs,
        test_both_mandate_spellings_are_read,
        test_song_does_not_invent_a_structure_defect_on_a_repeated_name,
        test_the_loop_pursues_a_note_it_can_brief,
        test_the_named_pair_disclosure_survives_the_module_boundary,
        test_a_missing_staged_resource_refuses_instead_of_crashing,
        test_the_loop_suspends_instead_of_guessing,
        test_the_batch_door_asks_independent_lines_together,
        test_every_workflow_file_is_parseable_yaml,
        test_the_candidate_field_says_which_ordering_it_is,
        test_a_file_the_harness_cannot_read_refuses_on_every_verb,
        test_fallback_reaches_every_verb_ahead_of_the_verb_name,
        test_the_structures_spelling_reaches_the_verbs,
        test_every_report_names_the_draft_it_read,
        test_the_loop_verbs_exit_on_what_stands_at_the_stop,
        test_every_verb_reads_its_own_arguments,
        test_no_flag_silently_changes_a_measurement,
        test_a_song_wide_relation_may_not_stand_beside_a_structure,
        test_a_row_name_with_a_comma_is_still_reachable,
        test_the_pasted_song_has_the_same_door_as_a_planned_one,
        test_the_ban_is_unskippable_at_the_grading_verb_too,
        test_the_last_two_traceback_shapes_refuse,
        test_candidates_refuses_an_unreadable_query,
        test_qafiya_reads_a_file_the_way_every_other_verb_does,
        test_every_flag_value_refuses_in_one_shape,
        test_the_four_blueprint_verbs_cannot_answer_differently,
        test_fill_reads_a_draft_the_way_every_other_verb_does,
        test_fit_answers_whether_the_words_fit_the_bars,
        test_the_map_is_not_stale,
        test_the_cynghanedd_verb_reaches_caesura_and_marks,
        test_function_is_not_section_name,
        test_relations_prints_the_search_burden_it_promises,
        test_fit_refuses_the_undeclared_subdivision,
        test_the_profile_lookup_raises_at_the_library_too,
        test_the_fifteen_original_verbs_are_untouched,
        test_the_plan_report_discloses_density_and_audibility,
        test_refrain_writes_the_villanelle,
        test_readability_prints_what_the_fallback_invented,
        test_no_broad_exception_handler_hides_a_call,
        test_song_exits_on_a_flag,
        test_the_collision_cut_is_one_constant_and_cannot_drift,
        test_every_test_file_is_accounted_for_by_ci,
        test_brief_prints_the_group_backtrack_pointer,
        test_a_slotted_pair_is_rendered_on_its_own_spans,
        test_the_group_verdict_is_on_the_state_and_quoted_next_round,
        test_types_can_declare_its_position_and_names_the_missing_axis,
        test_density_declares_its_line_window,
        test_a_proposer_that_cannot_reach_its_writer_refuses_by_name,
        test_tryline_is_the_loops_own_acceptance_decision,
        test_group_types_land_on_the_group_the_page_meant,
        test_brief_refuses_instead_of_tracebacking,
    )
    # SHARDING (2026-08-18) AND THE PER-SECTION PROFILE (2026-09-01) LIVED
    # INLINE HERE and are ONE idiom in `quality/shard.py` since 2026-09-05
    # (M-244), so `test_plan`, `test_revise`, `test_loop` and
    # `test_capacity` deal and time their sections the same way rather than
    # each growing a spelling of its own (doctrine 1). The contract is
    # unchanged: `TEST_VERBS_SHARD=k/n` runs the sections whose index ≡ k-1
    # (mod n), every section runs EXACTLY ONCE across a full k=1..n matrix
    # by the arithmetic of residue classes, unset runs everything
    # byte-identical to an undealt file, and every run prints each
    # section's cost slowest-first — the top line is the floor no shard
    # count beats.
    from quality.shard import run_sections
    sys.exit(run_sections(_SECTIONS, "TEST_VERBS_SHARD", FAILURES,
                          footer="every shipped capability has a verb, and "
                                 "the map says so"))
