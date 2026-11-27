#!/usr/bin/env python3
"""REGRESSION TESTS for `quality/verify_entries.py`'s prose scope.

    python3 quality/test_verify_entries.py

WHY THIS FILE EXISTS. `REPO_PATH_EXISTS` was a working instrument pointed at
two files. `MISSING.md` and `BACKLOG.md` were swept for stale paths and every
other document in the repo was swept by nothing, so a path could go stale in
CLAUDE.md and no check in the repository would say so. Widening the scope is
one line; keeping it honest is what these tests are for, and they hold three
separate things:

  1. THE SCOPE FIRES. A document naming a path that does not exist must
     produce a FALSE verdict. Without this the widening is unfalsifiable --
     `PROSE_DOCS` could be misspelled, `prose_entry` could drop every block,
     and a green run would prove nothing (doctrine 76).
  2. THE DISCLAIMER IS HONOURED. A document whose sentence says the path does
     not exist must PASS. A checker that failed a document for correctly
     recording a deletion would be punishing the most careful writing in the
     repo, which is the argument `PATH_ABSENT_PHRASES` already makes for
     the registers.
  3. THE WINDOW BINDS TO ITS OWN SUBJECT. An absence phrase belonging to a
     DIFFERENT path in the same sentence must not be borrowed. This is the
     live CLAUDE.md:958 defect that the widening exposed, and it is the one
     that decides whether the widened check is shippable at all.

They drive the SHIPPED reader and the SHIPPED shape -- `prose_entry` and
`shape_repo_path` -- never a copy of their logic. A test that re-implemented
the segmentation would go green against a reader that had stopped working,
which is the failure this whole layer exists to catch.
"""

from __future__ import annotations

import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import quality.verify_entries as VE  # noqa: E402
from quality import floor as FLOOR  # noqa: E402
from quality.verify_entries import (           # noqa: E402
    FALSE, PROSE_DOCS, PROSE_SCOPE, PROSE_SHAPES, REFUSED, ROOT, TRUE,
    prose_entry, prose_self_test, read_prose, shape_capacity_figure,
    shape_floor_threshold, shape_repo_path, sweep_prose,
)

#: A path that cannot exist, so the STALE tests can never expire the way a
#: control pinned to a real defect does. `POSITIVE_CONTROLS`' own HASATTR note
#: records that lesson: a probe aimed at a live gap goes dark the moment
#: somebody closes the gap, which is exactly when it was worth having.
GONE = "quality/no_such_file_anywhere.py"
LIVE = "quality/counters.py"

_FAILURES = []


def check(name, ok, detail=""):
    print("  [%s] %s%s" % ("ok  " if ok else "FAIL", name,
                           "" if ok else "   " + detail))
    if not ok:
        _FAILURES.append(name)


def verdicts(doc):
    """-> [Verdict] from the SHIPPED reader and the SHIPPED shape."""
    out = []
    for seg in prose_entry("PROBE.md", doc).segments:
        v = shape_repo_path(seg)
        if v is not None:
            out.append(v)
    return out


# ---------------------------------------------------------------------------
# 1. A backticked path that does not exist must FAIL
# ---------------------------------------------------------------------------


def test_stale_path_fails():
    print("\n1. a cited path that is not on disk must be FALSE")

    vs = verdicts("The loop is built by `%s`, which grades every draft.\n" % GONE)
    check("a stale path produces exactly one verdict", len(vs) == 1,
          "got %d" % len(vs))
    check("and that verdict is FALSE", bool(vs) and vs[0].status == FALSE,
          "got %s" % [v.status for v in vs])
    check("and it names the path it failed on",
          bool(vs) and GONE in vs[0].claim,
          "claim was %r" % (vs[0].claim if vs else None))

    # The same document with the path REPLACED by a live one must pass, so the
    # test cannot go green by the shape refusing to fire on either.
    vs = verdicts("The loop is built by `%s`, which grades every draft.\n" % LIVE)
    check("the same sentence with a live path is TRUE",
          len(vs) == 1 and vs[0].status == TRUE,
          "got %s" % [v.status for v in vs])


# ---------------------------------------------------------------------------
# 2. A sentence that disclaims the path must PASS
# ---------------------------------------------------------------------------


def test_disclaimed_path_passes():
    print("\n2. a cited path the sentence disclaims must be TRUE")

    for phrase in ("does not exist",
                   "is not in the repository",
                   "no longer exists",
                   "was deleted"):
        vs = verdicts("The rule was implemented in `%s`, which %s.\n"
                      % (GONE, phrase))
        check("disclaimed by %r" % phrase,
              len(vs) == 1 and vs[0].status == TRUE,
              "got %s" % [(v.status, v.measured[:60]) for v in vs])

    # The inverse direction is a bug too, and the register relies on it: a
    # sentence claiming a LIVE path is absent is itself a false claim.
    vs = verdicts("`%s` does not exist.\n" % LIVE)
    check("a live path asserted ABSENT is FALSE",
          len(vs) == 1 and vs[0].status == FALSE,
          "got %s" % [v.status for v in vs])


# ---------------------------------------------------------------------------
# 3. The absence phrase must bind to its own subject
# ---------------------------------------------------------------------------


