"""Tests for quality/narrative.py — the vocabulary tables and the exact
line-up counter. The tables transcribe NARRATIVE_DESIGN.md as RULED
2026-08-25 under the owner's delegation (M-121); these tests hold the
MODULE's internal consistency and the counter's behavior, so a later
ruling's row edit moves pins loudly instead of silently."""

import json
import itertools
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quality import narrative as N  # noqa: E402

FAILURES = []


def check(name, ok, note=""):
    print(("  PASS  " if ok else "  FAIL  ") + name)
    if note:
        print("          " + str(note))
    if not ok:
        FAILURES.append(name)


def test_tables():
    print("\n1. the tables are closed and internally consistent")
    check("every candidate set is a subset of the closed atom vocabulary",
          all(set(v) <= set(N.ATOMS) for v in N.FUNCTION_ATOMS.values()))
    check("every ENTER set is a subset of the closed atom vocabulary, "
          "and every junction has one",
          set(N.ENTER) == set(N.JUNCTIONS)
          and all(set(v) <= set(N.ATOMS) for v in N.ENTER.values()))
    only = sorted(j for j in N.JUNCTIONS if "TURN" in N.ENTER[j])
    check("the TURN rule is held STRUCTURALLY: TURN appears in exactly "
          "the BUT and JUXTAPOSE enter sets — softened from BUT-only by "
          "the M-121 ruling on the kishotenketsu witness (the ten is a "
          "turn entered by juxtaposition); THEREFORE and AND_THEN stay "
          "out, and a membership edit is the mutation that kills this",
          only == ["BUT", "JUXTAPOSE"], f"TURN enterable by {only}")
    check("every invariant-return function is a declared function with a "
          "non-empty candidate set (a card must have at least one face)",
          all(N.FUNCTION_ATOMS.get(f) for f in N.INVARIANT_RETURNS))
    check("`verse` is NOT on the invariant-return roster — its own gloss "
          "returns with NEW WORDS, and binding the card rule to it would "
          "pin every verse of a song to one atom",
          "verse" not in N.INVARIANT_RETURNS)


def test_position_rules():
    print("\n2. the encoded violate-it clauses")
    check("a bridge-opening shape admits NOTHING: bridge's only atom is "
          "TURN and a turn nothing precedes has nothing to flip",
          not N.admits(["bridge", "verse", "chorus"]))
    check("a tag-opening shape admits NOTHING: tag's only atom is JUDGE "
          "and judgment before anything has happened is an epigraph",
          not N.admits(["tag", "verse", "chorus"]))
    check("the same functions NOT at the opening are fine — the rule is "
          "positional, not a ban on the function",
          N.admits(["verse", "bridge", "chorus"])
          and N.admits(["verse", "chorus", "tag"]))
    check("RESOLVE needs a prior COMPLICATE: [intro, false_ending] "
          "admits nothing (false_ending's only atom is RESOLVE and "
          "intro's only atom is ESTABLISH), while [build, false_ending] "
          "admits (build IS the complication)",
          not N.admits(["intro", "false_ending"])
          and N.admits(["build", "false_ending"]))


def test_returning_sections():
    print("\n3. the card rule and the room-between-returns rule (§D)")
    # [drop, drop]: the ruled row is ANCHOR alone. Back-to-back second
    # instance may not take an inbound BUT; ANCHOR is otherwise
    # enterable by THEREFORE, AND_THEN, JUXTAPOSE = 3. Hand-derived: 3.
    check("[drop, drop] counts exactly 3 — the ANCHOR card's three "
          "non-BUT inbound junctions; both drops share one card by "
          "construction",
          N.count_lineups(["drop", "drop"]) == 3,
          N.count_lineups(["drop", "drop"]))
    n_b2b = N.count_lineups(["verse", "chorus", "chorus"])
    n_room = N.count_lineups(["verse", "chorus", "interlude", "chorus"])
    check("an interlude between two choruses RAISES the count — the "
          "wordless section carries no atom but IS intervening material, "
          "so the second chorus regains its inbound BUT",
          n_room > n_b2b, f"{n_b2b} back-to-back vs {n_room} with room")
    check("the seam weight itself says why: ANCHOR<-ANCHOR back-to-back "
          "excludes BUT, with room admits it",
          N._seam_weight("ANCHOR", "ANCHOR", True) + 1
          == N._seam_weight("ANCHOR", "ANCHOR", False))


def test_refusal_and_determinism():
    print("\n4. refusal and determinism")
    try:
        N.count_lineups(["verse", "zither_solo_of_destiny"])
        check("an unknown function REFUSES by name", False, "accepted")
    except N.NarrativeRefused as e:
        check("an unknown function REFUSES by name, listing the declared "
              "rows (doctrine 20)", "zither" in str(e).lower()
              or "declared rows" in str(e))
    shape = ["intro", "verse", "prechorus", "chorus", "verse", "chorus",
             "bridge", "chorus", "coda"]
    check("the count is deterministic — two calls agree exactly "
          "(doctrine 66: no RNG, no set-order dependence)",
          N.count_lineups(shape) == N.count_lineups(shape))
    check("the classic verse-chorus-bridge shape admits, its bridge "
          "TURN entered by BUT or JUXTAPOSE per the ruled edge rule",
          N.admits(shape))


def enumerated_lineups(functions):
    """Small test oracle: enumerate atom assignments, then count legal seams.

    Uses the ruled vocabulary tables but none of the production DP, candidate,
    card, seam, or count helpers. Keep the positional/return rules explicit.
    """
    positions = [i for i, fn in enumerate(functions) if N.FUNCTION_ATOMS[fn]]
    sung = [functions[i] for i in positions]
    if not sung:
        return 0
    total = 0
    for atoms in itertools.product(*(N.FUNCTION_ATOMS[fn] for fn in sung)):
        if atoms[0] in ("TURN", "JUDGE", "RESOLVE"):
            continue
        if any(atom == "RESOLVE" and "COMPLICATE" not in atoms[:i]
               for i, atom in enumerate(atoms)):
            continue
        if any(len({atom for fn, atom in zip(sung, atoms) if fn == returning}) > 1
               for returning in N.INVARIANT_RETURNS):
            continue
        total += math.prod(
            sum(atom in allowed and not (
                junction == "BUT" and sung[i] in N.INVARIANT_RETURNS
                and sung[i] == sung[i-1] and positions[i] == positions[i-1] + 1)
                for junction, allowed in N.ENTER.items())
            for i, atom in enumerate(atoms) if i)
    return total