def test_absence_phrase_binds_to_its_own_path():
    print("\n3. an absence phrase belonging to another subject is not borrowed")

    # CLAUDE.md:958, verbatim in shape. `verse.txt` carries no `/`, so PATH_RE
    # never sees it and the phrase it owns had no subject to attach to.
    doc = ("`quality/RESULTS_NULL_SHAPES.md`, `quality/NULL_AUDIT.md` §1.1, "
           "and METHOD § The sonnet battery for why `verse.txt` was deleted.\n")
    vs = verdicts(doc)
    check("the live CLAUDE.md:958 sentence is TRUE",
          len(vs) == 1 and vs[0].status == TRUE,
          "got %s" % [(v.status, v.measured[:90]) for v in vs])

    # And the phrase still binds when it is genuinely that path's own.
    vs = verdicts("`%s` was deleted.\n" % GONE)
    check("an unbroken phrase still binds to its path",
          len(vs) == 1 and vs[0].status == TRUE,
          "got %s" % [v.status for v in vs])

    # A second path AFTER the phrase must not inherit it either.
    vs = verdicts("`%s` does not exist, unlike `%s`.\n" % (GONE, LIVE))
    check("a later live path does not inherit the phrase",
          len(vs) == 1 and vs[0].status == TRUE,
          "got %s" % [(v.status, v.measured[:90]) for v in vs])


# ---------------------------------------------------------------------------
# 4. A struck run is the document's own correction, not a live claim
# ---------------------------------------------------------------------------


def test_struck_paths_are_not_claims():
    print("\n4. a path inside a `~~...~~` run is not reported")

    vs = verdicts("~~The loop is built by `%s`.~~ It is not, any more.\n" % GONE)
    check("a struck stale path produces no FALSE",
          not [v for v in vs if v.status == FALSE],
          "got %s" % [(v.status, v.claim) for v in vs])

    # `_unstrike` must not move any line: a shifted line number silently broke
    # the register's status join once already, and the prose reader keys its
    # report on the same numbers.
    doc = "line one\n\n~~struck\nacross\nlines~~\n\nA stale `%s`.\n" % GONE
    segs = prose_entry("PROBE.md", doc).segments
    hit = [s for s in segs if GONE in s.text]
    check("a multi-line struck run does not shift line numbers",
          len(hit) == 1 and hit[0].lineno == 7,
          "reported line %s, wanted 7" % ([s.lineno for s in hit] or None))


# ---------------------------------------------------------------------------
# 5. The scope itself: the declared documents, and only the declared shape
# ---------------------------------------------------------------------------


def test_scope_is_declared_and_readable():
    print("\n5. the declared scope")

    check("CLAUDE.md, README.md and quality/METHOD.md are all in scope",
          set(PROSE_DOCS) >= {"HANDBOOK.md", "README.md", "quality/METHOD.md"},
          "PROSE_DOCS is %s" % (PROSE_DOCS,))
    check("REPO_PATH_EXISTS is asked of exactly those three and no RESULTS "
          "document — it answers 29 FALSE over the wider set, and a gate that "
          "opens red is one people learn to skip",
          PROSE_SHAPES["REPO_PATH_EXISTS"] == PROSE_DOCS,
          "its scope is %s" % (PROSE_SHAPES["REPO_PATH_EXISTS"],))
    check("CAPACITY_FIGURE reaches PAST them to the document that actually "
          "quotes the figures — a per-shape scope, which is the rule the file "
          "states about itself",
          "quality/RESULTS_RHYME_CAPACITY.md"
          in PROSE_SHAPES["CAPACITY_FIGURE"],
          "its scope is %s" % (PROSE_SHAPES["CAPACITY_FIGURE"],))
    check("FLOOR_THRESHOLD likewise reaches the document that restates the "
          "shipped profile",
          "quality/RESULTS_SONG_FLOOR.md" in PROSE_SHAPES["FLOOR_THRESHOLD"],
          "its scope is %s" % (PROSE_SHAPES["FLOOR_THRESHOLD"],))
    check("PROSE_SCOPE is DERIVED from the per-shape scopes, so a scope added "
          "above cannot leave a document unopened by the reader",
          set(PROSE_SCOPE)
          == {r for d in PROSE_SHAPES.values() for r in d},
          "PROSE_SCOPE is %s" % (PROSE_SCOPE,))

    entries, refusals = read_prose()
    check("every declared document is readable at HEAD",
          not refusals, "refused: %s" % (refusals,))
    check("every declared document yields segments",
          len(entries) == len(PROSE_SCOPE)
          and all(e.segments for e in entries),
          "segment counts %s" % [(e.id, len(e.segments)) for e in entries])

    # The live sweep must be GREEN, and it must be green having looked at
    # something. A scope that reads no path at all is the null this whole
    # widening would otherwise be indistinguishable from.
    results, refused = sweep_prose()
    false = [(s, v) for s, v in results if v.status == FALSE]
    check("the live prose sweep finds no stale path", not false,
          "; ".join("%s:%d %s" % (s.entry.source, s.lineno, v.measured)
                    for s, v in false))
    check("and it is green having read a real population",
          len(results) >= 50 and not refused,
          "%d verdict(s), refusals %s" % (len(results), refused))
    # EACH SHAPE SEPARATELY. A pooled ">= 50" is satisfied by REPO_PATH_EXISTS
    # alone, so it would stay green with CAPACITY_FIGURE matching nothing at
    # all — which is the shape of failure this whole file is about (doctrine
    # 79: counts kept apart, never summed).
    for name in sorted(PROSE_SHAPES):
        n = sum(1 for _s, v in results if v.shape == name)
        check("...and %s fired on a real population of its own" % name, n > 0,
              "%d verdict(s)" % n)


# ---------------------------------------------------------------------------
# 6. The shipped module's own probes
# ---------------------------------------------------------------------------


def test_shipped_probes():
    print("\n6. verify_entries.py's own prose probes")
    for name, reason in prose_self_test():
        check(name, reason == "ok", reason)


# ---------------------------------------------------------------------------
# 7. A comma-grouped count is read whole, in BOTH directions
# ---------------------------------------------------------------------------


def test_comma_grouped_counts_are_read_whole():
    """`\b\d+` reads "1,297 English files" as 297 — the word boundary sits
    inside the comma and the thousands digit is silently dropped.

    THE FALSE-FAIL HALF is how it was found (2026-08-21): an entry repinned to
    the true 1,297 was reported FALSE against a measured 1,297. THE FALSE-PASS
    HALF is why it is pinned here rather than just fixed — the identical
    misread turns a stale "1,143 English files" TRUE the moment the real count
    reaches 143, and a shape that can pass for the wrong reason is worth more
    than a shape that fails for the wrong reason (doctrine 48). House style in
    this repo groups thousands, so every corpus claim written after the load
    was invisible to this check.
    """
    print("\n7. a comma-grouped count is read whole")
    for text, want in (("1,297 English files", 1297),
                       ("the 1,297 staged English files", 1297),
                       ("297 English files", 297),
                       ("143 English files", 143),
                       ("12,000 Persian texts", 12000)):
        m = VE.STAGED_RE2.search(text) or VE.STAGED_RE.search(text)
        got = None
        if m:
            tok = m.group(1).lower()
            got = VE.NUMWORD.get(tok)
            if got is None:
                got = int(tok.replace(",", ""))
        check("%-32s reads as %s" % (repr(text), want), got == want,
              "got %r" % (got,))
    # The false-PASS direction, stated as the thing the old pattern could do:
    old = re.compile(r"\b(\d+)\s+(?:staged\s+)?English\s+files\b", re.I)
    m = old.search("1,143 English files")
    check("the OLD pattern would have read '1,143 English files' as 143 — "
          "a stale claim passing against a real 143",
          m is not None and m.group(1) == "143",
          "this is the mutant, not the fix: it must still misread")


# ---------------------------------------------------------------------------
# 8. THE CAPACITY FIGURES, MUTATED IN THE DOCUMENTS THAT ACTUALLY CARRY THEM
#
# Not a synthetic fixture, and the difference is the point. The other sections
# here drive fabricated sentences through the reader, which is right for
# testing the READER. This one takes the SHIPPED documents, changes one digit
# or drops one family, and requires the shape to go FALSE — because the failure
# being guarded against is not "the shape is wrong", it is "the shape stopped
# matching the way this repo writes its sentences" and no fixture can catch
# that.
#
# Every mutation below is a real defect this repo has had or narrowly avoided:
# the first four are the exact figures that went stale on 2026-08-21 when the
# modal tables were rebuilt, restored to their pre-rebuild values.
# ---------------------------------------------------------------------------

#: (document, the shipped text, the mutant, what the mutant would mean).
#: The anchor must appear EXACTLY ONCE — an anchor that stops matching would
#: silently drop a mutation from the sweep and take the count down with it, so
#: a miss is a FAILURE here rather than a skip (doctrine 20).
# Re-anchored 2026-09-08 after the earned-relation/reading audit. Current
# claims live beside **Was:** paragraphs containing the superseded claims;
# mutate only the live claim. Derive numeric anchors from the artifact so a
# later re-adoption does not turn the control into a stale historical quote.
# The document must still carry each complete anchor exactly once, and every
# mutant must turn a clean document into an actual FALSE verdict.
_CAP_ROWS = VE.capacity_rows()
_CAP_AY = _CAP_ROWS["AY-ER"]
_CAP_IY = _CAP_ROWS["IY"]
# M-322 (2026-10-30): SQUARE before R is EA; the old EH-R row is EA-R.
# REPINNED 2026-11-22 (bug hunt finding 17): ~~_CAP_EAR = _CAP_ROWS["EA-R"]~~.
# Under the corrected spelling class EA-R holds 12 classes and AY-ER 13, both
# below the 20-class floor, so neither row carries a certified depth or a
# witness to mutate. The certified-depth row reads ~~EY~~ a certified
# family (below) and the clique row reads IY's witness (`capacity key`);
# AY-ER keeps its class-count row.
# REPINNED 2026-11-27 (review of this change): ~~_CAP_EY =
# _CAP_ROWS["EY"]~~, a family named by hand. The row is the first certified
# family, in the table's own order, whose "N classes, certified **M**"
# sentence the document carries exactly once (today that is EY, the only
# one of the six). No such family is a failure here, not a skip.
_CAP_DOC = io.open(os.path.join(ROOT, "quality/RESULTS_RHYME_CAPACITY.md"),
                   encoding="utf-8").read()
_CAP_FLOOR_FAMILY = next(
    (f for f, row in _CAP_ROWS.items()
     if row["certified"] and row["chain_lo"]
     and _CAP_DOC.count(f"{row['chain_hi']} classes, certified "
                        f"**{row['chain_lo']}**") == 1), None)
assert _CAP_FLOOR_FAMILY, (
    "no certified family's 'N classes, certified **M**' sentence is in "
    "quality/RESULTS_RHYME_CAPACITY.md exactly once")