def test_measured_seeds():
    print("\n5. measured seeds, 2026-09-28: the 12..31 work envelope is "
          "deleted (owner ruling) and plans draw the whole 12..463 envelope "
          "again; the sweeps below are retained as history. Since "
          "2026-11-19 a new song is planned with at most 150 lines (#902). "
          "Since 2026-12-07 no count is pinned at a seed.")
    from quality import plan as P
    #: REPINNED 2026-08-26 (`MISSING.md` M-133) BY THE M-131 SONG-PROFILE
    #: RE-ADOPTION, AND THE PIN THAT MOVED IS NOT THE PIN THAT MATTERS.
    #: The floor profile's song band went `lo` 150 -> 200 tokens, so
    #: `plan.song_line_counts()` — which READS that band, by the M-106
    #: `n_lines == 0` idiom — went **17..55 (39 values) -> 22..55 (34)**.
    #: A seed's drawn length is uniform over that set, so every seed that
    #: was drawing near the old floor draws a longer song now, and a
    #: longer song draws a different section roster. This suite was the
    #: one the re-adoption sitting missed (`test_floor.py` was repinned
    #: in the same sitting), and it is the pin doing its job: a moved
    #: envelope is a question, and the question here has an answer.
    #:
    #: WHAT SURVIVED, WHICH IS THE EVIDENCE THE MOVE WAS NARROW: the
    #: sweep census is **35 admit / 5 zero over seeds 1-40, unmoved**,
    #: and seeds 1, 7 and 31 re-derive BYTE-IDENTICALLY (820224, 881280,
    #: 4176). The band moved the lengths and left those three rosters
    #: alone.
    #:
    #: ~~every zero failing at the OPENING~~ — **STRUCK, and this is a
    #: finding rather than a repin (doctrine 17 keeps the old text
    #: visible).** Under the old envelope all five zeros were opening
    #: refusals. Under this one, **seed 10 is a zero that collapses at
    #: POSITION 2, not at the opening**: its roster opens
    #: `[intro, false_ending]`, and `false_ending`'s only atom is RESOLVE
    #: while `intro`'s only atom is ESTABLISH — the
    #: RESOLVE-needs-a-prior-COMPLICATE clause §2 above encodes by hand,
    #: reached from the PLANNER'S OWN DICE for the first time. §2 proves
    #: the rule on a constructed shape; seed 10 is the same rule met in
    #: the wild, so it is pinned here as its own case and not folded in
    #: with the four opening refusals.
    #:
    #: Seed 4 CHANGED CLASS — it was the bridge-first zero and is now an
    #: eleven-section shape at 534,528 — so the bridge-first opening
    #: refusal is carried by seeds 21 and 39 now. Seed 4 keeps its row at
    #: the new value: a seed that crossed a class boundary once is
    #: exactly the seed worth watching cross back.
    #:
    #: REPINNED A THIRD TIME 2026-08-28 (`MISSING.md` M-52's close), AND
    #: THIS GENERATION'S CAUSE IS THE VOCABULARY, NOT THE ENVELOPE:
    #: `patter` entered `grid.SECTION_FUNCTIONS` as the 22nd function on
    #: its printed Ruddigore witness, `plan._CELLS` derives from the
    #: vocabulary, and a 22-cell grammar arithmetics EVERY body draw
    #: differently — measured, 60 of 60 seed patterns moved (against
    #: M-133's move, which left three rosters standing). What SURVIVED
    #: is the census: **35 admit / 5 zero over seeds 1-40, unmoved a
    #: second time**, across a fully remapped seed space — the ratio is
    #: a property of the grammar and the rules, not of which seeds carry
    #: which shapes.
    #: ~~the ratio is a property of the grammar and the rules~~ —
    #: STRUCK 2026-09-05 (`MISSING.md` M-239), and this is a finding, not
    #: a repin: the census has now moved under three consecutive
    #: envelopes (35/5 -> 36/4 -> **34/6 over seeds 1-40**, measured
    #: below), so the ratio is a property of the ENVELOPE as much as of
    #: the grammar. What held across five generations was the two-digit
    #: neighbourhood, not the number. The 2026-08-26 and 2026-08-28
    #: readings above stay as dated history of the sets they were taken
    #: over (doctrine 17).
    #: Every exemplar below is re-chosen from the new
    #: space: the opening refusals are seeds 9 (bridge-first), 25
    #: (false_ending-first) and 39 (tag-first, the one carrier that
    #: HELD); seed 28 is the RESOLVE-clause zero at position 2
    #: ([intro, false_ending, ...]); and seed 27 is NEW EVIDENCE the
    #: two-kinds claim undersold — it survives [intro, vamp] and dies at
    #: POSITION 3 on the same RESOLVE clause, a third depth nothing had
    #: yet witnessed from the planner's own dice. Seed 1's shape now
    #: carries `patter` itself.
    #: REPINNED A FOURTH TIME 2026-09-01 (`MISSING.md` M-193), AND THE
    #: CAUSE IS THE ENVELOPE AGAIN, FROM THE OTHER END: the `short` floor
    #: profile (50-150 tokens) joined, `song_line_counts()` went
    #: 22..55 -> {6..20} | {22..55}, and the planner's FILLABLE floor
    #: (`fillable_line_counts`, the totals a verse-chorus form can hold)
    #: went 22 -> 12, 34 -> 43 values. A seed's length is uniform over
    #: that set, so every seed re-dealt its LENGTH first and its roster
    #: after. MEASURED over seeds 1-40: **36 admit / 4 zero** — the
    #: census moved by ONE for the first time in four generations, and
    #: the direction is the one a wider, shorter envelope predicts
    #: (fewer sections, fewer places for a bridge or a false ending to
    #: open). Seeds 1 and 7 are BYTE-IDENTICAL a second time (924672,
    #: 456576): both drew lengths the old set also held, at the same
    #: stream position, so nothing downstream moved.
    #:
    #: REPINNED A FIFTH TIME 2026-09-05 (`MISSING.md` M-239) — HEADER TEXT
    #: ONLY, THE CAUSE IS THE ENVELOPE A THIRD TIME: the two
    #: fixed-percentile band rows (`song` 200-400 tokens, `short` 50-150)
    #: are SUPERSEDED by one LENGTH-CURVE profile, `lyric`, covering
    #: 4-3,245 tokens with thresholds that are curves in ln N; they keep
    #: their place in `PROFILES` with `superseded_by="lyric"` for their own
    #: drift checks and are never applied. `song_line_counts()` went
    #: ~~{6..20} | {22..55}, 49 values, one hole at 21~~ -> **1..447, 447
    #: values, NO hole**, and the planner's FILLABLE set went ~~12..55, 43
    #: values~~ -> **12..447, 436 values**, `ENVELOPE["total_lines"]`
    #: (12, 447). The default draw is uniform over 12..447 (measured
    #: median 201 lines over 40 seeds, against ~35 under 12..55), so every
    #: seed re-dealt its LENGTH first and its roster after, a fifth time.
    #: WHAT THAT COSTS THIS SUITE, SAID PLAINLY: the census and exemplars
    #: below, and §6's seed-31 pin, were MEASURED under the 12..55
    #: envelope and are not re-measured in this repin — they are readings
    #: of a set the floor no longer has. They are repinned by the worker
    #: who owns the re-sweep; this note is the disclosure that the
    #: question is open, not an answer to it (doctrine 17: the numbers
    #: that were true when written stay legible inside the strike).
    #:
    #: ~~THE EXEMPLARS, RE-CHOSEN FROM THE NEW SPACE: the opening
    #: refusals are seed 9 (bridge-first, HELD through the move) and
    #: seed 15 (SOLO-first — a kind no earlier generation witnessed:
    #: `solo` carries no ESTABLISH face, so a song cannot open on it);
    #: the RESOLVE-clause zeros at position 2 are seeds 30 ([intro,
    #: false_ending]) and 34 ([breakdown, false_ending]). **THE THIRD
    #: DEPTH IS GONE FROM THE DICE**: no seed in 1-100 collapses at
    #: position 3 under this envelope (measured: nine zeros, at 1 or 2),
    #: so seed 27's witness of 2026-08-28 is struck rather than replaced
    #: — the CLAUSE is unchanged and §2 proves it by hand; what the
    #: planner's own dice happen to reach is a property of the envelope,
    #: and this one does not reach three (doctrine 17 keeps the third
    #: depth legible as history). The four seeds that crossed a class
    #: boundary keep their rows at the new values, as before.~~
    #:
    #: THE RE-SWEEP THAT NOTE ASKED FOR, RUN 2026-09-05 (`MISSING.md`
    #: M-239) — THE PARAGRAPH ABOVE IS STRUCK IN FULL, AND NOT ONLY
    #: BECAUSE ITS NUMBERS AGED: swept at HEAD over seeds 1-100
    #: (`P.make_plan(s)` -> `N.count_lineups`, plus the collapse depth of
    #: every prefix), **NONE of the four exemplars it names is a
    #: zero-shape at all**: seed 9 draws 10,227,548,160 line-ups, seed 15
    #: 394,496, seed 30 44,308,800, seed 34 11,482,560. They are pinned
    #: below at those values as class-crossers rather than deleted.
    #:
    #: THE MEASURED ZERO CLASS, seeds 1-100: **21 zeros** — 4, 6, 19, 23,
    #: 24, 27, 41, 51, 52, 56, 67, 71, 77, 78, 79, 81, 82, 87, 88, 89,
    #: 100 (against the struck paragraph's "nine zeros, at 1 or 2").
    #: ~~THE THIRD DEPTH IS GONE FROM THE DICE~~ — **STRUCK: the third
    #: depth is BACK, and the dice now reach FIVE.** The full ladder,
    #: each rung pinned below: position 1 seeds 19 (`false_ending`-first),
    #: 24 (`tag`-first), 27 (`bridge`-first); position 2 seeds 77
    #: ([intro, false_ending]) and 89 ([vamp, false_ending]); position 3
    #: seed 23 ([intro, chorus, false_ending]) — seed 27's 2026-08-28
    #: witness of a third depth is RESTORED by a different seed, so that
    #: strike is itself struck; position 4 seed 6; position 5 seed 4,
    #: the deepest collapse any generation of this suite has witnessed
    #: from the planner's own dice.
    #:
    #: SEED 4 CROSSED BACK. The 2026-08-26 note pinned seed 4 at its new
    #: shape saying "a seed that crossed a class boundary once is exactly
    #: the seed worth watching cross back". It has: zero again, and it is
    #: the position-5 witness. The watch was worth keeping.
    #:
    #: A PREMISE REPAIR THE SWEEP FORCED, and the reason the struck
    #: paragraph's `solo` claim could never have been true: a WORDLESS
    #: opener makes the length-1 prefix count 0 without refusing
    #: anything. Measured: `count_lineups(["solo"]) == 0` and
    #: `count_lineups(["interlude"]) == 0`, but
    #: `count_lineups(["solo", "verse", "chorus"]) == 8` — `solo` carries
    #: NO atom at all, so it is not a function that "cannot open a song",
    #: it is a function that contributes no line-up until a sung section
    #: follows. **"SOLO-FIRST OPENING REFUSAL" HAS NO WITNESS AND IS NOT
    #: A KIND**: searched every zero-shape in seeds 1-300 by first
    #: function — `intro` 27, `false_ending` 9, `tag` 9, `bridge` 5,
    #: `chorus` 3, `vamp` 2, `hook` 1, `solo` 1 (seed 261) — and seed
    #: 261's depth-1 reading is exactly this artifact, not a refusal.
    #: The three position-1 exemplars pinned below are therefore chosen
    #: with SUNG openers whose every face is illegal at the opening
    #: (RESOLVE, JUDGE, TURN), which is the distinction §2 proves by hand.
    #: REPINNED 2026-09-05 (`MISSING.md` M-239) FROM THE RE-SWEEP ABOVE.
    #: Every one of the twelve rows moved. ~~seeds 1 and 7
    #: byte-identical~~ — **STRUCK: that run of two generations ends
    #: here.** Seed 1 goes ~~924672~~ -> 13,602,816 and seed 7 ~~456576~~
    #: -> 1,485,125,222,400; under M-193 both had drawn lengths the
    #: {6..20}|{22..55} set also held, and a 12..447 set holds neither
    #: draw at the same stream position. The old values stay legible
    #: here beside the new ones.
    historical_pins_2026_09_05 = {
        # shapes with line-ups. ~~1: 924672, 7: 456576, 31: 136448~~
        # (2026-09-01) -> re-derived 2026-09-05:
        1: 13602816, 7: 1485125222400, 31: 63232,
        # class-crossers, watched: the four seeds the struck 2026-09-05
        # paragraph called zeros are shapes — ~~9: 0, 15: 0, 30: 0,
        # 34: 0~~ -> measured
        9: 10227548160, 15: 394496, 30: 44308800, 34: 11482560,
        # class-crossers, watched from 2026-08-26/28: former zeros that
        # still draw a shape. ~~25: 19024, 39: 17056, 28: 13384960~~ ->
        25: 442368, 39: 15206400, 28: 90243072,
        # zeros refused AT THE OPENING, all three with SUNG openers whose
        # every face is illegal at position 1 (see the premise repair
        # above): false_ending-first (RESOLVE), tag-first (JUDGE),
        # bridge-first (TURN). ~~seed 27: 1866240~~ — seed 27 CROSSED
        # BACK into the zero class on this envelope.
        19: 0, 24: 0, 27: 0,
        # the RESOLVE-clause zeros at position 2
        77: 0, 89: 0,
        # position 3 — the depth the 2026-09-05 note struck as witnessed
        # by nothing, RESTORED by measurement
        23: 0,
        # positions 4 and 5, reached from the dice for the first time.
        # ~~4: 1664~~ — the seed the 2026-08-26 note said was worth
        # watching cross back has crossed back, at the deepest rung.
        6: 0, 4: 0,
    }
    # ~~Complete current 1..100 sweep: zero seeds 20,50,74,82,88~~ under
    # the bounded executable envelope (2026-09-08). REPINNED 2026-09-28:
    # the 31-line cap is deleted (owner ruling), so plans draw the whole
    # 12..463 envelope again and the rosters re-deal — seeds 1, 15 and 31
    # return exactly to their 2026-09-05 counts above. Measured 1..100:
    # sixteen zeros. Every historical exemplar keeps its current count and
    # every measured current zero is pinned; no moved class is discarded.
    # REPINNED 2026-10-27 (owner-approved plan, D7): the planner draws the
    # song's length ONCE and redraws only the shape, so a seed whose first
    # total used to be rejected now keeps it and re-deals its roster. The
    # pins are asked under `form="verse-chorus"` (the default form is now
    # `open`, which requires no function). Measured over seeds 1-100:
    # ~~sixteen zeros (2, 6, 13, 38, 41, 42, 52, 59, 60, 67, 69, 73, 75,
    # 81, 89, 95)~~ -> thirteen; ~~6: 0, 7: 26818560, 9: 6367248, 19: 7344,
    # 27: 8273920, 30: 97202617712640, 34: 226391040, 39: 798031872~~.
    # #676: only shapes repeating registry-once functions moved in this
    # 100-seed population. Keep every displaced shape as authored input;
    # their narrative meanings/counts must NOT change with generation policy.
    # Baseline d3abd8e34 -> candidate 9a449d93; the independent exhaustive
    # oracle below verifies counts rather than trusting a measured repin.
    displaced_shapes = {
        20: (
            "drop interlude prechorus chorus false_ending vamp build false_ending build chorus "
            "verse false_ending build interlude breakdown patter vamp build reprise build verse "
            "chorus coda",
            88020836352000),
        26: (
            "intro prechorus chorus reprise verse reprise turnaround bridge vamp prechorus "
            "chorus interlude verse coda",
            428318720),
        34: (
            "intro chorus reprise reprise patter vamp patter breakdown chorus bridge interlude "
            "drop chorus postchorus false_ending solo prechorus chorus verse prechorus chorus "
            "drop drop outro",
            499008090931200),
        41: (
            "intro false_ending turnaround reprise false_ending verse tag breakdown prechorus "
            "chorus postchorus prechorus chorus drop breakdown outro",
            0),
        48: (
            "intro prechorus chorus verse turnaround prechorus chorus prechorus chorus tag "
            "patter breakdown reprise interlude bridge solo turnaround build solo false_ending "
            "hook reprise outro",
            953218498560),
        53: (
            "intro tag chorus postchorus turnaround reprise interlude patter turnaround chorus "
            "postchorus chorus breakdown hook reprise false_ending interlude verse interlude "
            "coda",
            8222146560),
        56: (
            "solo false_ending prechorus chorus hook prechorus chorus drop build build chorus "
            "patter verse build bridge turnaround false_ending breakdown coda",
            0),
        59: (
            "tag verse breakdown drop prechorus chorus false_ending verse drop solo "
            "false_ending vamp turnaround prechorus chorus turnaround verse drop turnaround "
            "false_ending coda",
            0),
        79: (
            "intro interlude reprise prechorus chorus interlude tag breakdown verse reprise "
            "chorus solo chorus breakdown outro",
            47513600),
        87: (
            "intro breakdown prechorus chorus build verse patter build false_ending hook "
            "false_ending verse reprise prechorus chorus chorus chorus breakdown interlude "
            "interlude breakdown chorus turnaround verse",
            886728425472000),
        95: (
            "intro patter build false_ending chorus interlude vamp chorus postchorus reprise "
            "drop breakdown verse build hook breakdown false_ending tag chorus postchorus "
            "chorus postchorus vamp patter coda",
            50258171658240000),
        99: (
            "intro patter solo breakdown chorus postchorus verse bridge patter reprise drop "
            "chorus postchorus hook build reprise breakdown outro",
            269738803200),
    }
    for seed, (spelling, count) in displaced_shapes.items():
        shape = spelling.split()
        check(f"authored pre-676 shape {seed} retains its narrative count",
              N.count_lineups(shape) == enumerated_lineups(shape) == count)
    # Previously 13 zeros: 41, 56, 59 become positive; 20 becomes zero.
    # All 100 plans still ship. Zero story line-ups are not PlanRefused.
    # REPINNED 2026-11-13 (measured): the planner draws from all 22
    # functions (`refrain` and `burden` are ordinary sections, owner ruling),
    # so a 22-cell grammar re-deals every body draw, as it did when `patter`
    # entered. ~~ZEROS = (20, 38, 42, 52, 58, 60, 67, 73, 81, 86, 89)~~:
    # eleven zeros become nine; 4 and 56 become zero, 89 becomes positive.
    # The census over seeds 1-40 holds at 38 admit / 2 zero.
    # REPINNED 2026-11-15 (measured; owner's ruling that a bridge needs a
    # section before it): ~~ZEROS = (4, 12, 56, 62, 67, 73, 82, 85, 94)~~.
    # Seeds 56, 73 and 82 each OPENED ON A BRIDGE, which is why they counted
    # zero; the planner refuses that pattern now and re-deals them, and all
    # three are positive. No other seed in 1-100 changes shape. Their old
    # shapes stay below as authored input (`BRIDGE_FIRST`).
    # REPINNED 2026-11-16 (stage 4, measured; owner's ruling that any
    # section but intro, outro and coda may be dealt any number of times):
    # ~~ZEROS = (4, 12, 62, 67, 85, 94)~~. The pattern draw keeps draws it
    # used to throw away, so every seed's stream re-deals. Fifteen zeros
    # now, more than before: a false_ending (a RESOLVE) may come twice and
    # opens or follows early more often. The six old zeros are positive
    # now and stay pinned with their new counts.
    # REPINNED 2026-11-19 (the 150-line writing cap, John, #902; measured):
    # a new song is planned with at most 150 lines, so the length draw's
    # equal odds run over fewer totals and every seed re-deals its length
    # first and its roster after. ~~ZEROS = (11, 13, 19, 24, 28, 29, 36, 38,
    # 39, 50, 59, 65, 77, 83, 90)~~: fifteen zeros become ten. Thirteen of
    # the stage-4 zeros are positive now and stay pinned with their new
    # counts; 28 and 38 stay zero. Seed 82, a former bridge-first zero that
    # stage 4 made positive (~~82:3242437115904~~), is a zero again, at the
    # eighth section. Every other pin moved: ~~1:2825912320, 6:1762983936,
    # 7:37995520, 9:9565051879776593997987840, 15:34800, 23:11600,
    # 25:5324800, 27:1475592192, 30:2234880, 31:246016,
    # 34:466228598538240, 89:66060288, 41:276480, 56:2396160,
    # 73:195969024, 4:199437189120, 12:3833856, 62:768, 67:2722332672,
    # 85:231824424960000, 94:363134976~~.
    # REPINNED 2026-11-21 (bug hunt F23, John approved; measured): the
    # joint gate now reads each verbatim copy as the line it copies, so a
    # plan whose copy is bound by two groups on one word is refused and the
    # seed redraws (disclosed in `choices.seed_redraw`). Measured over
    # seeds 1-100 against the tree before it: ten seeds moved, every one by
    # that check. 3, 12, 18, 32, 64, 70, 84, 96 and 100 each drew a copy
    # like that and redraw now; 61, a redraw already, finds its old
    # candidate refused for the same reason and takes the next one.
    # ~~ZEROS = (20, 28, 38, 48, 64, 79, 81, 82, 97, 100)~~: 64 and 100 are
    # positive now and stay pinned with their new counts, and 96, never
    # pinned, is a zero, so ten zeros become nine. ~~12:3568640~~.
    # REPINNED 2026-11-22 (bug hunt F21; the owner's ruling that these
    # groups may run to five; measured over seeds 1-100): one seed moved.
    # Seed 7's first draw now deals a run-on group whose last member needs
    # two more syllables on line 18 than its grid holds, so the joint gate
    # refuses it (OVERHANG_EXCEEDS_SPAN) and the seed redraws, disclosed in
    # `choices.seed_redraw`. ~~7:513802240~~. The nine zeros hold.
    # REPINNED 2026-11-23 (owner's ruling: a rhyme tie inside a line is
    # named at a word as often as real sung lines have a word there, up to
    # word 22; measured): ~~ZEROS = (20, 28, 38, 48, 79, 81, 82, 96,
    # 97)~~. A seed's first draw deals its roster before its word places,
    # so no first draw's roster moved; what moved is which first draws the
    # copy check (F23) refuses. Seed 38's first draw now puts two groups on
    # the last word of line 95 and its verbatim copy, line 114, so it is
    # refused and redraws to a positive count, and nine zeros become
    # eight. Seed 12's first draw is no longer refused, so it keeps the
    # count it had before F23 (~~12:30283776~~). No other pin moved.
    # MERGED 2026-11-24 (main 4def4c3f77 into this branch; measured over
    # seeds 1-100 on the merged tree): the two changes compose, and each
    # moved seed was moved by one of them. F21 moved seed 7
    # (~~7:513802240~~ -> 812160). The word places up to word 22 moved
    # seeds 38 and 12: 38 redraws to a positive count and leaves the
    # zeros, and 12 keeps its count from before F23 (~~12:30283776~~).
    # The merged tree has eight zeros, the tuple below, and no other pin
    # moved.
    # NO SEED-PINNED COUNTS (2026-12-07). Every table below that held the
    # exact line-up count, zero set or collapse depth AT A NAMED SEED was
    # re-measured at each change to the draw (the history above), and the
    # draw moved again: the whole-song rhyme kind and the four-line stanza
    # size left the planner (owner's rulings, "Remove the setting", "Remove
    # the assumption"), so every seed deals another shape. What those pins
    # stood for is stated now as a property of the 100-seed sweep, read off
    # the sweep itself: a count is the shape's and re-derives, the counter
    # tells shapes apart, the zeros collapse at the opening and later, and
    # a later collapse is a RESOLVE with nothing before it to COMPLICATE.
    # ~~ZEROS = (20, 28, 48, 79, 81, 82, 96, 97)~~ and ~~pins = {1: 9635328,
    # ... 38: 4751360, **zeros}~~ (the 2026-11-24 table) are struck.
    _struck_pins = {1:9635328, 6:32747520, 7:812160,
            9:5865799680,
            15:15257600, 23:3533517619200, 25:21307392000, 27:221184,
            30:5548032,
            31:384, 34:1847350886400, 89:29952,
            41:37995520,
            56:59904, 73:29696,
            4:1159004160, 12:3568640, 62:26726400, 67:245760,
            85:4313088, 94:6311936,
            # the stage-4 zeros that are positive under the cap
            11:10416036145161830400, 13:483065856, 19:76288, 24:100352,
            29:100352, 36:1010974720, 39:239616, 50:62400610959360000,
            59:17599692800, 65:8759624991768576000, 77:228864,
            83:63311576039424000, 90:3070080,
            # the two cap zeros the copy check (F23) redraws
            64:3561323038801920, 100:11197440,
            # the zero the copy check redraws under the measured word places
            38:4751360}
    del _struck_pins, historical_pins_2026_09_05
    # A SEED THE JOINT GATE REFUSES FOR `NO_FREE_WORD` ALONE HAS NO PLAN
    # (2026-10-21). Under the owner's equal-weight beat draw a two-beat line
    # can leave a line one slot with a rhyme bound on it, and seed 55 now
    # draws one; the roster is drawn BEFORE the meter, so every other seed's
    # count is unchanged, and seed 55 was neither a zero nor a pin. It is
    # left out of the denominator and named; any other refusal still raises.
    sweep, refused, shapes = {}, [], {}
    for seed in range(1, 101):
        try:
            fns = [section["function"]
                   for section in P.make_plan(seed, form="verse-chorus")["sections"]]
        except P.PlanRefused as exc:
            if set(re.findall(r"^  L\d+ (\w+): ", str(exc), re.M)) \
                    != {"NO_FREE_WORD"}:
                raise
            refused.append(seed)
            continue
        shapes[seed] = fns
        sweep[seed] = N.count_lineups(fns)
    # THE SKIP IS PINNED, not open-ended (3PO 6346083397): ~~exactly seed
    # 55 refuses here~~ — since option (b) (2026-10-22) a draw the joint gate
    # refuses is redrawn, so NO seed refuses and the denominator is all 100
    # again; any refusal fails this check.
    # REPINNED 2026-11-19 (the 150-line writing cap): ~~exactly fifteen
    # zero shapes, nine of them among the first forty (31 positive)~~.
    # REPINNED 2026-11-21 (bug hunt F23): ~~exactly ten zero shapes~~;
    # 64 and 100 redraw to positive counts, 96 redraws to a zero, and the
    # first forty keep their three.
    # REPINNED 2026-11-23 (the measured word places): ~~exactly nine zero
    # shapes, three of them among the first forty~~ (~~37 positive~~);
    # seed 38 redraws to a positive count.
    ZEROS = tuple(seed for seed, count in sorted(sweep.items()) if count == 0)
    # ~~exactly eight zero shapes, two of them among the first forty~~
    # (2026-12-07, see the note above): the counter tells shapes apart,
    # so the sweep holds both kinds, and most shapes admit a story.
    check("the 100-seed denominator plans every seed and the counter tells "
          "shapes apart: some shapes count zero, and more than half count "
          "more than zero",
          len(sweep) == 100 and refused == [] and ZEROS
          and sum(count > 0 for count in sweep.values()) > 50,
          f"{len(sweep)} plans of 100 seeds; zeros {list(ZEROS)}; refused "
          f"NO_FREE_WORD: {refused or 'none'}")
    check("each seed re-plans to the same shape, so its count is the "
          "shape's: the same seed gives the same count",
          all([s["function"] for s in
               P.make_plan(seed, form="verse-chorus")["sections"]]
              == shapes[seed] for seed in sorted(shapes)[::10]))
    from quality.grid import SECTION_FUNCTIONS
    once = {fn for fn, spec in SECTION_FUNCTIONS.items()
            if spec.recurrence == "once"}
    check("all 100 generated shapes honor registry once and verse-chorus form",
          len(shapes) == 100 and all(
              all(shape.count(fn) <= 1 for fn in once)
              and "verse" in shape and shape.count("chorus") >= 2
              for shape in shapes.values()))
    check("every generated count agrees with exhaustive legal atom/seam enumeration",
          all(sweep[seed] == enumerated_lineups(shape)
              for seed, shape in shapes.items()))
    # REPINNED 2026-11-16 (stage 4): ~~each displaced shape violated once~~.
    # Each repeated a row that was "once" until stage 4 and is "open" now,
    # so none of them breaks the table today: each repeats a row the table
    # marks "open", none repeats a row it marks "once", and each seed now
    # deals another shape. The rows are read from the table.
    check("each displaced shape repeats a row that is open now, none "
          "repeats a row that is once now, and each seed deals another shape",
          all(any(spelling.split().count(fn) > 1
                  and SECTION_FUNCTIONS[fn].recurrence == "open"
                  for fn in set(spelling.split()))
              and not any(spelling.split().count(fn) > 1 for fn in once)
              and shapes[seed] != spelling.split()
              for seed, (spelling, _) in displaced_shapes.items()))
    #: The claim above is only worth making if the KINDS of zero are
    #: actually distinguishable, so the position is asserted rather than
    #: described: an opening refusal collapses at prefix length 1, and
    #: the two RESOLVE-clause zeros do not — at DIFFERENT depths.
    def collapse_at(seed):
        fns = [s["function"] for s in P.make_plan(seed, form="verse-chorus")["sections"]]
        return next((k for k in range(1, len(fns) + 1)
                     if N.count_lineups(fns[:k]) == 0), None)
    #: REPINNED 2026-09-05 (`MISSING.md` M-239), AND THE CHECK IS
    #: STRONGER THAN THE ONE IT REPLACES, NOT WEAKER: it asserted two
    #: depths over four seeds by naming each; it now asserts the WHOLE
    #: LADDER as one exact mapping. ~~at[9] == 1 and at[15] == 1 and
    #: at[30] == 2 and at[34] == 2~~ — struck because none of those four
    #: seeds is a zero any more (`collapse_at` returns None for all four,
    #: which is how the stale pin announced the move). The seeds below
    #: are chosen from the seeds 1-100 sweep recorded in the header, one
    #: per measured rung, NOT from whichever seed happened to pass; and
    #: the position-1 rung deliberately excludes rosters that open on a
    #: wordless section, whose length-1 prefix counts 0 for a reason that
    #: is not a refusal (the premise repair in the header).
    at = {seed: collapse_at(seed) for seed in ZEROS}
    # REPINNED 2026-10-27 (D7's single length draw): no seed in 1-100
    # collapses at the fourth section now (~~69: 4, 95: 4~~); that depth is
    # covered by the declared shapes below.
    # REPINNED 2026-11-13 (the 22-function roster): no seed in 1-100
    # collapses at the second section now (~~20: 2~~); that depth joins the
    # declared shapes below. Seed 12 opens on a wordless `solo`, whose
    # length-1 prefix counts 0 for a reason that is not a refusal.
    # REPINNED 2026-11-16 (stage 4): ~~{4: 1, 12: 1, 62: 1, 67: 1, 85: 1,
    # 94: 3}~~. The fifteen zeros now collapse at every depth from 1 to 6.
    # REPINNED 2026-11-19 (the 150-line writing cap): ~~{11: 5, 13: 2,
    # 19: 1, 24: 3, 28: 3, 29: 2, 36: 6, 38: 4, 39: 1, 50: 5, 59: 1, 65: 1,
    # 77: 1, 83: 1, 90: 6}~~. The ten zeros collapse at the first, second,
    # third, sixth and eighth sections; no seed in 1-100 collapses at the
    # fourth or fifth now, and the declared shapes below cover those depths.
    # REPINNED 2026-11-21 (bug hunt F23): ~~64: 6, 100: 2~~; both redraw
    # and are positive now, and 96 redraws to a zero at the third section.
    # 38 still collapses at the sixth section and 97 at the second, so
    # every depth the check names keeps a seed.
    # REPINNED 2026-11-23 (the measured word places): ~~38: 6~~ and ~~at
    # the second, third, sixth and eighth sections~~. Seed 38 redraws and
    # is positive now, so no seed in 1-100 collapses at the sixth section;
    # its old zero was a RESOLVE with nothing before it to COMPLICATE, and
    # the declared shapes below now cover that depth too.
    # ~~at == {20: 1, 28: 3, 48: 3, 79: 1, 81: 1, 82: 8, 96: 3, 97: 2}~~
    # (2026-12-07): the kinds are told apart by what the sweep holds. Every
    # zero collapses at some section, after a prefix that counts more than
    # zero, and the sweep holds a collapse at the opening and a later one.
    check("actual current zeros distinguish opening refusals from refusals "
          "at a later section",
          all(at[seed] is not None
              and (at[seed] == 1
                   or N.count_lineups(shapes[seed][:at[seed] - 1]) > 0)
              for seed in ZEROS)
          and 1 in at.values() and any(k > 1 for k in at.values()),
          at)
    # THE THREE SHAPES THE BRIDGE RULE DISPLACED, KEPT AS AUTHORED INPUT
    # (2026-11-15). Each opened on a bridge and the story layer already
    # counted it zero at the first section; the placement check refuses the
    # same thing now, so the planner no longer deals it.
    from quality.grid import placement_findings
    BRIDGE_FIRST = {
        56: "bridge vamp verse prechorus chorus hook chorus outro",
        73: "bridge build drop chorus postchorus verse burden reprise refrain "
            "breakdown chorus postchorus verse burden",
        82: "bridge drop tag chorus postchorus breakdown hook breakdown chorus "
            "postchorus hook chorus postchorus prechorus chorus patter verse "
            "solo build hook breakdown coda",
    }
    check("the three displaced bridge-first shapes still count zero at the "
          "first section, the placement check refuses each, and no seed in "
          "1-100 opens on a bridge",
          all(N.count_lineups(sp.split()) == 0
              and N.count_lineups(sp.split()[:1]) == 0
              and ("SECTION_AT_EDGE", 0) in [(c, i) for c, i, _ in
                                             placement_findings(sp.split())]
              and shapes[seed] != sp.split()
              for seed, sp in BRIDGE_FIRST.items())
          and not any(shape[0] == "bridge" for shape in shapes.values()),
          {seed: shapes[seed][:2] for seed in BRIDGE_FIRST})
    # ~~seed 94~~ -> seed 28 (2026-11-16, stage 4): seed 94 is positive
    # now; seed 28 is a depth-3 zero of the same kind.
    # The kinds are read from `N.FUNCTION_ATOMS`: the third section can
    # only RESOLVE, and neither section before it can COMPLICATE.
    # ~~seed 28~~ (2026-12-07): the witness is every zero of the sweep that
    # collapses past the opening, and there is at least one.
    later = [seed for seed in ZEROS if at[seed] > 1]
    check("a zero past the opening is RESOLVE without prior COMPLICATE",
          later and all(
              N.FUNCTION_ATOMS[shapes[seed][at[seed] - 1]] == ("RESOLVE",)
              and not any("COMPLICATE" in N.FUNCTION_ATOMS[f]
                          for f in shapes[seed][:at[seed] - 1])
              for seed in later)
          and N.count_lineups(["build", "false_ending"]) > 0,
          {seed: shapes[seed][:at[seed]] for seed in later})
    check("former zero 56 starts wordless; its old depth 1 was not a sung refusal",
          displaced_shapes[56][0].split()[:2] == ["solo", "false_ending"]
          and N.FUNCTION_ATOMS["solo"] == ()
          and N.count_lineups(["solo", "false_ending"]) == 0
          and N.count_lineups(["solo", "build", "false_ending"]) > 0)
    # The old seeded depth 3/4/5 exemplars no longer belong to the zero class.
    # Keep the actual semantic clauses covered at each missing depth with
    # declared shapes and positive controls, rather than claiming dice saw it.
    # REPINNED 2026-11-23: ~~depths 2 to 5~~; depth 6 joins them, because
    # seed 38, its last seeded witness, redraws to a positive count.
    for depth in (2,3,4,5,6):
        shape = ["intro"] + ["chorus"] * (depth-2) + ["false_ending"]
        check(f"declared depth {depth} has a legal prefix, refuses RESOLVE "
              "without COMPLICATE, and admits after an actual build",
              N.count_lineups(shape[:-1]) > 0 and N.count_lineups(shape) == 0
              and N.count_lineups(shape[:-1] + ["build", "false_ending"]) > 0
              and N.count_lineups(shape[:-1] + ["verse"]) > 0)