_CAP_FLOOR = _CAP_ROWS[_CAP_FLOOR_FAMILY]
_CAP_DEPTH = max(row["chain_lo"] or 0 for row in _CAP_ROWS.values())
_CAP_HOLDERS = sorted(f for f, row in _CAP_ROWS.items()
                      if row["certified"] and row["chain_lo"] == _CAP_DEPTH)
_CAP_COUNT = next(word.upper() for word, n in VE._WORDNUM.items()
                  if n == len(_CAP_HOLDERS))
_CAP_WRONG_COUNT = "TWO" if _CAP_COUNT == "ONE" else "ONE"
_CAP_NOUN = "y" if len(_CAP_HOLDERS) == 1 else "ies"
_CAP_WRONG_FAMILY = next(f for f in _CAP_ROWS if f not in _CAP_HOLDERS)
_CAP_ATTEMPTS = VE._cap_attempts(_CAP_IY)
# REPINNED 2026-11-22: ~~len(str(_CAP_AY["witness"]).split())~~ (see above).
_CAP_CLIQUE = len(str(_CAP_IY["witness"]).split())

CAPACITY_MUTANTS = [
    # REPINNED 2026-11-22 (bug hunt finding 17): ~~f"{chain_hi} classes,\n
    # certified **{chain_lo}**"~~. AY-ER has no certified depth now, so the
    # anchor is the family's own clause and the class count alone.
    ("quality/RESULTS_RHYME_CAPACITY.md",
     f"AY-ER (fire's family): {_CAP_AY['chain_hi']} classes",
     f"AY-ER (fire's family): {_CAP_AY['chain_hi'] + 1} classes",
     "AY-ER's current spelling-class ceiling off by one"),
    # REPINNED 2026-11-22: ~~EA-R's current certified floor off by one~~,
    # asked of ~~EY~~ a family that is certified (EA-R is below the floor).
    ("quality/RESULTS_RHYME_CAPACITY.md",
     f"{_CAP_FLOOR['chain_hi']} classes, certified "
     f"**{_CAP_FLOOR['chain_lo']}**",
     f"{_CAP_FLOOR['chain_hi']} classes, certified "
     f"**{_CAP_FLOOR['chain_lo'] + 1}**",
     f"{_CAP_FLOOR_FAMILY}'s current certified floor off by one"),
    ("quality/RESULTS_RHYME_CAPACITY.md",
     f"IY: attempts {_CAP_ATTEMPTS}, certified **{_CAP_IY['chain_lo']}**",
     f"IY: attempts {_CAP_ATTEMPTS + 1}, certified **{_CAP_IY['chain_lo']}**",
     # REPINNED 2026-11-27 (bug hunt finding 17, the letter line-up
     # improved): ~~"the attempt bound quoted above CERTIFY_ATTEMPT_CAP"~~.
     # IY holds 21 classes now, under the cap of 40, so the mutated figure
     # (22) is not above the cap. The row proves a wrong "attempts N" is
     # caught; the cap itself is asked of made rows in the test function.
     "IY's attempt figure off by one"),
    ("quality/RESULTS_RHYME_CAPACITY.md",
     f"**{_CAP_CLIQUE}**-word clique", f"**{_CAP_CLIQUE + 1}**-word clique",
     # REPINNED 2026-11-22: ~~`capacity fire`~~, whose family is below
     # the floor and prints no clique.
     "the current `capacity key` witness clique off by one"),
    ("quality/RESULTS_RHYME_CAPACITY.md",
     f"IY: {_CAP_IY['chain_hi']} classes", f"IY: {_CAP_IY['chain_hi'] + 1} classes",
     "the second family of a semicolon list, which is the elliptical form"),
    #: THE DEEPEST CHAIN IS NOT ALWAYS HELD ALONE — 2026-09-16 (`MISSING.md`
    #: E-5). This row spelled `held by `X` alone` unconditionally, which made
    #: it UNSATISFIABLE the day the artifact first carried a tie: E-5's ban
    #: re-certified IY-Z from 23 to 22, where IY already stood, so no honest
    #: sentence in that document says any family holds the depth alone and the
    #: anchor could never be found. The row did not go FALSE — it reported
    #: that it had proved nothing, which is the right refusal and the reason
    #: this is repaired rather than deleted. Both arms are derived, so a later
    #: re-adoption that restores a singleton restores the singleton sentence.
    ("quality/RESULTS_RHYME_CAPACITY.md",
     (f"held by `{_CAP_HOLDERS[0]}` alone" if len(_CAP_HOLDERS) == 1 else
      "held by " + " and ".join(f"`{h}`" for h in _CAP_HOLDERS) + " together"),
     (f"held by `{_CAP_WRONG_FAMILY}` alone" if len(_CAP_HOLDERS) == 1 else
      "held by " + " and ".join(f"`{_CAP_WRONG_FAMILY if i == 0 else h}`"
                                for i, h in enumerate(_CAP_HOLDERS)) + " together"),
     "the deepest holder(s) with one name replaced by a wrong known family"),
    #: THE NOUN AGREES WITH THE COUNT — 2026-09-16 (`MISSING.md` E-5). This
    #: anchor spelled `famil` + `y` unconditionally, so it too assumed a
    #: singleton: the day the artifact carried a tie the document correctly
    #: read `held by **TWO** families` and the anchor went looking for
    #: `**TWO** family`, which no honest sentence contains. Same `"y" if 1
    #: else "ies"` agreement `verify_entries.py` already uses in its own
    #: message for the same reason. The MUTANT is left ungrammatical on
    #: purpose — it is a synthetic string that is never committed, and
    #: `CAP_COUNTWORD_RE` reads `(word)\s+famil`, so it still lands.
    ("quality/RESULTS_RHYME_CAPACITY.md",
     f"is **{_CAP_DEPTH}**, held by **{_CAP_COUNT}** famil" + _CAP_NOUN,
     f"is **{_CAP_DEPTH}**, held by **{_CAP_WRONG_COUNT}** famil" + _CAP_NOUN,
     "the spelled holder count wrong while its named holder stays right"),
    ("HANDBOOK.md",
     f"chain is {_CAP_DEPTH}, held by {_CAP_COUNT}",
     f"chain is {_CAP_DEPTH + 1}, held by {_CAP_COUNT}",
     "the claimed depth moved while the actual holder remains named"),
]


def _capacity_false(rel, text):
    """-> the FALSE verdicts the shape returns over one document's text."""
    segs = prose_entry(rel, text).segments
    return [v for v in (shape_capacity_figure(sg) for sg in segs)
            if v is not None and v.status == FALSE]


def test_capacity_figures_are_re_derived():
    print("\n8. a per-family capacity figure is re-derived, not retyped")
    for rel, old, new, why in CAPACITY_MUTANTS:
        raw = io.open(os.path.join(ROOT, rel), encoding="utf-8").read()
        if raw.count(old) != 1:
            check("anchor %r is still in %s exactly once" % (old[:34], rel),
                  False, "found %d — the mutation could not be applied, so "
                         "this row proved nothing" % raw.count(old))
            continue
        clean = _capacity_false(rel, raw)
        mutant = _capacity_false(rel, raw.replace(old, new))
        check("%s: %s" % (rel.split("/")[-1], why),
              not clean and mutant,
              "shipped %d FALSE, mutated %d FALSE%s"
              % (len(clean), len(mutant),
                 " — " + mutant[0].measured.split(" (artifact")[0][:90]
                 if mutant else ""))
    # ADDED 2026-11-27 (bug hunt finding 17, the letter line-up improved).
    # No family holds more classes than the attempt cap now (IY fell from 65
    # to 21), so no sentence in the document quotes the cap any more and the
    # rows above cannot reach `_cap_attempts`' bound. It is asked here of
    # rows made for the purpose, so the bound stays tested for the day a
    # family is deeper than the cap again. The two class counts are drawn
    # by a seeded generator, one above the cap and one at or under it, so
    # no number is chosen by hand.
    import random
    from quality import capacity as C
    cap = C.CERTIFY_ATTEMPT_CAP
    rng = random.Random("test_verify_entries section 8: the attempt cap")
    deep, shallow = cap + rng.randint(1, cap), rng.randint(1, cap)
    check("a family with more classes than the attempt cap is attempted "
          "at the cap", VE._cap_attempts({"chain_hi": deep}) == cap,
          "%d classes read as %r attempts, cap %d"
          % (deep, VE._cap_attempts({"chain_hi": deep}), cap))
    check("a family at or under the cap is attempted at its own class count",
          VE._cap_attempts({"chain_hi": shallow}) == shallow,
          "%d classes read as %r attempts"
          % (shallow, VE._cap_attempts({"chain_hi": shallow})))

# ---------------------------------------------------------------------------
# 9. THE SHIPPED FLOOR THRESHOLDS, MUTATED IN RESULTS_SONG_FLOOR.md
#
# The first mutation below is not hypothetical: it restores the table exactly
# as it stood before this sitting, when §2 was headed "Shipped, 150-400
# tokens" and gave three of five cells at their pre-adoption values. Nothing
# caught it — `floor.py --check` compares the constants to a fresh derivation
# and `song_profile_calibration.py --check` reads the profile's own `note`
# docstring; neither reads this table. So the first row here is the regression
# for a defect that was found by eye, which is the thing this file exists to
# stop being the method (doctrine 48).
#
# The last three are the failures a value-only check would miss: a threshold
# asserted for a profile that has none, an absence asserted for one that ships
# a value, and two correct numbers in each other's columns.
# ---------------------------------------------------------------------------

FLOOR_DOC = "quality/RESULTS_SONG_FLOOR.md"

#: THE ANCHORS ARE DERIVED FROM THE SHIPPED CONSTANT, NOT TYPED BESIDE IT.
#: They were typed, and on 2026-08-22 `mattr_min` was repinned 0.7128 ->
#: 0.7118 (`quality/floor.py`, the fifth-percentile repin) — so three of the
#: five rows below stopped matching the document, could not be applied, and
#: reported `the mutation could not be applied, so this row proved nothing`.
#: That message is honest and it is the wrong finding: nothing was wrong with
#: the document, the ANCHOR had gone stale, and a suite whose anchors rot on
#: every repin is a suite that goes quiet exactly when a threshold moves —
#: which is the one moment it exists for. `_SONG` reads the live values, so
#: the anchor tracks the repin by construction (doctrine 1: one definition).
#:
#: THIS IS NOT DOCTRINE 14. The quantity under test is whether the DOCUMENT'S
#: reader notices a wrong cell; the constant is only how the row is located.
#: And the case where the two disagree is not swallowed — see the derived
#: anchor check in §9, which now reports a doc that has drifted from
#: `floor.py` as exactly that, by name.
_SONG = {k: v for k, v in
         [(p.name, p.percentiles) for p in FLOOR.PROFILES]}["song"]