def test_the_wired_draw():
    print("\n6. the wired half — the planner plays the joker card "
          "(M-121), entropy last, declared-silences-drawn")
    import random
    from quality import plan as P
    pl = P.make_plan(31, form="verse-chorus")
    # REPINNED 2026-08-25 under M-122 and again under M-123: each gate
    # widening changes some group's ACCEPTED pool, and a moved pool
    # moves that group's randrange and every draw downstream, so these
    # pins legitimately move whenever the conjunction gate learns a new
    # rule. The banked crooked_waltz mandate is NOT held by HEAD's dice
    # and never was — it lives in the song's own recorded log and
    # blueprint (songs/crooked_waltz.log.tsv, .blueprint.json), which
    # is what a bank is FOR. What this check holds is that the draw is
    # a stable pin at all, and that shape-entropy-before-relation-
    # entropy still reads (test_plan §14 holds the shape half).
    #
    # REPINNED A THIRD TIME 2026-08-26 (`MISSING.md` M-133), AND THIS
    # MOVE HAS A DIFFERENT CAUSE FROM THE TWO ABOVE — NOT A GATE, THE
    # ENVELOPE. The M-131 song-profile re-adoption took the band's `lo`
    # from 150 to 200 tokens, so `song_line_counts()` went 17..55 ->
    # 22..55 and its FLOOR rose by five lines. **Seed 31 was drawing
    # that floor**: measured either side, its `total_lines` goes
    # **17 -> 22** while its section roster is BYTE-IDENTICAL
    # (intro, chorus, postchorus, verse, coda). More lines is more
    # binding sites, so its cover goes **281 -> 413 groups** carrying
    # **16 -> 27 relation labels**, and a different number of draws off
    # the same seed is a different sequence of draws.
    # THAT SPLIT IS THE INTERESTING PART AND IS ASSERTED BELOW RATHER
    # THAN NARRATED: the narrative layer reads the FUNCTION ROSTER, the
    # relation layer reads the GROUPS, and under M-133's move this seed
    # moved the second without moving the first.
    #
    # REPINNED A FOURTH TIME 2026-08-28 (`MISSING.md` M-52's close), and
    # THIS time both layers moved together, because the cause is
    # upstream of both: `patter` made the cell grammar 22 cells and
    # every body draw re-arithmetics, so seed 31's ROSTER itself changed
    # (intro, verse, prechorus, chorus, reprise, coda — six sections
    # against the old five) and everything downstream follows. Its
    # length still draws the SONG band's floor — the one coordinate of
    # this seed that held through both generations, asserted below as
    # the floor and not as a literal.
    #
    # REPINNED A FIFTH TIME 2026-08-29 (`MISSING.md` M-171), and the
    # cause is the PARTICIPATION BOUND: `line_binding_ceiling` had been
    # capping BOUND WORDS by the density band's SYLLABLE floor (a unit
    # error, the M-81(B) species), and the repair caps it at the floor
    # minus `WORDS_LEFT_FREE`. Every line's participation pool shrank,
    # so `want`'s randint range moved on the first line and every draw
    # downstream re-dealt: seed 31's cover goes 388 -> 359 groups and
    # 22 -> 19 schema labels, with the ROSTER and the whole narrative
    # draw (mode, 16768 line-ups, atoms, junctions) BYTE-IDENTICAL —
    # the same layer split as the third repin, moved from the other
    # side. The sharpest new fact is pinned first: label A now draws
    # the BARE DEFAULT, so it has no relations entry at all, and a
    # KeyError on "A" is exactly how the stale pin announced this move.
    #: REPINNED A SEVENTH TIME 2026-09-01 (`MISSING.md` M-193), and the
    #: cause is the ENVELOPE from the other end: the `short` floor
    #: profile took the planner's fillable floor 22 -> 12 lines and the
    #: set 34 -> 43 values, so seed 31 — which had drawn the floor through
    #: two generations — draws **24** now, and with the length every
    #: layer re-dealt: roster (drop, reprise, chorus, postchorus,
    #: turnaround, chorus, postchorus, verse, outro — nine sections),
    #: cover 359 -> 235 groups, labels 20 -> 12, and the four named
    #: draws all moved (A perfect rhyme where it was bare, D family
    #: rhyme, F Scots vowel-length rhyme, J cluster consonance). The
    #: layer-split reading the third and fifth repins made cannot be
    #: made here: a length move is upstream of BOTH layers, and the
    #: check below says so by asserting the length rather than the floor.
    #: REPINNED AN EIGHTH TIME 2026-09-05 (`MISSING.md` M-239), AND THE
    #: ENVELOPE ANSWERED THE QUESTION THE CHECK'S OWN TEXT ASKS: the
    #: `lyric` length-curve profile took the fillable set 12..55 -> 12..447,
    #: seed 31's length re-dealt 24 -> 18, and a length move is upstream
    #: of every layer, so all four named draws moved together.
    #: ~~A perfect rhyme, D family rhyme, F Scots vowel-length rhyme,
    #: J cluster consonance~~ (2026-09-01) -> **A FAMILY rhyme, D
    #: PARARHYME, F RIME RICHE, J MONAI** (measured 2026-09-05).
    # 2026-09-08 supersedes the historical M-239 draw above: same exact
    # causal pin, measured after the executable work/capacity admission repair.
    #: REPINNED 2026-09-18 (`MISSING.md` M-120, RULED under the owner's
    #: delegation): ONE coordinate moves and it is the one the ruling aims
    #: at. `F` drew `cluster consonance / skothending span`, which is a real
    #: relation and is NOT audible as rhyme at a line end; `F`'s group is
    #: end-bound, so the narrowed pool no longer offers it and the label
    #: falls to the bare default. `A` and `D` are untouched, and `J` was
    #: already bare. This pin moving is the ruling working, not drift: a
    #: seed whose line ends stop being organised by a relation nobody hears
    #: is the entire point, and the M-120 entry's own before/after table
    #: records the same movement over seeds 1-40 (inaudible 87 -> 0, bare
    #: 20 -> 54).
    #: REPINNED 2026-09-22 (N relations per pair): THE PLANNER DRAWS NO
    #: RELATION. Every group is judged against every coarse relation and
    #: every registry schema, so seed 31 carries no per-group label at all
    #: (was A head rhyme, D pararhyme, F/J bare) and the choice record says
    #: why. Measured: lines 12, 79 groups, 0 labels; the narrative draw
    #: (34112 line-ups, 7 atoms, 6 junctions) held.
    #: REPINNED 2026-10-27 (owner-approved plan, D1): THE PLANNER DRAWS ONE
    #: TYPE PER GROUP again, equal odds over the eligible set, so every
    #: group of seed 31 carries a label and the choice record says how it
    #: was drawn.
    check("seed 31 draws one type per group: every group carries a label "
          "and the choice record says each was drawn with equal odds",
          len(pl["relations"]) == len(pl["groups"].split(";"))
          and pl["choices"]["relations"]["chosen_from"].startswith(
              "one type per group, equal odds"),
          {"relations": pl["relations"],
           "chosen_from": pl["choices"]["relations"]["chosen_from"][:60]})
    #: REPINNED A SIXTH TIME 2026-08-30 (`MISSING.md` M-174), and this move
    #: is the NARROWEST of the six, which is itself the reading: the
    #: overhang filter refuses a self-contradicting group its RELATION, not
    #: its existence, so seed 31's cover is BYTE-IDENTICAL at 359 groups and
    #: only the label count moves, 19 -> 20. The three named draws (A bare,
    #: D consonance, F pararhyme, J perfect rhyme) all held through it.
    #: REPINNED AN EIGHTH TIME 2026-09-18 (M-120): the LABEL COUNT moves
    #: 8 -> 6 and nothing else does. Lines stay 12 and the cover stays
    #: BYTE-IDENTICAL at 79 groups, because the narrowing changes which
    #: relation an end-bound group draws and never whether the group
    #: exists. Two labels whose groups are end-bound drew a relation
    #: inaudible at a line end and now carry the bare default, which is
    #: recorded as no entry at all.
    #: REPINNED 2026-09-28: the 31-line cap is deleted (owner ruling), so
    #: seed 31 draws 18 lines again instead of the capped floor 12; its
    #: groups spelling is ~~272~~ characters and it still carries no label.
    #: REPINNED 2026-10-04 (measured): the planner ties rhymes only at line
    #: ends (owner's ruling), so the mid-line bindings leave the spelling:
    #: 272 -> 29 characters; lines and labels do not move.
    #: REPINNED 2026-10-21 (measured): the beat count is drawn under the
    #: owner's equal-weight default (`plan.beats_weights`), so seed 31's
    #: meter re-deals (~~4/2~~ 11/2) and the end groups with it:
    #: ~~'1,3,4,6;2,7;12,13,14,15;17,18'~~ -> '1,2,4,5;3,7;13,14;17,18',
    #: 29 -> 23 characters; lines, labels and the narrative draw do not
    #: move (the roster is drawn before the meter).
    #: REPINNED 2026-10-27 (D1, D3): each group's type places its members,
    #: so the spelling carries in-line places again: 23 -> 29 characters
    #: ('2,4;1,5;3,7;13,14;17.T3,18.T4') and 0 -> 5 labels; the lines and the
    #: narrative draw do not move (the types draw on a stream of their own).
    #: REPINNED AGAIN 2026-10-27 (measured): a line-final member is spelled
    #: `N.endword` (`plan.fit_type`, one declared pair per group at grade
    #: time), and the eligible set is 31 types under rule (e), so the draw
    #: re-deals: 29 -> 81 characters
    #: ('1.endword,2.endword,4.endword,5.endword;6,7;13.endword,14.endword;
    #: 17.head,18.head') and 5 -> 4 labels; lines and the narrative draw do
    #: not move.
    #: REPINNED 2026-11-13 (measured, the 22-function roster): seed 31's
    #: roster re-deals to [intro, chorus, verse, verse, prechorus, chorus,
    #: coda], so the cover moves with it: 81 -> 125 characters and 4 -> 5
    #: labels; the line count holds at 18.
    #: REPINNED 2026-11-19 (the 150-line writing cap, John, #902; measured):
    #: the length draw runs over fewer totals, so seed 31 re-deals its
    #: length ~~18~~ -> 15 and its roster to [verse, burden, chorus, chorus,
    #: outro]; the cover moves with it: ~~125~~ -> 45 characters and ~~5~~ ->
    #: 3 labels.
    # ~~seed 31 draws 15 lines, a 45-character groups spelling and 3
    # labels~~ (2026-12-07): no count is pinned at a seed (section 5's
    # note). The plan's own parts agree instead.
    check("seed 31's plan agrees with itself: one line slot per line, and "
          "a group spelling for its labels to name",
          pl["total_lines"] == len(pl["line_slots"]) and pl["groups"],
          f"lines {pl['total_lines']}, slots {len(pl['line_slots'])}, "
          f"groups {len(pl['groups'])}, labels {len(pl['relations'])}")
    nar = pl["narrative"]
    #: REPINNED 2026-09-05 (M-239) WITH THE LENGTH: seed 31's roster is
    #: [intro, prechorus, chorus, prechorus, chorus, verse, outro] — SEVEN
    #: sections against the old nine, and every one of them SUNG, so the
    #: atom count equals the section count here where it did not before
    #: (the old nine carried one wordless section: 8 atoms, 7 junctions).
    #: ~~lineups 136448, 8 atoms, 7 junctions~~ -> 63232, 7, 6.
    #: REPINNED 2026-11-19 (the 150-line writing cap): the five-section
    #: roster above is every one sung: ~~lineups 246016, 7 atoms, 6
    #: junctions~~ -> 384, 5, 4.
    check("the collapse is RECORDED: mode drawn, the exact line-up "
          "count disclosed, one atom per sung section, one junction "
          "per seam", nar["mode"] == "drawn"
          # ~~384, 5 atoms, 4 junctions~~ (2026-12-07): read off the shape.
          and nar["lineups"] == N.count_lineups(
              [sec["function"] for sec in pl["sections"]]) > 0
          and len(nar["atoms"]) == sum(
              1 for sec in pl["sections"] if N.FUNCTION_ATOMS[sec["function"]])
          and len(nar["junctions"]) == len(nar["atoms"]) - 1,
          {"mode": nar["mode"], "lineups": nar["lineups"],
           "atoms": len(nar["atoms"]), "junctions": len(nar["junctions"])})
    check("the drawn line-up VALIDATES under the one shared validator",
          N.validate_lineup([sec["function"] for sec in pl["sections"]],
                            nar["atoms"], nar["junctions"]) == [])
    check("the draw is deterministic with the seed",
          P.make_plan(31, form="verse-chorus")["narrative"] == nar)
    # REPINNED 2026-11-14 (#671 A1-A2): the brief used to gloss each atom
    # and junction in writer's words, a steer no grader backs. It carries
    # the drawn triples as data now, tagged as a record that is not graded.
    _rec = next((l for l in pl["writer_brief"].splitlines()
                 if l.startswith(P.STORY_RECORD_TAG)), "")
    check("the brief carries the story plan as its own triples, tagged as a "
          "record the draft's meaning is not graded against, and no gloss "
          "of what a section must mean",
          json.loads(_rec[len(P.STORY_RECORD_TAG):] or "{}") == {
              "mode": "drawn", "atoms": nar["atoms"],
              "junctions": nar["junctions"]}
          and "keeps returning" not in pl["writer_brief"]
          and "enters from" not in pl["writer_brief"], _rec[:200])
    #: SEED 4 -> SEED 11 (M-133) -> SEED 9, 2026-08-28 (M-52's close):
    #: each vocabulary or envelope move re-deals which seed draws a
    #: zero-shape, and the carrier is re-chosen from the measured zero
    #: class each time (seed 9 is the bridge-first opening refusal
    #: under the 22-function grammar). The check itself is unchanged —
    #: what a zero-shape must do is disclose and still ship a sound
    #: plan, whichever seed draws one.
    #: SEED 9 -> SEED 27, 2026-09-05 (`MISSING.md` M-239): ~~seed 9 is
    #: the bridge-first opening refusal~~ — struck, seed 9 draws
    #: 10,227,548,160 line-ups under this envelope and is no longer a
    #: zero of any kind, so the check would have had no zero-shape to
    #: make its point on. The carrier is re-chosen from the seeds 1-100
    #: sweep recorded in §5's header rather than from the first seed that
    #: passes: seed 27 is a bridge-first opening refusal there (roster
    #: opens `[bridge, turnaround, ...]`, collapse depth 1), the SAME
    #: kind seed 9 carried, so the sentence beside the check still
    #: describes what it measures.
    # ~~seed 20~~ -> seed 89 (2026-09-28): the current sweep's sung
    # false-ending opening refusal (roster opens false_ending, prechorus,
    # chorus; collapse depth 1).
    # ~~seed 89~~ -> seed 4 (2026-11-13, the 22-function roster): the same
    # kind, a sung false-ending opening refusal (roster opens false_ending,
    # solo, bridge; collapse depth 1).
    # ~~seed 4~~ -> seed 19 (2026-11-16, stage 4): the same kind, a sung
    # false-ending opening refusal (roster opens false_ending, tag, verse;
    # collapse depth 1).
    # ~~seed 19~~ -> found by its property (2026-11-19, the 150-line writing
    # cap re-dealt seed 19 to a shape): the first seed in 1-100 whose roster
    # opens on false_ending and whose roster the counter itself counts zero,
    # the same kind each earlier carrier was. Measured: seed 20.
    def _roster(seed):
        return [s["function"] for s in P.make_plan(seed, form="verse-chorus")["sections"]]
    zero_seed = next(seed for seed in range(1, 101)
                     if (r := _roster(seed))[0] == "false_ending"
                     and N.count_lineups(r) == 0)
    pzero = P.make_plan(zero_seed, form="verse-chorus")
    check("a zero-shape seed DISCLOSES and still ships: mode none, "
          "lineups 0, the brief's story record reads mode none (#671 A3), "
          "and the sound plan is intact",
          pzero["narrative"]["mode"] == "none"
          and pzero["narrative"]["lineups"] == 0
          and P.STORY_RECORD_TAG + '{"mode": "none"}'
          in pzero["writer_brief"]
          and "meaning axis" not in pzero["writer_brief"] and pzero["groups"])
    lu = {"atoms": nar["atoms"], "junctions": nar["junctions"]}
    pd = P.make_plan(31, form="verse-chorus", narrative=lu)
    check("a DECLARED line-up is carried, never resampled",
          pd["narrative"]["mode"] == "declared"
          and pd["narrative"]["atoms"] == nar["atoms"])
    try:
        bad = {"atoms": [[a[0], a[1], "TURN"] for a in nar["atoms"]],
               "junctions": nar["junctions"]}
        P.make_plan(31, form="verse-chorus", narrative=bad)
        check("an illegal declared line-up refuses", False, "accepted")
    except P.PlanRefused:
        check("an illegal declared line-up REFUSES at plan time, while "
              "the writer is still holding the declaration", True)
    poff = P.make_plan(31, form="verse-chorus", narrative="off")
    check("narrative='off' silences the layer and moves nothing else",
          poff["narrative"]["mode"] == "off"
          and poff["relations"] == pl["relations"]
          and poff["groups"] == pl["groups"])
    import subprocess
    HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    off = subprocess.run(
        [sys.executable, "lyric_harness.py", "plan", "--seed=31", "--form=verse-chorus",
         "--narrative=off"], cwd=HERE, capture_output=True, text=True)
    # The declared strings are SPELLED FROM SEED 31's OWN DRAWN LINE-UP
    # (2026-09-01: the literal re-spelled at each repin went stale on
    # every envelope move, so it is derived now — the check's subject, the
    # SPELLING is reachable, does not depend on which legal line-up is
    # declared, and the drawn one is legal by construction). The illegal
    # declaration puts TURN on the first sung section, which the
    # validator refuses by name whatever that section is, unless it
    # carries a TURN face — asserted first so the refusal below is known
    # to be the validator's and not luck's.
    # REPINNED 2026-11-19 (the 150-line writing cap): ~~seed 31~~ -> the
    # first seed found by the property. The cap re-dealt seed 31 to open on
    # a verse, which has a TURN face, so a TURN there is refused as an
    # opening ("TURN cannot open the song") and not as a face the section
    # lacks. The declaration seed is now the first seed in 1-100 whose story
    # is drawn and whose first sung section has no TURN face in the atom
    # table; the validator is then asked for its own word. Measured: seed 1.
    def _turn_free_first(seed):
        p = P.make_plan(seed, form="verse-chorus")
        first = next(s["function"] for s in p["sections"]
                     if N.FUNCTION_ATOMS[s["function"]])
        return p["narrative"]["mode"] == "drawn" and \
            "TURN" not in N.FUNCTION_ATOMS[first]
    decl_seed = next(seed for seed in range(1, 101) if _turn_free_first(seed))
    pdecl = P.make_plan(decl_seed, form="verse-chorus")
    _atoms, _juncs = pdecl["narrative"]["atoms"], pdecl["narrative"]["junctions"]
    dec_spelling = ",".join(
        [_atoms[0][2]] + [f"{a[2]}/{j[2]}" for a, j in zip(_atoms[1:], _juncs)])
    bad_spelling = ",".join(
        ["TURN"] + [f"{a[2]}/{j[2]}" for a, j in zip(_atoms[1:], _juncs)])
    _turn_first = N.validate_lineup(
        [sec["function"] for sec in pdecl["sections"]],
        [[a[0], a[1], "TURN"] if i == 0 else a for i, a in enumerate(_atoms)],
        _juncs)
    check(f"the premise for the illegal spelling: seed {decl_seed}'s first "
          "sung section cannot carry TURN, by the validator's own word",
          any("cannot carry TURN" in x for x in _turn_first), f"{_turn_first[:1]}")
    dec = subprocess.run(
        [sys.executable, "lyric_harness.py", "plan", f"--seed={decl_seed}",
         "--form=verse-chorus", f"--narrative={dec_spelling}"],
        cwd=HERE, capture_output=True, text=True)
    bad = subprocess.run(
        [sys.executable, "lyric_harness.py", "plan", f"--seed={decl_seed}",
         "--form=verse-chorus", f"--narrative={bad_spelling}"],
        cwd=HERE, capture_output=True, text=True)
    check("the CLI spelling is REACHABLE (the M-55 lesson): "
          "--narrative=off prints no story plan, the declared grammar "
          "lands in the brief, and an illegal declaration refuses at "
          "exit 2 naming the row",
          off.returncode == 0 and P.STORY_RECORD_TAG not in off.stdout
          and dec.returncode == 0
          and P.STORY_RECORD_TAG in dec.stdout
          and "the writer declared the line-up" in dec.stdout
          and bad.returncode == 2
          and "cannot carry TURN" in bad.stdout + bad.stderr,
          f"off rc={off.returncode}, dec rc={dec.returncode}, "
          f"bad rc={bad.returncode}")
    #: WINDOW 3-5 -> 38-40, 2026-08-26 (`MISSING.md` M-133). The old
    #: window held exactly one zero-shape (seed 4) and the band move
    #: emptied it of zeros altogether, which would have made this check
    #: pass by accepting all three — a filter that rejects nothing looks
    #: identical to a filter that works (doctrine 48). 38-40 restores the
    #: shape the check was built on: two accepted, one rejected. Under
    #: the 22-function vocabulary (M-52, 2026-08-28) seed 39 is still
    #: the window's one zero — a TAG-first opening refusal now, where it
    #: was bridge-first before; the window survived the remap by luck
    #: and the label below is corrected to what it measures.
    #: WINDOW 38-40 -> 8-10, 2026-09-01 (`MISSING.md` M-193): the
    #: envelope move gave seed 39 a shape (17056 line-ups), which would
    #: have emptied the window of zeros and let the check pass by
    #: accepting all three — the same doctrine-48 trap the 2026-08-26
    #: repin names. 8-10 restores two accepted, one rejected: seed 9 is
    #: the bridge-first opening refusal that HELD through the move.
    #: WINDOW 8-10 -> 26-28, 2026-09-05 (`MISSING.md` M-239): the
    #: length-curve move gave seed 9 a shape (10,227,548,160 line-ups),
    #: emptying 8-10 of zeros — measured, the sweep accepted all three,
    #: which is the doctrine-48 trap the 2026-08-26 and 2026-09-01 repins
    #: both name: a filter that rejects nothing looks identical to a
    #: filter that works. 26-28 is chosen from the seeds 1-100 zero
    #: sweep in §5's header, not by trying windows until one passed: it
    #: restores two accepted, one rejected, and the rejected one is a
    #: BRIDGE-FIRST opening refusal (seed 27, roster opens
    #: `[bridge, turnaround, ...]`), the same kind seed 9 carried, so the
    #: label below still says what it measures.
    # ~~19..21 around seed 20~~ -> 1..3 around seed 2 (2026-09-28): the
    # current sweep's bridge-first opening refusal (roster opens bridge,
    # interlude, build; collapse depth 1) between two positive shapes.
    # ~~1..3 around seed 2~~ -> 37..39 around seed 38 (2026-10-27, D7's
    # single length draw re-dealt seed 2): seed 38 opens on false_ending, a
    # sung opener whose every face is illegal at the opening (RESOLVE).
    # ~~37..39 around seed 38~~ -> 3..5 around seed 4 (2026-11-13, the
    # 22-function roster re-dealt seed 38): seed 4 is the same kind, a
    # false_ending-first opening refusal, between two positive shapes.
    # ~~3..5 around seed 4~~ -> 18..20 around seed 19 (2026-11-16, stage 4
    # re-dealt seed 4): seed 19 is the same kind, a false_ending-first
    # opening refusal, between two positive shapes.
    # ~~18..20 around seed 19~~ -> the window around the zero-shape seed
    # found above (2026-11-19, the 150-line writing cap re-dealt seed 19 to
    # a shape): that seed is the first false_ending-first opening refusal in
    # 1-100, and the check still needs both its neighbours to admit, so a
    # filter that rejects nothing cannot pass. Measured: 19..21 around 20.
    window = range(zero_seed - 1, zero_seed + 2)
    res = P.sweep(window,
                  wants=[P.parse_sweep_want("story_lineups>=1")],
                  form="verse-chorus")
    check(f"the seed filter actually accepts {zero_seed - 1} and "
          f"{zero_seed + 1} and rejects {zero_seed}, the current "
          "false_ending-first opening refusal; both positive and "
          "negative arms execute",
          res["accepted"] == [zero_seed - 1, zero_seed + 1], res["accepted"])



if __name__ == "__main__":
    for fn in (test_tables, test_position_rules, test_returning_sections,
               test_refusal_and_determinism, test_measured_seeds,
               test_the_wired_draw):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("the tables hold, the counter counts, and a shape that admits "
          "no story says so before anyone writes a word")