_MATTR = f"{_SONG['mattr_min']:.4f}"
_FWR = f"{_SONG['function_word_ratio_max']:.4f}"
_ROW = (f"{_MATTR} | {_FWR} | {_SONG['anaphora_max']:.4f} | "
        f"{_SONG['line_length_cv_min']:.4f} | "
        f"{_SONG['predictable_pair_fraction_max']:.4f} |")

FLOOR_MUTANTS = [
    (f"| song profile | {_MATTR} |", "| song profile | 0.7226 |",
     "the pre-adoption mattr_min back under the word SHIPPED — the real one"),
    (_ROW,
     f"{_MATTR} | {_FWR} | {_SONG['anaphora_max']:.4f} | 0.1123 | "
     f"{_SONG['predictable_pair_fraction_max']:.4f} |",
     "line_length_cv_min back to its pre-adoption value"),
    # REPINNED 2026-11-22 (owner's ruling): the section and sonnet rows'
    # `mattr_min` and `anaphora_max` cells are struck to "—" in the document,
    # because those checks were removed from the grader and the two rows no
    # longer ship them. ~~`| (section, for contrast) | 0.7697 | 0.5282 |
    # 0.5000 | …`~~ and ~~`| (sonnet, for contrast) | 0.7615 | 0.4898 |
    # 0.2857 | …`~~ are the anchors as they read before.
    ("| (section, for contrast) | ~~0.7697~~ — | 0.5282 | ~~0.5000~~ — | 0.0525 | — |",
     "| (section, for contrast) | ~~0.7697~~ — | 0.5282 | ~~0.5000~~ — | 0.0525 | 0.9 |",
     "a threshold asserted for a profile that ships none"),
    ("| (sonnet, for contrast) | ~~0.7615~~ — | 0.4898 | ~~0.2857~~ — | 0.0939 | 1.0000 |",
     "| (sonnet, for contrast) | ~~0.7615~~ — | 0.4898 | ~~0.2857~~ — | 0.0939 | — |",
     "an absence asserted for a threshold the profile does ship"),
    ("| (sonnet, for contrast) | ~~0.7615~~ — |",
     "| (sonnet, for contrast) | 0.7615 |",
     "a removed check's cutoff put back on a live row that no longer "
     "ships it (REPINNED 2026-11-22: the word-variety check is removed)"),
    (f"| song profile | {_MATTR} | {_FWR} |",
     f"| song profile | {_FWR} | {_MATTR} |",
     "two cells swapped — every number right, every column wrong"),
]


def _floor_false(text):
    segs = prose_entry(FLOOR_DOC, text).segments
    return [v for v in (shape_floor_threshold(sg) for sg in segs)
            if v is not None and v.status == FALSE]


def test_floor_thresholds_are_re_derived():
    print("\n9. a shipped floor threshold is re-derived, not retyped")
    raw = io.open(os.path.join(ROOT, FLOOR_DOC), encoding="utf-8").read()
    clean = _floor_false(raw)
    check("the shipped document is clean, so every kill below is the "
          "mutation and not a standing failure", not clean,
          "; ".join(v.measured[:80] for v in clean))
    for old, new, why in FLOOR_MUTANTS:
        if raw.count(old) != 1:
            # THE ANCHORS ARE DERIVED FROM `floor.py`, so a miss is not a
            # rotted test — it is the DOCUMENT no longer quoting the shipped
            # constant, which is this file's own subject. Said in those words
            # rather than as "the mutation could not be applied", because the
            # two send a reader to different files.
            check("the document still quotes the shipped value %r" % old[:34],
                  False,
                  "found %d occurrence(s) — `quality/floor.py` and %s "
                  "disagree, or a row was reworded; the mutation could not "
                  "be applied, so this row proved nothing"
                  % (raw.count(old), FLOOR_DOC))
            continue
        mutant = _floor_false(raw.replace(old, new))
        check(why, bool(mutant),
              mutant[0].measured.split(" (at ")[0][:100] if mutant
              else "the shape did not notice")

    # THE STRUCK ROW IS NOT A CLAIM. §2 keeps the superseded values visible on
    # their own row (doctrine 17), and if `_unstrike` ever stopped removing it
    # this shape would report the document false for having been corrected
    # properly — the worst possible direction for a staleness gate to fail in.
    # NOT "0.7226 is absent from the document" — it is legitimately present
    # in §5·A's shipped/adopted table and in §5's worked example, and asserting
    # its absence would demand the document delete exactly what doctrine 17
    # requires it to keep. The property is narrower: the `song` profile is
    # claimed ONCE, by the live row.
    verdicts = [v for v in (shape_floor_threshold(sg)
                            for sg in prose_entry(FLOOR_DOC, raw).segments)
                if v is not None and v.claim.startswith("song ")]
    check("the struck 'song profile, to 2026-08-21' row is not read as a "
          "second live claim — a document is never failed for keeping its "
          "own superseded values legible",
          len(verdicts) == 1,
          "%d live `song` row(s): %s"
          % (len(verdicts), " || ".join(v.claim[:60] for v in verdicts)))


# --- the discharge escape hatch ------------------------------------------

class _E:
    """A register entry with a real body, which is what `STATUS_XREF` reads.

    `_FakeEntry` in the shipped file carries no body because no probe needed
    one until now. This drives the SHIPPED shape -- `shape_status_xref` -- over
    synthetic entries, never a copy of its logic.
    """

    def __init__(self, ident, source, status, heading, body=""):
        self.id, self.source, self.status = ident, source, status
        self.heading, self.lineno = heading, 0
        self.body = [(i + 1, ln) for i, ln in enumerate(body.split("\n"))]
        self.segments = []


REASON = ("x" * (VE.DISCHARGE_REASON_CHARS + 20))
SHORT = "x" * 10


def _xref(status, body, missing_status="PARTIAL", ident="Z-9",
          heading=None):
    """-> the shipped shape's verdict on a BACKLOG heading citing `ident`."""
    real = VE._ALL_ENTRIES
    head = heading or ("### 9.9 · a probe entry `%s`%s"
                       % (ident, " — `CLOSED`" if status == "CLOSED" else ""))
    back = _E("9.9", "BACKLOG.md", status, head, body)
    miss = _E(ident, "MISSING.md", missing_status,
              "### %s · a probe capability `%s`" % (ident, missing_status))
    VE._ALL_ENTRIES = [back, miss]
    try:
        return VE.shape_status_xref(VE.Segment(back, head, 0, kind="heading"))
    finally:
        VE._ALL_ENTRIES = real


def test_the_discharge_hatch_is_narrow():
    print("\n10. STATUS_XREF — a CLOSED task over a still-missing capability")
    # THE DEFAULT IS STILL FALSE. Nothing below is worth anything if a closed
    # entry over an open MISSING half stops failing on its own.
    v = _xref("CLOSED", "no declaration here, just prose")
    check("a CLOSED entry citing a still-open MISSING id is FALSE with no "
           "declaration", v.status == VE.FALSE, "%s %s" % (v.status, v.measured))
    # THE HATCH.
    v = _xref("CLOSED",
              "**TASK DISCHARGED — `Z-9` STAYS OPEN.** " + REASON)
    check("...and REFUSED/DISCHARGED once the entry declares it and says why",
           v.status == VE.REFUSED and v.kind == VE.DISCHARGED,
           "%s %s" % (v.status, v.kind))
    # AND THE FOUR WAYS IT MUST NOT WIDEN.
    v = _xref("CLOSED", "**TASK DISCHARGED — `Z-9` STAYS OPEN.** " + SHORT)
    check("a declaration with no reason after it is FALSE — a bare marker is "
           "a green light with no argument attached",
           v.status == VE.FALSE and "no reason" in v.measured,
           "%s %s" % (v.status, v.measured))
    v = _xref("CLOSED",
              "**TASK DISCHARGED — `Q-1` STAYS OPEN.** " + REASON)
    check("a declaration naming a DIFFERENT id does not cover this citation",
           v.status == VE.FALSE, "%s %s" % (v.status, v.measured))
    v = _xref("CLOSED", "**TASK DISCHARGED — `Z-9` STAYS OPEN.** " + REASON,
              missing_status="CLOSED")
    check("a declaration whose MISSING half has since CLOSED is FALSE, not a "
           "pass — the entry is describing a state that moved on",
           v.status == VE.FALSE and "still-open" in v.measured,
           "%s %s" % (v.status, v.measured))
    v = _xref("OPEN", "**TASK DISCHARGED — `Z-9` STAYS OPEN.** " + REASON,
              missing_status="CLOSED")
    check("the hatch is ONE-DIRECTIONAL: an OPEN entry over a CLOSED MISSING "
           "half is a stale register and stays FALSE",
           v.status == VE.FALSE, "%s %s" % (v.status, v.measured))
    # AND THE LIVE REGISTER REALLY USES IT, so this is not a shape with no
    # instance (doctrine 20: the three below are why the hatch was built).
    ents = VE.read_entries()
    real = VE._ALL_ENTRIES
    VE._ALL_ENTRIES = ents
    try:
        got = {}
        for e in ents:
            if e.source != "BACKLOG.md":
                continue
            for seg in e.segments:
                if seg.kind != "heading":
                    continue
                vv = VE.shape_status_xref(seg)
                if vv is not None:
                    got.setdefault(vv.status, []).append(e.id)
    finally:
        VE._ALL_ENTRIES = real
    check("the shipped shape still ANSWERS live headings — zero resolved is "
           "a broken reader, not an empty register",
           len(got.get(VE.TRUE, [])) + len(got.get(VE.REFUSED, [])) >= 8,
           "TRUE %s | REFUSED %s | FALSE %s"
           % (got.get(VE.TRUE, []), got.get(VE.REFUSED, []),
              got.get(VE.FALSE, [])))
    check("...and the register carries real discharges, so the hatch is not "
           "a shape with no instance",
           bool(got.get(VE.REFUSED)), "discharged: %s" % got.get(VE.REFUSED, []))



def test_the_corpus_table_column_is_found_by_its_header():
    print("\n11. CORPUS_TABLE_ROW — which cell holds the count")
    HEAD2 = "| prefix | language | songs |"
    HEAD4 = "| prefix | songs | air of its OWN | air RESTATING the title |"

    def row(text, header):
        e = _E("M-11", "MISSING.md", "PARTIAL", "### M-11 · probe `PARTIAL`")
        return VE.shape_corpus_table_row(
            VE.Segment(e, text, 0, kind="table", table_header=header))

    # THE TWO-COLUMN SHAPE STILL READS THE WAY IT ALWAYS DID.
    v = row("| `fin_` | Finnish | 962 |", HEAD2)
    check("the classic `| prefix | language | songs |` row still answers",
          v is not None and v.status == VE.TRUE, str(v and v.measured))
    v = row("| `fin_` | Finnish | 999999 |", HEAD2)
    check("...and a wrong count in it is still FALSE",
          v is not None and v.status == VE.FALSE, str(v and v.measured))
    # THE DEFECT. `[\w ]+?` matches digits, so a numeric second column shifted
    # the read one cell right and M-11's airs table was marked FALSE for a
    # figure it never asserted (`| `cym_` | 391 | 13 | 0 |` read as 13 songs).
    v = row("| `cym_` | 391 | 13 | 0 |", HEAD4)
    check("a FOUR-column table is read by its header, not by position — the "
          "391 is the song count and the 13 is the airs",
          v is not None and v.status == VE.TRUE and "391" in v.claim,
          str(v and (v.claim, v.measured)))
    v = row("| `cym_` | 999999 | 13 | 0 |", HEAD4)
    check("...and it still FAILS on a wrong count in the right column, so "
          "this is a re-aim and not an exemption",
          v is not None and v.status == VE.FALSE, str(v and v.measured))
    # AND A TABLE WITH NO SONGS COLUMN IS PASSED OVER RATHER THAN GUESSED AT.
    v = row("| `cym_` | 13 | 0 |", "| prefix | airs | restated |")
    check("a table whose header names no `songs` column returns None — this "
          "row is not making the claim this shape checks",
          v is None, str(v and (v.status, v.measured)))


def test_git_transport_refuses_failed_or_partial_history():
    """A failed history read must never certify an empty, unchanged record."""
    import subprocess
    import tempfile
    from unittest.mock import patch

    print("\n12. git history transport distinguishes missing paths from failed reads")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["git", "init", "-q", tmp], check=True)
        with patch.object(VE, "ROOT", tmp):
            body = "A measured poem — exact Unicode bytes.\n"
            sha = VE._git(["hash-object", "-w", "--stdin"], stdin=body).strip()
            missing = "HEAD:no-such-audit.py"
            check("real git returns a complete Unicode blob beside an explicit missing path",
                  VE._cat_file_batch([sha, missing]) == {sha: body})
            failed = False
            try:
                VE._git(["rev-parse", "--verify", "no-such-revision"])
            except subprocess.CalledProcessError:
                failed = True
            check("a real nonzero git exit raises rather than looking like empty history", failed)
            subprocess.run(["git", "-C", tmp, "-c", "user.name=Verification fixture",
                            "-c", "user.email=fixture@example.invalid", "commit",
                            "--quiet", "--no-gpg-sign", "--allow-empty", "-m", "fixture"],
                           check=True)
            current = VE._git(["rev-parse", "--short", "HEAD"]).strip()
            with patch.object(VE, "_HEAD", None):
                check("a clean temporary checkout reports its actual HEAD",
                      VE.head_commit() == current)
            dirty_path = os.path.join(tmp, "uncommitted.txt")
            with open(dirty_path, "w", encoding="utf-8") as handle:
                handle.write("new artifact bytes\n")
            with patch.object(VE, "_HEAD", None):
                check("untracked artifact bytes are not mislabeled as a clean commit pin",
                      VE.head_commit() == current + "+dirty")
            VE._git(["add", "uncommitted.txt"])
            with patch.object(VE, "_HEAD", None):
                check("staged artifact changes also disclose the dirty working tree",
                      VE.head_commit() == current + "+dirty")
        with patch.object(VE, "ROOT", os.path.join(tmp, "absent")):
            check("cat-file transport failure refuses instead of returning an empty valid map",
                  VE._cat_file_batch([sha]) is None)
            with patch.object(VE, "_HEAD", None):
                check("unreadable checkout state is unknown, not a clean HEAD claim",
                      VE.head_commit() == "unknown")
        valid = sha.encode() + b" blob 3\nabc\n"
        for label, raw, specs in [
                ("truncated body", valid[:-2], [sha]),
                ("missing second record", valid, [sha, missing]),
                ("malformed size", sha.encode() + b" blob unknown\n", [sha]),
                ("extra unrequested output", valid + b"unparsed\n", [sha])]:
            with patch.object(VE, "_git", return_value=raw):
                check(label + " refuses the entire batch", VE._cat_file_batch(specs) is None)


def main():
    print("=" * 78)
    print("PROSE SCOPE — quality/verify_entries.py")
    print("=" * 78)
    test_stale_path_fails()
    test_disclaimed_path_passes()
    test_absence_phrase_binds_to_its_own_path()
    test_struck_paths_are_not_claims()
    test_scope_is_declared_and_readable()
    test_shipped_probes()
    test_comma_grouped_counts_are_read_whole()
    test_capacity_figures_are_re_derived()
    test_floor_thresholds_are_re_derived()
    test_the_discharge_hatch_is_narrow()
    test_the_corpus_table_column_is_found_by_its_header()
    test_git_transport_refuses_failed_or_partial_history()
    print()
    print("=" * 78)
    if _FAILURES:
        print("FAIL — %d: %s" % (len(_FAILURES), ", ".join(_FAILURES)))
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
