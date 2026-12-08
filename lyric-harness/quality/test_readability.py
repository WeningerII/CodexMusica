#!/usr/bin/env python3
"""Regressions for the recorded refusal on an unreadable word.

The defect these guard: `lyric_harness` refuses correctly at the comparator
(relation NO_ANCHOR) and every consumer then threw the refusal away. An
unreadable end word came out as a VIOLATION reading "below theta_rhyme" in
`check_scheme`, as NOTHING AT ALL in `rhyme_graph`, and as a SILENTLY
SUBSTITUTED rhyme word in `check_qafiya`. All three say something the harness
did not measure.

Test 3 is the one that has to be checked first on any change here: where every
word is readable, NOTHING may move. A fix that quiets the refusals by also
shifting a real score has traded one silent error for another.

Tests 7-9 are the hyphen defect's own, and they are REAL corpus lines because
that defect is the reason this repo's test discipline says so. It survived
three rounds; the third produced a wrong answer rather than a refusal
(`hill-zide` scored on `hill`); and no constructed fixture found any of it,
because a constructed fixture encodes what its author already believed about
hyphens. `SONG_EXEMPLARS`/`SONNET_EXEMPLARS` carry the eight words CLAUDE.md
names, each in the line its poet wrote, each checked present in the corpus
before it is used.

Run: python3 quality/test_readability.py
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from lyric_harness import (Declaration, Lexicon, best_score,  # noqa: E402
                           check_qafiya, check_scheme, infer_chains,
                           is_apparatus_line,
                           line_anchors, line_readability, raw_final_token,
                           rhyme_graph, word_syllable_map)
from quality.readability import (corpus_rate, read_lines,  # noqa: E402
                                 report, substitution_report)
from quality.schema_witnesses import cite  # noqa: E402

#: REAL LINES, CITED, NOT QUOTED (the owner's ruling of 1 Dec 2026: real
#: source text is cited by file and line, never quoted). Each is read from
#: `corpus/<path>` when this module loads; `cite` fails, naming the file and
#: line, if the corpus line moves or changes, which is the provenance check
#: `present()` used to make on a quoted copy.
DURFEY_SH = cite("song/eng_hall_thomas_durfey.txt", 16785, "4cef3bafc4")
DURFEY_FAT = cite("song/eng_hall_thomas_durfey.txt", 16786, "39e7ccdfb5")
HEMANS_TIS = cite("song/eng_british_felicia_hemans.txt", 3958, "7e3e1b6971")
HEMANS_SING = cite("song/eng_british_felicia_hemans.txt", 4256, "fd15d7ce15")
HEMANS_EARLY = cite("song/eng_british_felicia_hemans.txt", 6568, "4547d4bba0")
HEMANS_DIVINE = cite("song/eng_british_felicia_hemans.txt", 11044, "0a6e510241")
BARNES_HILL_ZIDE = cite("song/eng_hall_william_barnes.txt", 7252, "8e035d02c7")
BARNES_A_VOUND = cite("song/eng_hall_william_barnes.txt", 578, "068eb41ffc")
ARNOLD_HIGH_SOULED = cite("song/eng_british_matthew_arnold.txt", 3179, "0df69c8d13")
SHELLEY_STAR_INWROUGHT = cite("song/eng_british_percy_bysshe_shelley.txt", 2717, "30f8f1d57c")
BROWNING_DEW_PEARLED = cite("song/eng_british_robert_browning.txt", 108, "99ea523da7")
CLARE_THRESHING_FLOOR = cite("song/eng_hall_john_clare.txt", 1474, "04775b0607")
RYAN_FURL = cite("song/eng_american_abram_joseph_ryan.txt", 14, "eb10a02674")
BARNES_DRONG = cite("song/eng_hall_william_barnes.txt", 326, "0a1ff02796")
SONNET_WILFUL_SLOW = cite("sonnets.txt", 900, "429c0a29e6")
SONNET_OER_READ = cite("sonnets.txt", 1407, "240028e410")
BYRON_TURF_RAW = cite("song/eng_british_lord_byron.txt", 1205, "91287eac8f")
BARNES_A_VLED = cite("song/eng_hall_william_barnes.txt", 4572, "8776260395")
BARNES_JAY = cite("song/eng_hall_william_barnes.txt", 71, "bd109d0199")
WELSH_TAN = cite("song/cym_song_hwiangerddi.txt", 95, "8c68f8c500")
STEDMAN_FOR_T = cite("song/eng_american_edmund_clarence_stedman.txt", 1180, "4de578bf61")
BARNES_VUST = cite("song/eng_hall_william_barnes.txt", 15419, "6c88a74075")
KINGSLEY_HEIGH_HO = cite("song/eng_british_charles_kingsley.txt", 462, "638ba5ac94")
ALUN_CAPTION = cite("song/cym_song_alun.txt", 299, "61a24c9e14")
GAY_PART_IN_CHORUS = cite("song/eng_hall_john_gay.txt", 253, "81c798c2ab")
GAY_DOOR = cite("song/eng_hall_john_gay.txt", 223, "69edb5cc1c")
LOVELACE_FOLIO_NOTE = cite("song/eng_british_richard_lovelace.txt", 2779, "519831547d")
#: The straight-apostrophe spelling of the Welsh line, for the readers that
#: must agree whichever apostrophe the line carries.
WELSH_TAN_STRAIGHT = WELSH_TAN.replace("\u2019", "'")

FAILURES = []
LEX = Lexicon()
DECL = Declaration()

CORPUS = os.path.join(HERE, "..", "corpus")
SONG = os.path.join(CORPUS, "song")

#: The constructed case. `zzzqx` is not in CMUdict and is not going to be. The
#: rhyme the harness can SEE is cat/hat, one token in from the end -- which is
#: exactly the trap: a path that takes the last word it could read reports
#: cat/hat and calls it the end rhyme.
OOV_A = "i saw the cat zzzqx"
OOV_B = "i wore the hat zzzqx"
OK_A = "i saw the cat"
OK_B = "i wore the hat"


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


# ---------------------------------------------------------------------------
def test_constructed_oov_final():
    print("\n1. the constructed case: an unreadable end word is REFUSED, and "
          "the preceding word is not promoted in its place")

    ancs, last, oov = line_anchors(LEX, OOV_A)
    check("line_anchors yields no anchor", ancs == [],
          "an anchor here would have to be invented")
    check("the end word reported is the RAW final token, not the last "
          "readable one", last == "zzzqx", f"last={last!r}")
    check("raw_final_token agrees", raw_final_token(OOV_A) == "zzzqx")
    check("the OOV word is in the third return value", oov == ["zzzqx"])

    rec = line_readability(LEX, OOV_A)
    check("the record says the line is unreadable",
          rec["final_unreadable"] and not rec["readable"])
    check("the record names the instrument, not the poet",
          "CMUdict" in rec["reason"] and "UNKNOWN, not absent" in rec["reason"],
          rec["reason"])
    check("the record refuses a G2P fallback in so many words",
          "no G2P fallback" in rec["reason"])

    s = best_score(*[line_anchors(LEX, t)[0] for t in (OOV_A, OOV_B)],
                   DECL, "zzzqx", "zzzqx")
    check("the comparator refuses rather than scoring",
          s["relations"] == frozenset({"NO_ANCHOR"}))
    check("even two IDENTICAL unreadable words are not called REPEAT",
          "REPEAT" not in s["relations"],
          "REPEAT would assert the sounds are equal, which is unknown")

    res = check_scheme(LEX, [OOV_A, OOV_B], "AA", DECL)
    check("check_scheme does NOT call it a violation", res["violations"] == [],
          "it used to read 'below theta_rhyme=0.75', i.e. 'these do not rhyme'")
    check("check_scheme records a refusal instead", len(res["refusals"]) == 1)
    check("the refusal names the unreadable word",
          res["refusals"][0]["unreadable"] == ["zzzqx", "zzzqx"])
    check("the denominator for a rate is stated and is zero here",
          res["pairs_mandated"] == 1 and res["pairs_judged"] == 0
          and res["pairs_refused"] == 1)
    check("a per-line readability record is attached",
          len(res["readability"]) == 2
          and all(r["final_unreadable"] for r in res["readability"]))

    g = rhyme_graph(LEX, [OOV_A, OOV_B], DECL)
    check("rhyme_graph names the unreadable nodes rather than dropping them",
          [u["line"] for u in g["unreadable_nodes"]] == [1, 2],
          "the node used to go silent: no edge, no oov, no trace")
    check("rhyme_graph names the refused edge",
          len(g["refused_edges"]) == 1 and g["pairs_judged"] == 0)

    ch = infer_chains(LEX, [OK_A, OOV_A, OK_B], DECL)
    fillers = [f for c in ch for f in c["fillers"]]
    unread = [u for c in ch for u in c["unreadable"]]
    check("the unreadable line lands as a FILLER, as it always did",
          fillers == [(2, "zzzqx")])
    check("and its unreadability is now recorded there",
          len(unread) == 1 and unread[0]["role"] == "filler"
          and unread[0]["line"] == 2,
          "the per-chain oov field used to cover MEMBERS only, so it "
          "systematically missed the one role an unreadable line can take")
    check("the chain's oov field covers fillers too",
          any(c["oov"] == ["zzzqx"] for c in ch))

    q = check_qafiya(LEX, [OOV_A, OOV_B], DECL)
    endwords = [ew for _, ew, _ in q["audit"]]
    check("check_qafiya does NOT report 'cat' as the rhyme word",
          "cat" not in endwords and "hat" not in endwords,
          f"reported {endwords} -- this is relations.py's "
          f"_loci('line_final_token') bug, and the shipped file had it")
    check("check_qafiya refuses and says so", q["lines_refused"] == 2
          and all("REFUSED" in d[0] for _, _, d in q["audit"]))
    check("a refused line contributes nothing to the established profile",
          q["profile"]["rawi"] is None,
          "one substituted function word used to move the majority rawi for "
          "every other line in the poem")
    check("an unreadable line is NOT reported as a licensed refrain",
          not any("licensed" in d for _, _, ds in q["audit"] for d in ds),
          "None used to mean 'radif/refrain line: licensed'")

    check("no pronunciation was invented for zzzqx",
          LEX.transcribe_word("zzzqx") == ([], True))


# ---------------------------------------------------------------------------
def test_real_corpus_line():
    print("\n2. a REAL corpus line: William Barnes, Dorset dialect "
          "(corpus/song/eng_hall_william_barnes.txt)")
    path = os.path.join(SONG, "eng_hall_william_barnes.txt")
    if not os.path.exists(path):
        check("corpus file present", False, path)
        return
    lines = read_lines(path)
    idx = next((i for i, l in enumerate(lines)
                if "noo plea" in l.lower().replace("ä", "a")
                and l.rstrip(",").endswith("drong")), None)
    if idx is None or idx + 1 >= len(lines):
        check("the drong/zong couplet is still in the file", False)
        return
    a, b = lines[idx], lines[idx + 1]
    check("the couplet reads as expected",
          raw_final_token(a) == "drong" and raw_final_token(b) == "zong",
          f"{a!r} / {b!r}")

    # This is a real rhyme. The harness cannot read either word, and the ONLY
    # honest output is a refusal -- not "they rhyme" and not "they do not".
    res = check_scheme(LEX, [a, b], "AA", DECL)
    check("Barnes is NOT reported as failing to rhyme",
          res["violations"] == [],
          "drong/zong is a rhyme; the harness has no dictionary for either")
    check("the refusal is recorded", res["pairs_refused"] == 1
          and res["pairs_judged"] == 0)
    check("the harness does not claim they rhyme either",
          all(p["relations"] == ["NO_ANCHOR"] for p in res["pair_scores"]),
          "refusing is not the same as answering no, and not the same as yes")

    subs = substitution_report(LEX, [a, b])
    check("both lines would have had their rhyme word substituted",
          len(subs) == 2,
          f"{[(s['true_final'], s['would_have_used']) for s in subs]}")

    rep = report(LEX, [a, b])
    check("the report emits an UNREADABLE_END_WORD finding, and beside it "
          "the SUBSTITUTED_END_WORD note that names the word `drong` and "
          "`zong` would each have been rhymed on instead (WIRED 2026-08-14; "
          "before that the count reached `main()` and the WORDS reached "
          "nothing)",
          [f.code for f in rep["findings"]] == ["UNREADABLE_END_WORD",
                                                "SUBSTITUTED_END_WORD"],
          f"{[f.code for f in rep['findings']]}")
    check("the finding carries the line numbers",
          rep["findings"][0].locations == [1, 2])
    subst = next(f for f in rep["findings"]
                 if f.code == "SUBSTITUTED_END_WORD")
    check("...and it is a NOTE, not a second charge: the LINE is already "
          "flagged above and what this adds is which WORD",
          subst.severity == "note" and subst.locations == [1, 2]
          and all(w in subst.message
                  for w in ("'drong'", "'zong'",
                            repr(subs[0]["would_have_used"]))),
          f"{subst.severity} {subst.locations} :: {subst.message}")


# ---------------------------------------------------------------------------
def test_readable_pairs_are_untouched():
    print("\n3. TRIPWIRE: where every word is readable, nothing moves")

    aa, _, _ = line_anchors(LEX, OK_A)
    bb, _, _ = line_anchors(LEX, OK_B)
    s = best_score(aa, bb, DECL, "cat", "hat")
    check("cat/hat still scores exactly 1.0 and stands in RHYME (and "
          "ASSONANCE and CONSONANCE — a perfect rhyme is all three)",
          s["total"] == 1.0
          and s["relations"] == frozenset({"RHYME", "ASSONANCE",
                                           "CONSONANCE"})
          and s["flags"] == [],
          f"{s['total']} {sorted(s['relations'])} {s['flags']}")

    res = check_scheme(LEX, [OK_A, OK_B], "AA", DECL)
    check("a readable mandated pair has no violation and no refusal",
          res["violations"] == [] and res["refusals"] == [])
    check("every mandated pair was judged",
          res["pairs_judged"] == res["pairs_mandated"] == 1)
    check("the readability records are clean and carry no reason",
          all(r["readable"] and r["reason"] is None
              for r in res["readability"]))

    # The demo's planted-failure block. These six numbers are the shipped
    # behaviour of the comparator and the band. E-5 removes empty-coda
    # evidence: dawn/silt changed from 0.620 to 0.576 on 2026-09-15.
    demo = ["The river took the bridge at dawn",
            "and no one saw the water again",
            "the cattle waded through the silt",
            "past every fence the county rebuilt"]
    d = check_scheme(LEX, demo, "AABB", DECL)
    # REPINNED 2026-09-22 (N-relation model), measured: each pair lists
    # EVERY relation it stands in — coarse and registry schema — so
    # silt/rebuilt is RHYME and ASSONANCE and CONSONANCE and nine schemas,
    # and the two NO_RELATION pairs are empty sets.
    got = [(p["lines"], p["score"],
            sorted(r for r in p["relations"] if r.isupper()))
           for p in d["pair_scores"]]
    # REPINNED AGAIN 2026-09-24, measured on this tree: again/silt and
    # again/rebuilt (2,3) and (2,4) were ~~["ASSONANCE"]~~ and are now [].
    # Cause: `nucleus_agreement` became "licensed" (#375) the same day the
    # pin above was measured; EH~IH is a NEAR vowel, and under the licensed
    # shape ASSONANCE means the stressed vowels agree. Under a declared
    # `nucleus_agreement="scalar"` both pairs still read ["ASSONANCE"] at
    # the same 0.748; every score is unchanged.
    want = [((1, 2), 0.729, ["CONSONANCE"]), ((1, 3), 0.576, []),
            ((1, 4), 0.477, []), ((2, 3), 0.748, []),
            ((2, 4), 0.748, []),
            ((3, 4), 1.0, ["ASSONANCE", "CONSONANCE", "RHYME"])]
    check("the demo scores and COARSE relation sets reproduce (E-5: "
          "dawn/silt 0.620 -> 0.576)", got == want, f"{got}")
    _p34 = next(p for p in d["pair_scores"] if p["lines"] == (3, 4))
    _p12 = next(p for p in d["pair_scores"] if p["lines"] == (1, 2))
    check("...and every pair's relations include the SCHEMAS it stands in, "
          "not only the coarse ones: silt/rebuilt stands in `perfect rhyme` "
          "and `assonance` and `consonance`; dawn/again in `consonance`",
          {"perfect rhyme", "assonance", "consonance"} <= set(_p34["relations"])
          and "consonance" in _p12["relations"]
          and "perfect rhyme" not in _p12["relations"],
          f"{_p34['relations']} / {_p12['relations']}")
    # RESTATED 2026-08-18: the refusal now NAMES the declared door — the
    # admit set (`Declaration.admit`) a near relation could have entered
    # through. Same verdict, same score, same relation; only the sentence
    # grew the coordinate that governs it.
    # SAME PAIR, SAME SCORE, SAME COUNT — A DIFFERENT REASON, and the new
    # one is the more fundamental (2026-08-23, doctrine 17). This pinned
    # ~~"CONSONANCE not rhyme (conjunctive band; not in the declared admit
    # set)"~~, which was the answer while the default door held only the two
    # rhyme relations: the pair cleared nothing and was refused on the
    # RELATION. The door widened to all four on 2026-08-22 (M-59), so
    # CONSONANCE is admitted now and the relation no longer refuses
    # anything here. The pair still violates, and it violates on the
    # SCALAR: 0.729 is under theta_rhyme 0.75.
    #
    # THAT IS THE DISTINCTION WORTH KEEPING, and it is finer than the first
    # draft of this comment claimed. That draft said the demo's verdict is
    # "door-invariant" and asserted the whole violation tuple was
    # byte-identical under a narrowed door. MEASURED, it is not: narrowing
    # to ("RHYME", "RIME_RICHE") puts the reason back to "CONSONANCE not
    # rhyme (... not in the declared admit set)". So `admits()`'s two
    # clauses BOTH refuse this pair and the RELATION clause is the one that
    # answers first when it applies.
    #
    # What IS door-invariant is the PAIR: (1, 2) violates at 0.729 under
    # every declared door, because 0.729 is under theta_rhyme and no admit
    # set widens past a scalar. What moves is WHICH clause says so, and
    # that is worth an assertion of its own rather than a claim of
    # sameness — the reason string is what a writer acts on.
    # REPINNED AGAIN 2026-08-25 (M-116): under the whole-vocabulary
    # DEFAULT the pair no longer violates at all — dawn/again stand in the
    # consonance schema, judged categorically, and the rescue moves the
    # pair to `pairs_schema_satisfied` with the schemas that answered. The
    # scalar-vs-relation distinction the ladder above records is still
    # real and is now measured where it still exists: under DECLARED
    # doors, which the rescue does not override
    # (`lyric_harness.admit_is_default`, doctrine 1). A 3-relation
    # narrowing that still admits CONSONANCE refuses on the SCALAR; the
    # 2-relation rhyme-only door refuses on the RELATION.
    check("under the whole-vocabulary DEFAULT the demo's old violation is "
          "SATISFIED, and the pair's schema record names the schemas it "
          "stands in",
          d["violations"] == []
          and any(s["lines"] == (1, 2) and "consonance" in s["satisfied_by"]
                  for s in d["pairs_schema_satisfied"]),
          str(d["violations"]) + " :: "
          + str(d.get("pairs_schema_satisfied")))
    from lyric_harness import Declaration as _Decl
    _scal = check_scheme(LEX, demo, "AABB",
                         _Decl(admit=("CONSONANCE", "RHYME", "RIME_RICHE")))
    _narrow = check_scheme(LEX, demo, "AABB",
                           _Decl(admit=("RHYME", "RIME_RICHE")))
    check("...and under a DECLARED door the SAME pair still violates at "
          "the SAME score, with WHICH clause refusing it set by the door — "
          "relation under a rhyme-only door, scalar under one that admits "
          "CONSONANCE; a writer acts on the reason, so the two are not one "
          "answer, and neither is silently overridden by the default's "
          "rescue (doctrine 1)",
          [v[:3] for v in _narrow["violations"]]
          == [v[:3] for v in _scal["violations"]]
          == [(1, 2, 0.729)]
          and "is in the declared admit set" in _narrow["violations"][0][3]
          and "below the cut of every admitted relation it stands in: "
              "CONSONANCE 0.729 < 0.75" in _scal["violations"][0][3],
          f"narrowed: {_narrow['violations'][0][3]!r}; "
          f"scalar-door: {_scal['violations'][0][3]!r}")
    check("the demo refuses nothing", d["pairs_refused"] == 0)

    g = rhyme_graph(LEX, demo, DECL)
    check("the demo graph is unchanged (its one edge labelled with EVERY "
          "relation it stands in)",
          g["edges"] == [(2, 3, 1.0, "ASSONANCE+CONSONANCE+RHYME")]
          and g["cliques"] == [[2, 3]]
          and g["pairs_refused"] == 0)

    # word_syllable_map must not have moved for readable text: it feeds
    # internal_matches, rhyme_density, consonant_skeleton and cynghanedd.
    m = word_syllable_map(LEX, "the cattle waded through the silt")
    check("word_syllable_map is unchanged on readable text",
          [x["word"] for x in m][-1] == "silt" and len(m) == 8, f"{len(m)}")


# ---------------------------------------------------------------------------
def test_nothing_was_lost_on_the_sonnets():
    print("\n4. the sonnet battery: the refusals were SPLIT OUT, not deleted")
    import battery
    sonnets = battery.parse_sonnets(os.path.join(CORPUS, "sonnets.txt"))
    check("152 sonnets parse", len(sonnets) == 152, f"{len(sonnets)}")
    viol = ref = mandated = judged = 0
    for sn in sonnets:
        r = check_scheme(LEX, sn, "ABABCDCDEFEFGG", DECL)
        viol += len(r["violations"])
        ref += len(r["refusals"])
        mandated += r["pairs_mandated"]
        judged += r["pairs_judged"]
    check("mandated pairs still 1064", mandated == 1064, f"{mandated}")
    # 123 = 73 + 50 held while theta_coda was 0.60. Calibrating it to 0.80
    # (quality/redteam_band.py) moves the VIOLATION count to 81; the REFUSAL
    # count is a property of CMUdict, not of the band, so it does not move.
    # That invariance is the point of this check and is what it now pins.
    #
    # REPINNED 2026-08-11: 131 -> 132, 81 -> 82, when cell BA's coda-identity
    # fix moved the oracle's own violation pin (redteam_band.py, battery.py
    # EXPECTED). 50 refusals stay out of the numerator either way -- that
    # invariance is what this whole test exists to check, and it holds.
    # REPINNED 2026-09-08: the original 50 lexical refusals remain; 28
    # pronunciation disagreements and 19 unresolved schema answers also refuse.
    # C-1/P9, 2026-09-22: three slang-only refusals become judged violations;
    # 16 schema uncertainties remain. battery.EXPECTED and
    # report_slang_oracle.json own the current partition.
    check(f"violations + refusals == the recorded total",
          viol + ref == battery.EXPECTED["violations"] + battery.EXPECTED["refused"],
          f"{viol} + {ref} -- nothing was invented and nothing vanished")
    # REPINNED 2026-09-22 (N-relation model), MEASURED by this loop: 106
    # refusals = 50 lexical gaps + 39 reading disagreements + 17 unresolved
    # schema answers. The reading-consensus check is now membership over the
    # pair's relation SET, so readings that disagree on ANY relation refuse
    # (28 -> 39), and the coarse chain charges more pairs the schemas then
    # cannot decide (16 -> 17). Judged 1064 - 106 = 958; violations stay 7.
    # REPINNED AGAIN 2026-09-24, MEASURED on this tree by this loop's
    # refusal reasons: ~~106 = 50 + 39 + 17~~ -> 128 = 50 lexical gaps + 53
    # reading disagreements + 25 unresolved schema answers. Cause:
    # `nucleus_agreement` became "licensed" (#375) the same day as the pin
    # above -- near vowels no longer carry RHYME/ASSONANCE, so a pair whose
    # permitted readings differ only in the vowel now disagrees across
    # readings and refuses (39 -> 53; cf. regrade_verdicts.py), and more
    # pairs reach schemas that cannot decide (17 -> 25). The 50 lexical gaps
    # are CMUdict's and do not move. battery.EXPECTED already carries 128.
    # REPINNED 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5),
    # MEASURED per pair against main: ~~128 = 50 + 53 + 25~~ -> 57 = 50
    # lexical gaps + 0 reading disagreements + 7 unresolved schema answers.
    # A mandated pair now holds if ANY whole reading holds it, so readings
    # that disagree are no longer a refusal at all; of the 7 schema answers
    # still open, 6 sit on lines carrying a word CMUdict cannot read
    # (buriest, erst/bristly, ill-us'd, Alack, million'd/sharp'st, profan'd)
    # and 1 (sonnet 72 forth/worth, parechesis) has more reading
    # combinations than `relations.READING_COMBO_CAP` tries.
    # REPINNED 2026-10-02, THE BOUND WORDS (`MISSING.md` M-317, owner
    # ruling), MEASURED by this loop: ~~57 = 50 + 0 + 7~~ -> 52 = 50 lexical
    # gaps + 0 reading disagreements + 2 unresolved schema answers. A group
    # is judged at the words it binds, so an unread word elsewhere in the
    # lines holds a pair open only when a span covering the bound word also
    # reaches it: sonnet 1 ornament/content (`buriest`, mosaic/enjambed) and
    # sonnet 95 privilege/edge (`ill-us'd`). The other five are judged.
    # 2026-10-30 (M-322): ~~52 = 50 + 0 + 2~~ -> 51 = 50 + 0 + 1. The
    # any-reading search varies first the words that differ on what a schema
    # reads, so sonnet 1 ornament/content is judged (and violates); sonnet 95
    # privilege/edge is the one unresolved schema answer left.
    check("51 pairs refuse: 50 lexical gaps, 0 reading disagreements, 1 "
          "unresolved schema answer (~~57 = 50 + 0 + 7~~, bound words "
          "2026-10-02; ~~52 = 50 + 0 + 2~~, 2026-10-30)",
          ref == battery.EXPECTED["refused"] == 50 + 0 + 1,
          "Unknown pronunciation/schema answers remain outside rhyme failures and judged coverage")
    # 73 -> 81 -> 82: 0.60 -> 0.80 calibrated theta_coda, then scalar ->
    # identity coda_agreement. The count that matters to THIS test is
    # unchanged: 50 refusals stay out of the numerator.
    # ALSO FIXED HERE: the previous `detail` argument referenced an undefined
    # `NOTE`, which crashed this test with a NameError on any run that reached
    # this line -- pre-existing at HEAD, not introduced by this repin. Found
    # only because this cleanup ran the file end to end rather than trusting
    # the last printed PASS.
    check(f"the violation count is {battery.EXPECTED['violations']} "
          f"(was 73 at theta_coda 0.60, 81 at scalar coda_agreement)",
          viol == battery.EXPECTED["violations"], str(viol))
    # REPINNED 2026-09-24: ~~958~~ -> 936 = 1064 - 128, the same cause.
    # REPINNED 2026-10-01: ~~936~~ -> 1007 = 1064 - 57, the any-reading rule.
    # REPINNED 2026-10-02: ~~1007~~ -> 1012 = 1064 - 52, the bound words
    # (`MISSING.md` M-317): five pairs held open only by an undecided word
    # elsewhere on the line are judged.
    # REPINNED 2026-10-30: ~~1012~~ -> 1013 = 1064 - 51 (M-322, ornament/
    # content judged, above).
    check("the judged denominator is 1013 (~~958~~, ~~936~~, ~~1007~~, "
          "~~1012~~), and every mandated pair is accounted for",
          judged == battery.EXPECTED["judged"] == 1013 and judged + ref == mandated,
          f"{judged}: a violation RATE is "
          f"{battery.EXPECTED['violations']}/{battery.EXPECTED['judged']} = "
          f"{battery.EXPECTED['violations']/battery.EXPECTED['judged']:.1%}")


# ---------------------------------------------------------------------------
def test_corpus_song_rate_is_pinned():
    print("\n5. corpus/song/ unreadable-end-word rate — fails if it moves")
    import glob
    # SCOPED TO ENGLISH 2026-08-10, when corpus/song/ stopped being
    # monolingual. This rate is a fact about CMUdict reading English song
    # text. Running it over 花間集 or the Kanteletar would not raise the
    # number, it would make it a category error -- 100% of a Welsh file is
    # "unreadable" to an English dictionary, which says nothing about either.
    # A rate over a mixture reads the mixture (doctrine 8/32), and the file
    # set is part of the number (doctrine 58).
    paths = sorted(glob.glob(os.path.join(SONG, "eng_*.txt")))
    others = sorted(glob.glob(os.path.join(SONG, "*.txt")))
    # REPINNED 2026-08-20: 143 -> 388 (the Modern Scottish Minstrel mass
    # load, rev-2 restage)
    # REPINNED 2026-08-20 (Tier-1 concurrent load): 388 -> 622 files.
    # REPINNED 2026-08-20 (Phase-1): 622 -> 616 -> 1049 files.
    # REPINNED 2026-08-20 (Montgomery twin): 1049 -> 1048. Every
    # readability RATE below is unmoved: the merge rehoused 6 items and
    # changed no verse byte, so only the file count moves. That the rates
    # hold across a merge is the check that it was a merge.
    # REPINNED 2026-10-04 (Otterbein refrain hymns): 1297 -> 1344, the 47
    # new `eng_hymn_*` files.
    check("1344 ENGLISH song files present", len(paths) == 1344, f"{len(paths)}")
    check("and the corpus is no longer monolingual, which is why the scope "
          "is now explicit", len(others) > len(paths),
          f"{len(others)} files total across "
          f"{len(set(os.path.basename(p).split('_')[0] for p in others))} "
          f"language prefixes; MISSING K-6")
    r = corpus_rate(LEX, paths)
    # Pinned 2026-08-10 against the shipped cmudict.dict and the line
    # definition in quality/readability.read_lines (stripped, non-empty, has a
    # Latin letter) counted over lines that yield at least one word token.
    # Doctrine 58: the setting is written next to the number.
    # REPINNED 2026-08-11 after the attribution cell removed 819 duplicated
    # lines from the two Lyrical Ballads files and one hymn from the Tate
    # file. The interesting part is the DIRECTION: the corpus lost lines and
    # the unreadable RATE went UP, 5.2677% -> 5.2873%, because only 6 of the
    # 819 lines that left had an unreadable end word. The duplicated material
    # was the readable kind, so every rate measured over this corpus before
    # 2026-08-11 was diluted by text that was in it twice.
    #
    # REPINNED AGAIN 2026-08-11, cell AC, after 63 further near-duplicate
    # items came out — the same poem in two printings, which no hash sees.
    # 189,985 -> 188,805 countable, 10,045 -> 10,044 unreadable, 5.2873% ->
    # 5.3198%. THE DIRECTION REPLICATES, and on a population three times the
    # size of the one that first showed it: 1,221 VERSE lines left and only 10
    # of them had an unreadable end word, 0.8% against the corpus's 6.0%.
    #
    # AND THE DENOMINATOR WAS NOT WHAT THE PIN'S NAME SAID IT WAS, which cell
    # AC measured while repinning: `read_lines` was "stripped, non-empty, has
    # a Latin letter" and NOTHING MORE, so the 188,805 "countable lines" were
    #
    #     VERSE                  151,898   9,078 unreadable    5.9764%
    #     [VERSE n] markers       29,990      27               0.09%
    #     --- TITLE: lines         4,930     612              12.41%
    #     other `--- ` lines         449     183              40.76%
    #     `#` header lines         1,538     144               9.36%
    #     ------------------------------------------------------------
    #     TOTAL                  188,805  10,044               5.3198%
    #
    # 19.5% of that denominator was not verse — the headline 5.32% was 5.98%
    # on verse alone, diluted by 29,990 `[VERSE n]` markers that are
    # countable, almost always readable, and are not lines of a poem.
    #
    # FIXED 2026-08-12: `read_lines` now excludes `#`/`--- `/`[`-prefixed
    # apparatus lines, matching every other reader in the project (including
    # `quality/grid.py`'s `read_marked_songs` over these SAME files, which
    # already drew this line). This REPIN is a RULE change, not a corpus
    # change, and it is the one cell AC's own comment predicted almost
    # exactly: 151,898 countable lines and 9,078 token-unreadable at
    # 5.9764% is EXACTLY cell AC's hand-computed "VERSE LINES ONLY" row
    # above, now the denominator `read_lines` itself produces rather than a
    # subset someone had to compute by hand to see the true rate.
    #
    # THE HYPHEN REFUSAL'S price is now 174, not 187 — the other 13 were on
    # `--- TITLE:`/`#` lines that no longer reach the denominator at all
    # (doctrine 91, the count is a coordinate of the rendering, and the
    # rendering just changed).
    #
    # REPINNED 2026-08-13, 151,898 -> 151,894, AND THE REPIN CLOSES A RECORD
    # THAT DISAGREED WITH ITSELF RATHER THAN OPENING ONE. The 2026-08-12 fix
    # above wrote the apparatus rule into `read_lines` a SECOND time instead
    # of calling `lyric_harness.is_apparatus_line`, and it wrote it
    # differently: `--- ` with a trailing space against the centre's `---`.
    # The two agree on `--- TITLE:` and on every ordinary source note and
    # disagree on a RULE, so the divergence sat in the one place a reader
    # would never look — a run of four or more hyphens is not `--- `.
    #
    # THE WHOLE COST, MEASURED BEFORE IT WAS APPLIED: FOUR lines, and all four
    # are Wordsworth epigraphs in `corpus/song/eng_british_felicia_hemans.txt`
    # — `----“’Tis not merely` (line 3957), `----“Sing aloud` (4255),
    # `----“His early days` (6567), `----“How divine` (11043). An epigraph is
    # apparatus to every other reader in this repo and was verse to this one
    # alone. Nothing else in 143 files changes, and `corpus/sonnets.txt`
    # carries no apparatus line under EITHER spelling (0 of 3,005 lines), so
    # the sonnet battery is untouched BY CONSTRUCTION and not merely observed
    # to be.
    #
    # AND 151,894 IS NOT A NEW NUMBER — it is the one already recorded in
    # `quality/RESULTS_HYPHEN_REFUSAL.md` (twice), in `quality/readability.py`
    # module docstring, and in `lyric_harness.token_pieces`, whose own
    # docstring said in as many words that `read_lines` "returns 151,898 on
    # the current corpus, matching this figure rather than ...". The record
    # held BOTH figures for a day and this test pinned the minority one; there
    # is one figure now, and it is the one the other four sites already had.
    #
    # NO RATE MOVES MATERIALLY, which is the check that this was a DENOMINATOR
    # correction and not an ingestion change: all four end words (`merely`,
    # `aloud`, `days`, `divine`) are in CMUdict, so 9,078 / 174 / 149 / 8,842
    # are byte-identical and only the divisor falls — 5.97638% -> 5.97654%
    # and 6.09093% -> 6.09109%, both inside the 1e-5 tolerances the two
    # checks below carry. Doctrine 58: the tolerance is part of the pin, so
    # the movement it absorbs is written down instead of being invisible.
    # REPINNED 2026-08-19 (batches 1-2): 151894 -> 152911 -> 153224 lines.
    # REPINNED 2026-08-20 (the Minstrel mass load, 245 files / 812 songs
    # after the same sitting's rev-2 restage): 153224 -> 179193 countable
    # lines. THE RATE MOVES AND THE MOVE IS THE
    # CORPUS, NOT A RULE: token-unreadable rises 5.94% -> 6.51% because the
    # new files are SCOTS -- kye/waes/gudeman are exactly what CMUdict
    # cannot read, the same reason Barnes and Burns were already this
    # corpus's refusal concentration (doctrine 67: measure WHERE it falls).
    # REPINNED 2026-08-20 (Phase-1): 194833 -> 249254 countable lines,
    # and the token rate falls again, 6.23% -> 5.88%: Oxford and Poems
    # of American History are standard literary English, so they
    # dilute the Scots concentration the Minstrel load created. The
    # direction is the corpus's composition, never a rule change.
    # REPINNED 2026-08-20 (Tier-1 concurrent load): 179193 -> 194935
    # countable lines, and the token rate FALLS 6.51% -> 6.23% — the same
    # doctrine-67 argument in the other direction: the five Tier-1
    # anthologies are mostly standard literary English (American, Victorian,
    # Elizabethan), so the Scots concentration the mass load created is
    # diluted, not repaired.
    # REPINNED 2026-08-21 — THE TOKENISER'S LETTER REPERTOIRE, and every
    # figure in this block moves for one reason. `lyric_harness.line_tokens`
    # and `Lexicon.transcribe` both matched `[A-Za-z...]` until this date, so
    # a printed English word carrying a diacritic was not one word to this
    # harness: Barnes's `A-baggèn` tokenised as `A-bagg` + `n`, `jaÿ` as `ja`,
    # and Welsh printed in an `eng_` file gave `tân` -> `t` + `n`, END WORD
    # `n`. `LATIN_SCRIPT` is the declared repertoire now (0 Latin-named
    # letters in `corpus/` fall outside it) and every count here is the
    # harness looking at the RIGHT WORD for the first time.
    #
    # THE DIRECTION IS UP AND THAT IS THE POINT (doctrine 79 — a refusal is
    # not a failure). The end-word refusal rate rises 5.74% -> 6.2611%
    # because a fragment that CMUdict happened to list (`n`, `ja`) used to
    # read, and the whole word honestly does not. Nothing was lost: the
    # sonnet battery is byte-identical either side (1064/1014/50/82) because
    # `corpus/sonnets.txt` is pure ASCII, which is the control that says this
    # moved only what was already wrong.
    #
    # AND THE TWO HALVES HAD TO MOVE TOGETHER. With `line_tokens` widened and
    # `Lexicon.transcribe` not, the two DISAGREED about what a word is, and
    # `line_anchors` glued transcribe's two letter-name syllables (T-IY,
    # EH-N) onto line_tokens' one word `tân` and reported the line READABLE —
    # anchored on a spelling-out of its own rhyme word. `substituted_silent`
    # went 2 -> 1,462 under the half-fix and is back at 2 with both sites on
    # the one definition, which is the number that proves they agree.
    #
    # -14 on `lines_countable` is NOT this change: it is the 14 pìobaireachd
    # movement headings that stopped being verse lines the same sitting
    # (`MISSING.md` M-25(a)).
    # REPINNED 2026-08-28 (M-47/M-27): the bracket-apparatus reader landed —
    # wrapped Gutenberg notes are followed to their close in the files that
    # declare the convention (423 lines of editorial prose leave the sung
    # stream), footnote anchors stop being end words, the `[oe]` ligature
    # and the PG diacritic markup become their letters, and the orphan
    # caption tails leave. Every moved figure below moves for that one
    # reason and carries its ladder; `unreadable_final_piece` (428) and
    # `rate_token`'s band are measured UNMOVED, which is the control that
    # the reader change landed where it aimed.
    # REPINNED AGAIN 2026-08-28 (M-152, same day): the bracketed-VERSE
    # convention — keep the body, strip the brackets. 282402 -> 282397,
    # and the -5 is three deltas that carry their own signs: +16 sung
    # lines RECOVERED (Watts's 14 stanza openers, Drake's one, Durfey's
    # `[Music: The King...`), -18 editorial/direction lines dropped
    # (Durfey's Sidenote dialogue 11, Gay's directions 3, Carroll's
    # dedications 2, Emmett's orphan tail, Lovelace's gloss close), and
    # -3 from the Hemans balanced-close amendment to M-47's own scan.
    # EVERY refusal count below is measured byte-identical across this
    # repin — the convention moved which lines are SUNG and moved no
    # refusal, which is the control that it landed where it aimed (the
    # rates move only in their sixth decimal, inside the pinned 1e-5).
    # REPINNED 2026-09-08 after the reviewed corpus apparatus corrections
    # (CORPUS_EDITORIAL_REVIEW.json). Runtime keeps all editions; this measures
    # the source reader, independently of calibration's one-work weighting.
    # 282397 -> 281903 countable;17255 ->17213 token refusals;428 piece refusals
    # unchanged. Substitutions16686 ->16652, with no remaining silent anchor.
    # REPINNED 2026-09-15 from the complete before/after apparatus census:
    # countable 281903 -> 281764; token refusals 17213 -> 17202; total
    # refusals 17641 -> 17630; substitutions 16652 -> 16650; non-substituted
    # refusals 989 -> 980. Piece refusals remain 428 and silent substitutions
    # remain zero. This source-reader population is not the weighted
    # calibration population. Both full runs are retained with the batch.
    # REPINNED 2026-10-04, ONE LOADING BATCH IN THREE MEASURED STEPS (the
    # base and the first two steps run on worktrees of their commits, the
    # label-pass step on the live tree at HEAD, whose readability inputs are
    # 5b3ba18c's; base f9bc020c reproduces every 2026-09-15 figure exactly):
    #                     base    +Otterbein  +M-25(a)  +label pass
    #   countable       281764      283404     281834     280510
    #   token refusals   17202       17237      16939      16748
    #   piece refusals     428         429        422        422
    #   total refusals   17630       17666      17361      17170
    #   substitutions    16650       16685      16584      16512
    #   no anchor          980         981        777        658
    #   hyphen pop         638         639        632        632
    # The 73 hymns add 1,640 sung lines and only 36 refusals (2.2%, against
    # the corpus's ~6%: plain hymn diction). The two apparatus passes take
    # 2,894 lines out of the sung stream, and 496 refusals go with them -- a
    # refusal rate of 17% on what left, nearly three times the corpus's.
    # Silent substitutions stay at zero and the report-layer hyphen count
    # stays at 210 throughout.
    # REPINNED 2026-10-13, THE READER BATCH (reader scheme v2; v1 reproduces
    # every figure above, `quality/test_reader.py` section 1), measured with
    # this test's own `corpus_rate` and diffed line by line against v1:
    #                         v1      v2
    #   countable         280510  280511   +1: Rossetti's all-aside line ends
    #                                       on its margin number `10` now
    #   token refusals     16748   16745   -18 to cause NUMERAL (`considereth;
    #                                       70`, Hemans's `Psalm xix. 1.`),
    #                                       +15 from PIECE (below)
    #   numeral refusals       0     558   539 lines that READ on the word
    #                                       before a final numeral (`'62`, the
    #                                       Lowell margin numbers `heart. 10`)
    #                                       + the 18 + the 1
    #   piece refusals       422     407   -15: `us--Pish`, `cometh--Onora`,
    #                                       `you--naething` end on their last
    #                                       word alone, and it does not read
    #   total refusals     17170   17710
    #   substitutions      16512   17066   the numeral end words: the map's
    #                                       last word is the one before them
    #   no anchor            658     644
    #   hyphen pop           632     607   407 + 200: the 15 above, and 10
    #                                       report-layer tokens (`founts--
    #                                       return`, Durfey's `Sw----s`, and
    #                                       two whose end word is now a margin
    #                                       number) end on a different word
    # Silent substitutions stay at zero.
    # REPINNED 2026-10-15, THE M-25 EDITORIAL RESIDUE (#564/#572): 13 items of
    # editors' notes in Lovelace, Browning and Herrick are now apparatus.
    #   countable 280511 -> 280486, token 16745 -> 16742, numeral 558 -> 557,
    #   piece 407 unchanged, total 17710 -> 17706, substitutions 17066 ->
    #   17062 (all flagged); silent substitutions stay at zero.
    # REPINNED 2026-11-27, THE MARKED-LETTER FOLD (scheme v2): a word written
    # with a mark on a letter is read through its plain spelling where the
    # marks allow (`lyric_harness`, above `normalise_word`). Measured with
    # this test's own `corpus_rate`; countable lines do not move:
    #   token 16742 -> 16243 (-499 end words now read), piece 407 -> 393
    #   (-14 hyphenated end words whose marked last piece now reads; they
    #   join the report layer, 200 -> 230 with 16 more whose unread piece
    #   was elsewhere), total 17706 -> 17193, substitutions 17062 -> 16571
    #   (all flagged), no anchor 644 -> 622, hyphen population 607 -> 623.
    # Silent substitutions stay at zero.
    # REPINNED 2026-12-07, THE SOUNDED -ED (fix pass, R2's r11): a marked e
    # in a final -ed is sung as a syllable of its own, so a reading that
    # ends in D or T without sounding it now ends in IH0 D instead of being
    # dropped (`lyric_harness._sound_the_ed`). Measured with this test's own
    # `corpus_rate`; countable lines do not move:
    #   token 16243 -> 16156 (-87 end words now read), piece 393 -> 391,
    #   total 17193 -> 17104, substitutions 16571 -> 16484 (all flagged),
    #   no anchor 622 -> 620, hyphen population 623 -> 621 = 391 + 230.
    # Silent substitutions stay at zero.
    check("countable lines 280486 — VERSE ONLY, now that apparatus lines "
          "are excluded at the source instead of subtracted by hand, and "
          "under the CENTRE's `---` rather than a second `--- ` of our own",
          r["lines_countable"] == 280486,
          f"{r['lines_countable']}  (280511 before the M-25 residue; 280510 before the reader batch; "
          f"281764 before the Otterbein / M-25 "
          f"batch; 282402 before the bracketed-verse "
          f"repin; 282731 before the bracket-apparatus "
          f"repin; 282745 before the LATIN_SCRIPT repin; 179193 before the Tier-1 load; 153224 "
          f"before the mass load; 151894 before Pass-1)")
    check("unreadable end word, cause TOKEN, 16156 — the follow rule took "
          "editorial-prose end words out of the population",
          r["unreadable_final_token"] == 16156,
          f"{r['unreadable_final_token']} ({r['rate_token']:.4%})  "
          f"(16243 before the sounded -ed; 16742 before the marked-letter fold; 16745 before the M-25 residue; 16748 before the reader batch; "
          f"17202 before the Otterbein / M-25 batch; "
          f"17274 before the bracket-apparatus repin; "
          f"15958 before the LATIN_SCRIPT repin; 11658 before the Tier-1 load)")
    check("rate on that quantity is 5.76% — the LATIN_SCRIPT rise from 5.64% "
          "was the harness reading the whole word instead of an ASCII "
          "fragment; this batch then took it down from 6.11% (the hymns to "
          "6.08%, the apparatus passes from there to 5.97%, the marked-letter "
          "fold to 5.79%, the sounded -ed to 5.76%)",
          abs(r["rate_token"] - 16156 / 280486) < 1e-12,
          f"{r['rate_token']:.4%}  (5.7909% before the sounded -ed; 5.9694% before the M-25 residue; 5.9705% before the reader batch; "
          f"6.1051% before the Otterbein / M-25 "
          f"batch; 5.6440% before the LATIN_SCRIPT repin; "
          f"6.5065% before the Tier-1 load)")
    check("unreadable end word, cause NUMERAL, 557 — a numeral end word with "
          "no declared reading, refused instead of read past",
          r["unreadable_final_numeral"] == 557,
          f"{r['unreadable_final_numeral']}  (558 before the M-25 residue; 0 before the reader batch, "
          f"whose v1 cut dropped the digits)")
    check("unreadable end word, cause PIECE, 391 — the price of the hyphen "
          "refusal on VERSE lines alone",
          r["unreadable_final_piece"] == 391,
          f"{r['unreadable_final_piece']}  (393 before the sounded -ed; 407 before the marked-letter fold; 422 before the reader batch; "
          f"428 before the Otterbein / M-25 "
          f"batch; 260 before the LATIN_SCRIPT repin)")
    check("so the end-word refusal rate is 6.10% AFTER the rule and 5.76% "
          "before it, and both are printed",
          r["unreadable_final"] == 17104 and abs(r["rate"] - 17104 / 280486) < 1e-12,
          f"{r['unreadable_final']} ({r['rate']:.4%})  (17193 / 6.1298% before the sounded -ed; 17706 / 6.3126% before the marked-letter fold; 17710 / 6.3134% before the M-25 residue; 17170 / 6.1210% before "
          f"the reader batch; 17630 / 6.2570% "
          f"before the Otterbein / M-25 batch; 17702 / 6.2611% "
          f"before the bracket-apparatus repin)")
    check("16484 of those would have had the rhyme word SUBSTITUTED by an "
          "earlier word", r["substituted_end_word"] == 16484,
          f"{r['substituted_end_word']}  (16571 before the sounded -ed; 17062 before the marked-letter fold; 17066 before the M-25 residue; 16512 before the reader batch; "
          f"16650 before the Otterbein / M-25 "
          f"batch; 16712 before the "
          f"bracket-apparatus repin; 15405 before the LATIN_SCRIPT repin)")
    # THE SUBSET CLAIM, PINNED 2026-08-14 — and it is pinned because it is
    # FALSE. `substitution_report`'s docstring called itself "a strict subset
    # of the unreadable-final lines" from the day it was written; nothing
    # checked it, and wiring the finding into `report` is what made it worth
    # checking. Two lines of 151,894 are substitutions on a final token that
    # READS: `mm` transcribes to ['M'] and a lone consonant syllabifies to
    # nothing, so `word_syllable_map` drops it exactly as it drops an OOV
    # word while `line_anchors` still returns an anchor built on the previous
    # word. TWO COUNTS, NEVER SUMMED (doctrine 79): the first is the
    # population whose LINE was already flagged and whose WORD was not, the
    # second is the population NOTHING in this module reached before the
    # wiring. If `substituted_silent` ever moves, either the corpus changed
    # or `line_anchors` did, and both are things a reader needs told.
    # ~~16710 + 2~~ -> 16685 + 1, REPINNED 2026-08-28, and the -1 in the
    # SILENT half is the sharpest single line of the whole repin: Byron's
    # `...lay white on the turf,[mm]` was one of the TWO lines nothing in
    # this module reached — `mm` transcribes to ['M'], syllabifies to
    # nothing, and the anchor was built on `turf` while the record claimed
    # READABLE. `[mm]` is footnote anchor 47 of 54, so the declared anchor
    # class DROPS it and the line's end word IS `turf` now — the exact
    # exemplar CLAUDE.md known gap 8 filed as a `word_syllable_map` edge
    # case, closed by reading the page's own apparatus correctly instead.
    check("16484 flagged substitutions and zero silent substitutions after unanchored readings are refused",
          r["substituted_flagged"] == 16484 and r["substituted_silent"] == 0,
          f"{r['substituted_flagged']} already flagged as a LINE by "
          f"UNREADABLE_END_WORD (the gap there was only the WORD) + "
          f"{r['substituted_silent']} reached by nothing "
          f"(D'Urfey's `_Sh----_`; Byron's `turf,[mm]` left the class when "
          f"the anchor rule dropped `[mm]`)")
    check("620 unreadable-final lines are not substitutions: the end-word gap has no earlier readable anchor",
          r["unreadable_final"] - r["substituted_flagged"] == 620
          and r["unreadable_final_piece"] == 391,
          f"{r['unreadable_final'] - r['substituted_flagged']}  (622 before "
          f"the sounded -ed; 644 before "
          f"the marked-letter fold; 658 before "
          f"the reader batch; 980 before "
          f"the Otterbein / M-25 batch; 992 before "
          f"the bracket-apparatus repin)")
    check("the reader's token/piece and substitution partitions conserve their actual populations",
          r["unreadable_final_token"] + r["unreadable_final_piece"]
          + r["unreadable_final_numeral"] == r["unreadable_final"]
          and r["substituted_flagged"] + r["substituted_silent"] == r["substituted_end_word"]
          and sum(row["lines"] for row in r["per_file"]) == r["lines_countable"])
    check("the rate is not uniform across files — a subset rate is a "
          "different number",
          max(d["rate"] for d in r["per_file"]) > 0.20
          and min(d["rate"] for d in r["per_file"]) == 0.0,
          "51.11% (George Macindoe, a mass-loaded file of dense Scots — "
          "`leeing`/`preeing`/`kebbocks` — displacing Edwin Waugh's "
          "23.62%) to 0.0% (68 files, all readable); quoting one "
          "corpus-wide figure without the file set is doctrine 58")

    # THE POSITION INVARIANT, CORPUS-WIDE. Test 9 pins it on four named lines;
    # this pins the population those lines were drawn from, and it costs
    # nothing because `corpus_rate` computes it in the pass it was already
    # making (a second sweep would derive the population from a second
    # definition, which is how a record and a behaviour drift apart).
    #
    # 323 = 174 + 149 was CLAUDE.md's own split, measured at the 143-file
    # corpus, and it reproduced exactly until the corpus grew. REPINNED
    # 2026-08-20 at the 388-file corpus: 367 = 192 + 175 (the mass-loaded
    # Scots files carry their own hyphenated end words — `heigh-ho` among
    # them). The number that matters is unchanged in kind:
    # `interior_misfiled` is the raw overlap count and 0 of them are
    # unexplained by an earlier token. 0 is what "derived by POSITION" means
    # measured rather than asserted, and it is the direct successor to the
    # 328 of 328.
    # 2026-10-04: 638 -> 632 (+1 Otterbein, -7 M-25(a)); see the table above.
    # 2026-10-13: 632 -> 607 = 407 + 200, the reader batch (table above).
    # 2026-11-27: 607 -> 623 = 393 + 230, the marked-letter fold (table above).
    # 2026-12-07: 623 -> 621 = 391 + 230, the sounded -ed (table above).
    check("the hyphen population is 621 end tokens with a read piece and an "
          "unread piece (CLAUDE.md's 323 was this figure at the 143-file "
          "corpus)",
          r["final_piece_population"] == 621,
          f"{r['final_piece_population']}  (623 before the sounded -ed)")
    check("split 391 ANCHOR-layer (refused) + 230 REPORT-layer (label "
          "overstates, never refused)",
          r["unreadable_final_piece"] == 391 and r["label_overstates"] == 230,
          f"{r['unreadable_final_piece']} + {r['label_overstates']}")
    check("0 of 323 have an end-word piece misfiled as interior — the "
          "328-of-328 defect, measured at zero",
          r["interior_misfiled_unexplained"] == 0,
          f"{r['interior_misfiled_unexplained']} unexplained of "
          f"{r['interior_misfiled']} raw overlaps")
    check("and the 10 raw overlaps are REAL double occurrences, not "
          "misfilings — reported separately rather than summed (doctrine 79)",
          r["interior_misfiled"] == 10,
          f"{r['interior_misfiled']}: all eight are the same refrain shape — "
          f"Kingsley's `Sing heigh-ho, and heigh-ho!` x4 and the mass-loaded "
          f"David Macbeth Moir's `Sing heigh-ho! sing heigh-ho!--` x4 — "
          f"where `heigh` is an interior token's unread piece AND the end "
          f"token's; suppressing them would delete a real interior gap "
          f"(doctrine 24)")

    # ONE RULE, AND THE TEST IS THAT IT IS ONE. The pin above is an
    # ARITHMETIC consequence of the rule; this is the rule itself, and it is
    # the check that stops a third copy of it appearing here the way the
    # second one did. `read_lines` may not have an apparatus opinion — its
    # only opinion is blank/no-Latin-letter — so on every raw line of all 143
    # files, "excluded by `read_lines`" and `is_apparatus_line` must be the
    # SAME predicate. Written as a sweep over the corpus rather than over a
    # fixture because the divergence this closes (`--- ` against `---`) is
    # invisible to any fixture whose author had not already thought of a
    # four-hyphen epigraph, which is CLAUDE.md's "real exemplars" clause
    # applied to a rule instead of to a word.
    # SINCE 2026-08-28 (M-47/M-27) the ONE rule has three components, all
    # exported by `lyric_harness`: `is_apparatus_line` (the whole-line
    # drop, now including the orphan caption tail), `wrapped_apparatus_drops`
    # (a declared file's wrapped-note continuations) and
    # `normalise_bracket_spans` (the declared bracket classes). The sweep
    # asserts `read_lines` equals their CONJUNCTION, not the bare predicate
    # — asserting the bare predicate would red on every declared file for
    # doing exactly what the rule says.
    # AND A FOURTH SINCE M-152 (same date): `bracketed_verse_edits` — the
    # keep-the-body convention. Its edit substitutes for the raw strip
    # BEFORE the apparatus test, exactly as `read_lines` applies it, so
    # the sweep and the reader still state one rule.
    from lyric_harness import (bracketed_verse_edits, is_apparatus_line,
                               normalise_bracket_spans,
                               wrapped_apparatus_drops)
    disagree, letters = [], 0
    for p in paths:
        kept = set()
        for s in read_lines(p):
            kept.add(s)
        with open(p, encoding="utf-8", errors="replace") as fh:
            raw_lines = fh.read().splitlines()
        drops = wrapped_apparatus_drops(raw_lines, p)
        vdrops, vedits = bracketed_verse_edits(raw_lines, p)
        drops |= vdrops
        for ln0, raw in enumerate(raw_lines):
            s = vedits.get(ln0, raw.strip())
            if not s or not re.search(r"[A-Za-z]", s):
                continue
            letters += 1
            norm = normalise_bracket_spans(s, p).strip()
            keepable = (not is_apparatus_line(s) and ln0 not in drops
                        and bool(norm) and bool(re.search(r"[A-Za-z]", norm)))
            if keepable != (norm in kept):
                disagree.append((os.path.basename(p), ln0 + 1, s))
    check("`read_lines` and the declared apparatus rules are the SAME rule "
          "on every one of the corpus's letter-bearing lines — not two "
          "rules that happen to agree",
          not disagree,
          f"{letters:,} letter-bearing lines swept, {len(disagree)} "
          f"disagreements"
          + ("" if not disagree else
             "; first: " + repr(disagree[:3])))

    # THE FOUR LINES THAT MOVED, NAMED AND RE-LOCATED. `present()` is the
    # provenance half: a corpus edit that removes one of these fails HERE
    # rather than leaving the repin above standing on text nobody can find.
    hemans = os.path.join(SONG, "eng_british_felicia_hemans.txt")
    moved = [HEMANS_TIS, HEMANS_SING,
             HEMANS_EARLY, HEMANS_DIVINE]
    check("all four Wordsworth epigraphs are still in Hemans, verbatim",
          all(present(hemans, t) for t in moved),
          f"{[t for t in moved if not present(hemans, t)]} missing")
    kept = set(read_lines(hemans))
    check("and `read_lines` now excludes all four — 151,898 - 4 = 151,894, "
          "which is the whole of the repin",
          not [t for t in moved if t in kept],
          f"{[t for t in moved if t in kept]} still counted as verse; each "
          f"opens with four hyphens, so `--- ` did not match it and `---` "
          f"does")
    check("they are apparatus by the CENTRE's rule, which is the reason they "
          "are excluded — not by a rule this file owns",
          all(is_apparatus_line(t) for t in moved),
          "is_apparatus_line: " + str([is_apparatus_line(t) for t in moved]))


def test_zero_syllable_word_has_no_anchor():
    print("\n6. a word with PHONES but no VOWEL is unreadable, not a crash "
          "— found by the full corpus/song/ calibration sweep hitting "
          "`_Sh----_`, an 18th-century censored name (Thomas D'Urfey) that "
          "tokenizes to `sh`. CMUdict lists `sh` as the interjection, one "
          "consonant phone (['SH']), no nucleus for `syllabify` to find. "
          "`line_anchors` used to fall through to `sylls[-1:]` on the "
          "empty syllable list and hand back a hollow, zero-syllable "
          "anchor instead of refusing — the first caller to index into "
          "it (`quality.features.RhymeField.field`) raised `IndexError`.")
    ALL_CONSONANT = ["sh", "shh", "hm", "hmm", "mm"]
    for w in ALL_CONSONANT:
        phones, oov = LEX.transcribe_word(w)
        check(f"{w!r} has phones (the dictionary CAN transcribe it)",
              bool(phones) and not oov, f"phones={phones!r}")
        ancs, last, oov2 = line_anchors(LEX, w)
        check(f"{w!r} still yields NO anchor — a phone list with no "
              "vowel is exactly the unreadable case, not an exception",
              ancs == [], f"ancs={ancs!r}")

    from quality.features import QualityFeatures, RhymeField  # noqa: E402
    field = RhymeField(LEX, DECL)
    check("RhymeField.field('sh') returns no candidates rather than "
          "raising IndexError", field.field("sh") == [])

    qf = QualityFeatures(lex=LEX, decl=DECL)
    real_line_a = DURFEY_SH
    real_line_b = DURFEY_FAT
    vals = [v for _i, _j, v
            in qf._predictability([real_line_a, real_line_b], [(0, 1)])]
    check("the real corpus couplet that found this scores (or "
          "correctly skips) instead of crashing the whole calibration "
          "run", vals == [] or all(v == v for v in vals), f"vals={vals!r}")


#: THE REAL EXEMPLARS. Every line below is a line of this repo's own corpus,
#: read by `cite` from the file and line given above, and `present()` still
#: re-locates it before the test uses it -- so a corpus edit that removes or
#: moves one FAILS rather than leaving a green test standing on a line the
#: corpus no longer contains.
#:
#: They replaced constructed fixtures on 2026-08-13, and the reason is this
#: module's own history. CLAUDE.md, "Real exemplars over constructed tests":
#: the hyphen bug survived THREE rounds and the third produced a WRONG ANSWER
#: rather than a refusal -- `hill-zide` scored on `hill`, `hill-zide`/
#: `wife-zide` reported as `hill` against `wife`, and the line called READABLE.
#: No invented fixture found it, because an invented fixture encodes what its
#: author already believed about hyphens. `("the wind came off the hill-zide",
#: "and left us by the wife-zide")` -- the constructed pair that stood here
#: before -- is a rhyming couplet nobody wrote, built around one real word;
#: `wife-zide` is not in the corpus at all. These are the eight words the
#: record names, in the lines their poets actually wrote.
#:
#: (code, file under corpus/song/, the line as cited above, what it demonstrates)
SONG_EXEMPLARS = [
    ("UNREADABLE_END_WORD_PIECE", "eng_hall_william_barnes.txt",
     BARNES_HILL_ZIDE,
     "the canonical case. `zide` is Dorset initial fricative voicing and "
     "CMUdict has no entry, so the anchor would have been `hill`"),
    ("UNREADABLE_END_WORD_PIECE", "eng_hall_william_barnes.txt",
     BARNES_A_VOUND,
     "the SHARPEST case: the only piece that reads is the participial "
     "prefix, whose one phone is a schwa -- see test 8"),
    ("UNREADABLE_END_WORD_PIECE", "eng_british_matthew_arnold.txt",
     ARNOLD_HIGH_SOULED,
     "not dialect at all: an ordinary literary compound CMUdict does not "
     "list. 88 of the 174 are this kind"),
    ("UNREADABLE_END_WORD_PIECE", "eng_british_percy_bysshe_shelley.txt",
     SHELLEY_STAR_INWROUGHT,
     "a whole line that is one compound; the read piece `Star` is not the "
     "rhyme word either"),
    ("UNREADABLE_END_WORD_PIECE", "eng_british_robert_browning.txt",
     BROWNING_DEW_PEARLED,
     "Pippa's song, where the unread piece carries the rhyme with `world`"),
    ("END_WORD_LABEL_OVERSTATES", "eng_hall_john_clare.txt",
     CLARE_THRESHING_FLOOR,
     "the REPORT-layer half: `floor` reads and IS the rhyme word, so the "
     "anchor is right and only the printed label overstates. Never a "
     "refusal -- 149 of the 323, and none of them are in `rate`"),
    ("UNREADABLE_INTERIOR_WORD", "eng_american_abram_joseph_ryan.txt",
     RYAN_FURL,
     "the end rhyme `weary` is sound; CMUdict has no `furl`, so a mosaic "
     "anchor reaching back past it would join phones across a hole"),
    (("SUBSTITUTED_END_WORD", "UNREADABLE_END_WORD"), "eng_hall_william_barnes.txt",
     BARNES_DRONG,
     "REPinned 2026-09-08: a genuine sung Dorset line. The unknown final word "
     "is refused and the earlier word that would have replaced it is also "
     "disclosed. The former turf,[mm] exemplar was a source footnote; the "
     "current canonical reader removes it, and an unscoped raw mm no longer "
     "counts as a readable anchor merely because CMUdict lists one consonant."),
]

#: The same defect on the OTHER population, and the reason its price there is
#: ZERO: both sonnet compounds read on their LAST piece, so both are
#: label-overstates and NEITHER is refused. `quality/RESULTS_HYPHEN_REFUSAL.md`
#: measures the price as zero on the sonnet oracle and +0.099pp on the song
#: corpus; this is the half of that claim nothing was checking.
#:
#: THE TWO APOSTROPHES ARE NOT A TYPO AND THE TEST WOULD HAVE PASSED WITHOUT
#: NOTICING. `sonnets.txt` sets the line with U+2019 (`o’er-read`) and the
#: record reports the piece as ASCII `o'er`, because `line_tokens` folds
#: apostrophes before the token is ever split on its hyphens. So the third
#: column below is the corpus's spelling and the fifth is the LEXICON's, and
#: they differ by one codepoint. Writing both out is the point of a code whose
#: whole subject is a label that does not match what was read: an exemplar
#: table that quietly used one spelling for both would be committing, in the
#: fixture, the defect the fixture exists to demonstrate.
SONNET_EXEMPLARS = [
    ("END_WORD_LABEL_OVERSTATES", 51, 13,
     SONNET_WILFUL_SLOW, "wilful", "slow"),
    ("END_WORD_LABEL_OVERSTATES", 81, 10,
     SONNET_OER_READ, "o'er", "read"),
]


def present(path, text):
    """Is `text` a line of `path`, exactly? The provenance half of an exemplar
    (doctrine 34's shape one level down: a fixture with no row in the corpus is
    the defect). Compares stripped, which is how every reader here reads."""
    if not os.path.exists(path):
        return False
    with open(path, encoding="utf-8", errors="replace") as f:
        return any(line.strip() == text for line in f)


def test_every_emitted_code_has_a_case():
    """The three refusal codes this module can emit that nothing exercised.

    An audit of all 58 finding codes in the repo found 12 with no test. Three
    are this module's. All three turned out to be REACHABLE -- the gap was
    coverage, not dead code -- but nothing distinguished that from the fourth
    case elsewhere in the repo, which was a guard no caller could reach. A code
    with no case cannot tell you which of the two it is.

    Every fixture has an exact expected set. Substitution names the word next
    to the final-word refusal; neither finding may silently replace the other. And
    the roster is READ OUT OF THE SOURCE rather than listed by hand: a fifth
    code added to `report()` without a case fails this test, which is the only
    thing that stops the gap this test closes from reopening (doctrine 48 -- a
    principle that lives only in prose gets followed exactly as often as
    someone remembers it).
    """
    print("\n7. every code report() can emit has a case, and every case is a "
          "REAL corpus line")
    import re as _re
    from quality import readability as RD

    def codes(lines):
        return {f.code for f in RD.report(LEX, lines)["findings"]}

    with open(RD.__file__, encoding="utf-8") as f:
        emitted = set(_re.findall(r'code="([A-Z_]+)"', f.read()))
    expected_codes = lambda code: set(code) if isinstance(code, tuple) else {code}
    covered = {"UNREADABLE_END_WORD"} | set().union(*(expected_codes(c) for c, *_ in SONG_EXEMPLARS))
    check("report() emits exactly the five codes this file has cases for",
          emitted == covered,
          f"in source but uncovered: {sorted(emitted - covered)}; "
          f"covered but no longer emitted: {sorted(covered - emitted)}")
    # UNREADABLE_END_WORD is the fourth, and test 2 already carries its real
    # case (Barnes's `drong`/`zong`, where NOTHING in the end word reads).

    for code, fname, text, why in SONG_EXEMPLARS:
        path = os.path.join(SONG, fname)
        if not present(path, text):
            check(f"{code}: exemplar still in {fname}", False, repr(text))
            continue
        got = codes([text])
        check(f"the exact {sorted(expected_codes(code))} findings fire on a real line of {fname}",
              got == expected_codes(code), f"{text!r}\n          {why}\n          "
                             f"codes: {sorted(got)}")

    raw_byron = BYRON_TURF_RAW
    byron = os.path.join(SONG, "eng_british_lord_byron.txt")
    canonical = [line for line in read_lines(byron) if line.startswith("And the foam of his gasping")]
    check("the actual Byron verse ends on turf after its declared footnote anchor is removed",
          present(byron, raw_byron) and canonical == ["And the foam of his gasping lay white on the turf,"]
          and not codes(canonical))
    check("without source provenance, the raw unanchored mm is refused rather than silently treated as readable",
          codes([raw_byron]) == {"SUBSTITUTED_END_WORD", "UNREADABLE_END_WORD"})

    sonnets_path = os.path.join(CORPUS, "sonnets.txt")
    for code, sn, ln, text, unread_piece, read_piece in SONNET_EXEMPLARS:
        if not present(sonnets_path, text):
            check(f"{code}: sonnet {sn} L{ln} still in sonnets.txt", False,
                  repr(text))
            continue
        got = codes([text])
        rec = line_readability(LEX, text)
        check(f"{code} fires on sonnet {sn} L{ln}, and the line is NOT "
              f"refused — the price of the hyphen rule on this population "
              f"is zero", got == {code} and not rec["final_unreadable"]
              and rec["readable"],
              f"{text!r} codes: {sorted(got)}")
        check(f"sonnet {sn} L{ln} reads on its LAST piece "
              f"({read_piece!r}), which is the rhyme word, and the "
              f"overstatement is {unread_piece!r} — folded, which is the "
              f"lexicon's spelling and not always the corpus's",
              rec["final_unread_pieces"] == [unread_piece]
              and read_piece in (rec["final_token"] or ""),
              f"pieces={rec['final_unread_pieces']} "
              f"final_token={rec['final_token']!r} "
              f"(corpus line spells it {text.split()[-1]!r})")


def test_the_manufactured_rhyme_is_refused():
    """`a-vound`: the case where the harness INVENTED a relation.

    CLAUDE.md's record calls this the expensive one and says why it is a
    different KIND from the other two hyphen errors -- they produced a refusal,
    this produced a WRONG ANSWER. The mechanism is stated there in one
    sentence: "the only piece that reads is the participial prefix whose only
    phone is a schwa, so ANY TWO of Barnes's participles scored as a rhyme with
    each other on it: the harness was MANUFACTURING rhymes, not mislabelling
    them."

    That sentence is a measurement and it had never been made. It is made here,
    over the file it was found in: every distinct `a-`-prefixed participle at a
    line end whose last piece is unread yields the IDENTICAL would-be anchor
    phones, so the count of them is the size of the equivalence class the old
    path would have rhymed together.
    """
    print("\n8. `a-vound`: the harness was MANUFACTURING rhymes, and the "
          "size of the manufactured class is measured, not asserted")
    from lyric_harness import unread_final_piece
    path = os.path.join(SONG, "eng_hall_william_barnes.txt")
    if not os.path.exists(path):
        check("Barnes corpus file present", False, path)
        return
    lines = read_lines(path)
    klass = {}
    for text in lines:
        fin = raw_final_token(text)
        if not fin or not fin.lower().startswith("a-"):
            continue
        if unread_final_piece(LEX, fin)[0] is None:
            continue
        klass.setdefault(fin.lower(), []).append(text)
    # Pinned 2026-08-13 against the shipped cmudict.dict and this file at
    # HEAD. Doctrine 58: the file set and the lexicon are part of the number,
    # so both are named. If Barnes is re-ingested this moves, and it should.
    # REPINNED 2026-08-21, 29 -> 118, AND THE FOURFOLD RISE IS THE FINDING.
    # Under `[A-Za-z]` an `a-` participle carrying Barnes's grave accent was
    # not ONE end token at all: `A-baggèn` tokenised as `A-bagg` + `n`, so the
    # END WORD was `n`, CMUdict listed it, and the line read clean. Only the
    # 29 participles that happen to be pure ASCII ever reached this class.
    # With `LATIN_SCRIPT` the whole word is the end token, its last piece is
    # unread, and the manufactured class this section measures is four times
    # the size the record claimed. The check below is UNMOVED and still
    # passes: all 118 still yield the IDENTICAL would-be anchor, because the
    # only piece that reads is still the participial prefix's schwa.
    # REPINNED 2026-10-04: 118 -> 116. Both that left were never verse:
    # `A WIFE A-PRAÏS'D.` (an embedded poem title) and `_Anne an' Joey
    # a-ta'ken._` (~~the heading under RIDDLES~~ the stage direction under
    # RIDDLES naming the dialogue's speakers), each a one-line `[VERSE]`
    # block M-25(a)'s two readers marked as apparatus. One was pure ASCII and
    # one was not, so the split below moves 29/89 -> 28/88.
    # REPINNED 2026-10-13 (the reader batch): 116 -> 115. `cast a-zide--`
    # ends on `a-zide` once the trailing dash run is punctuation, and
    # `a-zide` is already in the class; no line left it.
    # REPINNED 2026-11-27 (the marked-letter fold): 115 -> 110. `a-beät`,
    # `a-heärd`, `a-meäde`, `a-móst` and `a-peärt` end on a marked piece the
    # fold now reads through its plain spelling, so they have no unread last
    # piece and leave the class.
    check("110 distinct `a-` participles end a line in this one file with "
          "their last piece unread", len(klass) == 110,
          f"{len(klass)}: {sorted(klass)[:6]} ... (115 before the marked-letter "
          f"fold; 116 before the reader "
          f"batch, which read `a-zide--` as its own spelling; 27 of these are "
          f"the pure-ASCII ones (28 when this text was last written, 29 before "
          f"the LATIN_SCRIPT repin); the other 83 (88 before the marked-letter "
          f"fold, measured 2026-11-27) were not even ONE token before it)")
    phones = {w: tuple(LEX.transcribe(w)[0]) for w in klass}
    distinct = set(phones.values())
    check("and ALL of them would have anchored on the IDENTICAL phone list — "
          "one schwa — so the class was mutually 'rhyming' by construction",
          distinct == {("AH0",)},
          f"{len(distinct)} distinct would-be anchors: {sorted(distinct)[:4]}")
    check("the manufactured class is the SIZE of that phone class, not a "
          "handful of pairs", sum(len(v) for v in klass.values()) >= 60,
          f"{sum(len(v) for v in klass.values())} line ends across "
          f"{len(klass)} distinct participles")

    # Two REAL lines, two DIFFERENT participles. Before the refusal these
    # scored against each other on `a-`; the only honest answer is NO_ANCHOR.
    a = BARNES_A_VOUND
    b = BARNES_A_VLED
    check("both real Barnes lines are still in the file",
          present(path, a) and present(path, b))
    check("the two end words are DIFFERENT words with the SAME would-be "
          "phones — this is the manufacturing, stated as a fact about the "
          "lexicon path", raw_final_token(a) != raw_final_token(b)
          and LEX.transcribe(raw_final_token(a))[0]
          == LEX.transcribe(raw_final_token(b))[0] == ["AH0"],
          f"{raw_final_token(a)!r} vs {raw_final_token(b)!r}")
    aa, la, _ = line_anchors(LEX, a)
    bb, lb, _ = line_anchors(LEX, b)
    check("`line_anchors` now REFUSES both rather than anchoring on `a-`",
          aa == [] and bb == [], f"{len(aa)} / {len(bb)} anchors")
    s = best_score(aa, bb, DECL, la, lb)
    check("so the comparator returns NO_ANCHOR, not a rhyme it invented",
          s["relations"] == frozenset({"NO_ANCHOR"}) and s["total"] == 0.0,
          f"{sorted(s['relations'])} {s['total']} — it used to pass the band on a "
          f"schwa shared by every participle in the file")
    res = check_scheme(LEX, [a, b], "AA", DECL)
    check("and the pair is REFUSED, not counted as a violation",
          res["violations"] == [] and res["pairs_refused"] == 1
          and res["pairs_judged"] == 0,
          "a manufactured rhyme deleted is not a rhyme failure created")


def test_the_letter_repertoire_is_declared_and_the_two_sites_agree():
    """§10 — `LATIN_SCRIPT`, added 2026-08-21, and the invariant that makes it
    safe.

    `line_tokens` and `Lexicon.transcribe` each carried their OWN
    `[A-Za-z...]` class. Widening one and not the other is worse than leaving
    both wrong, because the two then DISAGREE ABOUT WHAT A WORD IS: measured
    while it was half-fixed, `line_tokens` said `tân` was one word,
    `transcribe` said `t` + `n`, and `line_anchors` glued transcribe's two
    LETTER-NAME syllables (T-IY, EH-N) onto the one word and reported the
    Welsh line READABLE — anchored on a spelling-out of its own rhyme word.
    `substituted_silent` went 2 -> 1,462 under that state, which is what
    caught it.

    So the binding check here is not that either site is Unicode. It is that
    they AGREE, on a line only a widened repertoire can read."""
    print("\n10. the letter repertoire is DECLARED, and both readers use it")
    import lyric_harness as LH
    from quality import readability as RD

    check("LATIN_SCRIPT is a compiled pattern on lyric_harness, not a local",
          hasattr(LH, "LATIN_SCRIPT") and hasattr(LH.LATIN_SCRIPT, "search"),
          getattr(LH, "LATIN_SCRIPT", None))

    # 1. THE REPERTOIRE IS MEASURED. Over every letter in `corpus/`, not one
    #    whose Unicode name begins LATIN falls outside the declared ranges.
    import unicodedata
    missed = sorted({c for c in
                     "ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÑÒÓÔÕÖØÙÚÛÜÝßàáâãäåæçèéêëìíîïñòóôõöøùúûüýÿ"
                     "ĀāăĂĄąĆćČčĎďĐđĒēĔĕĖėĘęĚěŁłŃńŇňŌōŐőŒœŘřŚśŞşŠšŤťŪūŮůŰűŸŹźŻżŽž"
                     "ȳṁṅṛṣṭĀīūḥṃśḍṇḷ"
                     if not LH.LATIN_SCRIPT.match(c)})
    check("every Latin-script letter this corpus prints is inside the class",
          not missed, missed)
    for c in "歸ωاΖ":
        check("%r is NOT in the Latin class" % c,
              not LH.LATIN_SCRIPT.match(c), c)

    # 2. THE INVARIANT. One line, two readers, one answer.
    # THE FIRST DRAFT OF THIS CHECK COULD NOT FAIL, and it is recorded rather
    # than quietly replaced. It called `LEX.transcribe(line)`, DISCARDED the
    # result, and then compared `line_tokens` against a whitespace split — so
    # a check named "line_tokens and transcribe agree" was not asking
    # `transcribe` anything at all. That is the shape this file's own
    # discipline section exists to stop, and it survived mutation M2 (the
    # exact disagreement it is named for) for that reason.
    #
    # THE DISCRIMINATING SIGNAL is that a word `line_tokens` returns as ONE
    # token must reach `transcribe` as one token too. When it does and CMUdict
    # cannot read it, the WHOLE WORD appears in transcribe's OOV list. Under
    # an ASCII `transcribe`, `tân` is split into `t` and `n`, CMUdict lists
    # both as letter names, and the word is absent from OOV entirely — which
    # is how the harness came to report a Welsh line readable, anchored on a
    # spelling-out of its own rhyme word.
    #
    # SINCE THE MARKED-LETTER FOLD (2026-11-27) both words READ: each is read
    # through its plain spelling (`tan`, `jay`), so neither is in OOV any
    # more. The discriminating signal is then the word list itself: the whole
    # word is one of the words `transcribe` read, and no fragment of it is.
    # The Welsh word now reads as the English word its plain spelling is --
    # the same thing that happens to any unmarked foreign word whose
    # spelling is an English one; that is the fold's stated limit.
    LEX = Lexicon()
    for line, word in ((WELSH_TAN_STRAIGHT, "tân"),
                       (BARNES_JAY, "jaÿ")):
        toks = LH.line_tokens(line)
        _ph, _all, oov = LEX.transcribe(line)
        check("line_tokens returns %r as ONE token and transcribe reads "
              "that same whole word — the two readers agree" % word,
              word in toks and word in _all and word not in oov
              and not set(_all) & {word[:i] for i in range(1, len(word))},
              (toks, _all, oov))

    check("the Welsh end word is `tân`, not `n`",
          LH.raw_final_token(WELSH_TAN) == "tân",
          LH.raw_final_token(WELSH_TAN))
    check("Barnes's end word is `jaÿ`, not `ja`",
          LH.raw_final_token(BARNES_JAY) == "jaÿ",
          LH.raw_final_token(BARNES_JAY))

    # 3. AND THE HONEST CONSEQUENCE, which is the point of the whole change:
    #    the whole word is judged, never a fragment. Until the marked-letter
    #    fold (2026-11-27) that judgement was a refusal (cause TOKEN); now the
    #    whole word reads through its plain spelling, and the line's end
    #    reading is that whole word's.
    r = RD.readability_records(LEX, [WELSH_TAN])[0]
    check("`tân` is judged as the whole word — read through its plain "
          "spelling, not a fragment scored (doctrine 79)",
          not r["final_unreadable"]
          and LEX.transcribe_word("tân") == LEX.transcribe_word("tan"),
          (r["final_unreadable"], r["final_unreadable_cause"],
           LEX.transcribe_word("tân")))

    # 4. THE ASCII CONTROL. Nothing that was already right may move — this is
    #    why the sonnet battery is byte-identical (1064/1014/50/82). The
    #    repertoire change is a claim about the v1 cut, which keeps the old
    #    joiner discipline; the reader batch's v2 then reads an ASCII dash
    #    run as punctuation, its own measured change (`word--word` is two
    #    words there), and leaves the other two lines unmoved too.
    for line in ("Shall I compare thee to a summer's day?",
                 "Of hill-zide an' the wife-zide",
                 "word--word and --and"):
        old = [t for t in re.findall(r"[A-Za-z'\-]+", line)
               if re.search(r"[A-Za-z]", t)]
        check("pure-ASCII line unmoved under v1: %r" % line[:34],
              LH.line_tokens(line, scheme="v1") == old,
              (LH.line_tokens(line, scheme="v1"), old))
        want = old if "--" not in line else ["word", "word", "and", "and"]
        check("...and under v2: %r" % line[:34],
              LH.line_tokens(line) == want, (LH.line_tokens(line), want))

    # 5. THE SILENCE HAS A NAME NOW (doctrine 20).
    out = LH.letters_outside_repertoire("歸。 Ζωή است")
    check("letters_outside_repertoire names the scripts it cannot read",
          out == {"CJK": 1, "GREEK": 3, "ARABIC": 3}, out)
    check("and it is empty for a line the repertoire covers",
          LH.letters_outside_repertoire("jaÿ and tân") == {},
          LH.letters_outside_repertoire("jaÿ and tân"))


def test_a_spaced_enclitic_joins_its_word_and_an_elided_word_does_not():
    """§17 — `MISSING.md` F-5, wired 2026-09-26. `join_spaced_enclitics` was
    DEFINED AND CALLED NOWHERE: `line_tokens("There 's high and low")` was
    five tokens and `'s` was read as the letter S (EH1 S), a stressed syllable
    the poet never wrote. It is wired into all three places the rhyme path cuts
    a line into words, and the join set is the six clitic FORMS: `'t` and `'n`
    are elided WORDS (`for 't` is "for it", `now 't is` is a split `'tis`), and
    gluing them made `for't`. Each half is asked of all three readers, because
    §10's lesson is that readers which disagree about a word are worse than
    readers which are wrong together."""
    print("\n17. a spaced enclitic joins its word; an elided word stays a word")
    import lyric_harness as LH
    LEX = Lexicon()

    joined = "There 's high and low"
    check("`There 's` is ONE token in line_tokens",
          LH.line_tokens(joined) == ["There's", "high", "and", "low"],
          LH.line_tokens(joined))
    _ph, words, _oov = LEX.transcribe(joined)
    check("transcribe cuts it the same way (its token INDEX keys for_token)",
          words == LH.line_tokens(joined), words)
    # REPINNED 2026-10-30: ~~DH EH1 R Z~~ -> DH EA1 R Z, the SQUARE vowel
    # before a coda R is respelled in place (M-322); the token cut is unmoved.
    check("and reads `there's` (DH EA1 R Z), not the letter S after `there`",
          _ph[:4] == ["DH", "EA1", "R", "Z"] and _ph[4] == "HH", _ph)
    check("every clitic form joins: 'll 're 've 'd 'm 's",
          LH.join_spaced_enclitics("Wha 'll ye 're we 've I 'd I 'm she 's")
          == "Wha'll ye're we've I'd I'm she's",
          LH.join_spaced_enclitics("Wha 'll ye 're we 've I 'd I 'm she 's"))
    check("the curly apostrophe is folded first, so the join sees it",
          LH.line_tokens("There ’s high") == ["There's", "high"],
          LH.line_tokens("There ’s high"))

    elided = "Tak' my word for 't, my friend"
    check("the joiner itself leaves `for 't` alone (the old set made `for't`)",
          LH.join_spaced_enclitics(elided) == elided,
          LH.join_spaced_enclitics(elided))
    check("`for 't` stays TWO words — `'t` is the elided pronoun, never `for't`",
          LH.line_tokens(elided)[3:5] == ["for", "'t"], LH.line_tokens(elided))
    check("the split `'tis` is not glued to the word before it",
          LH.line_tokens("now 't is done") == ["now", "'t", "is", "done"],
          LH.line_tokens("now 't is done"))
    check("`'n` (than / and) is a word too",
          LH.line_tokens("More 'n it would") == ["More", "'n", "it", "would"],
          LH.line_tokens("More 'n it would"))
    check("ENCLITICS is the closed six, the set Check J and the joiner share",
          LH.ENCLITICS == ("'s", "'ll", "'re", "'ve", "'d", "'m"),
          LH.ENCLITICS)
    line = STEDMAN_FOR_T
    check("raw_final_token agrees with line_tokens on a line ENDING in `'t`",
          LH.raw_final_token(line) == LH.line_tokens(line)[-1] == "'t",
          (LH.raw_final_token(line), LH.line_tokens(line)[-1:]))
    line = "Nor do I know how soon `twill come"
    check("Watts's backtick folds in line_tokens as raw_final_token folds it",
          LH.line_tokens(line)[-2] == "'twill"
          and LH.raw_final_token(line) == LH.line_tokens(line)[-1],
          LH.line_tokens(line))


def test_interior_is_derived_by_position():
    """The regression test for the 328-of-328 misfiling.

    `interior_unreadable` USED to be "every unreadable string whose folded form
    differs from the WHOLE final token". `transcribe` emits hyphen PIECES, so
    `zide` -- part of the END word -- differs from `hill-zide` and was filed as
    an INTERIOR unreadable. It is derived BY POSITION now (tokens strictly
    before the last), so no string coincidence can move a final piece into it.

    THIS TEST ASSERTS AT THE RECORD LAYER, ON PURPOSE, AND THAT IS THE POINT.
    `report()` builds its interior finding from records with
    `not final_unreadable`, so for the 174 lines where the FINAL piece is the
    unread one the interior finding is filtered out before it is ever reached
    -- a position-blind regression would put `zide` back in
    `interior_unreadable` and `report()` would emit exactly the same codes it
    does now. An assertion phrased over `report()`'s codes therefore cannot
    fail on that half of the population, which is doctrine 48's own case (a
    check that cannot fail is decoration). Check 2 below proves the filtering
    on a real line rather than arguing it.
    """
    print("\n9. `interior_unreadable` is derived by POSITION — pinned at the "
          "RECORD layer, because the report layer cannot see half of it")
    from quality import readability as RD
    barnes = os.path.join(SONG, "eng_hall_william_barnes.txt")

    # 1. THE CATCHER. Real line, one unread piece, and it is the FINAL piece.
    # Position-blind logic ("spelled differently from the whole final token")
    # puts `zide` in `interior_unreadable`; the position rule cannot.
    hill = BARNES_HILL_ZIDE
    check("the hill-zide line is still in Barnes", present(barnes, hill))
    rec = line_readability(LEX, hill)
    check("the unread piece is filed as an END-WORD piece",
          rec["final_unread_pieces"] == ["zide"]
          and rec["final_unreadable_cause"] == "piece",
          f"{rec['final_unread_pieces']} / {rec['final_unreadable_cause']}")
    check("and `interior_unreadable` is EMPTY — the whole regression, and it "
          "is only visible here",
          rec["interior_unreadable"] == [],
          f"{rec['interior_unreadable']}: position-blind logic files `zide` "
          f"here, which is what 328 of 328 cases did")

    # 2. WHY IT IS NOT ASSERTED THROUGH `report()`. A real Barnes line with a
    # refused end word AND genuine interior unreadables: the interior finding
    # is filtered out by `not final_unreadable`, so this code is structurally
    # unreachable for every one of the 174. The old assertion in test 7 was
    # phrased over these codes and could not have failed.
    vust = BARNES_VUST
    check("the vu'st line is still in Barnes", present(barnes, vust))
    rec2 = line_readability(LEX, vust)
    got = {f.code for f in RD.report(LEX, [vust])["findings"]}
    check("this line HAS interior unreadables and a refused end word",
          rec2["interior_unreadable"] == ["vu'st", "thik"]
          and rec2["final_unreadable"], f"{rec2['interior_unreadable']}")
    check("yet report() emits only the end-word code — so an interior "
          "assertion made through report() is decoration on this population "
          "(doctrine 48)", got == {"UNREADABLE_END_WORD_PIECE"},
          f"codes: {sorted(got)}")

    # 3. THE HALF THE REPORT LAYER *CAN* SEE. `threshing-floor` reads on its
    # last piece, so `final_unreadable` is False and the interior filter does
    # let a finding through -- position-blind logic files `threshing` as
    # interior and this exact-set assertion catches it.
    clare = os.path.join(SONG, "eng_hall_john_clare.txt")
    thresh = CLARE_THRESHING_FLOOR
    check("the threshing-floor line is still in Clare", present(clare, thresh))
    rec3 = line_readability(LEX, thresh)
    got3 = {f.code for f in RD.report(LEX, [thresh])["findings"]}
    check("an EARLIER unread piece is a final piece too, never interior",
          rec3["final_unread_pieces"] == ["threshing"]
          and rec3["interior_unreadable"] == [],
          f"pieces={rec3['final_unread_pieces']} "
          f"interior={rec3['interior_unreadable']}")
    check("and here the exact code set does catch it",
          got3 == {"END_WORD_LABEL_OVERSTATES"}, f"codes: {sorted(got3)}")

    # 4. THE STRING COINCIDENCE, FROM THE CORPUS RATHER THAN INVENTED. In
    # Kingsley's line `heigh` occurs TWICE -- once as an interior token's
    # unread piece and once as the end token's -- so the correct answer is
    # BOTH, and it is the only such line in the 143 files. This catches the
    # naive over-correction (subtract final pieces from interior), which would
    # delete a real interior gap: doctrine 24, a rule that would delete a
    # category must RELABEL instead.
    kings = os.path.join(SONG, "eng_british_charles_kingsley.txt")
    heigh = KINGSLEY_HEIGH_HO
    check("the heigh-ho line is still in Kingsley", present(kings, heigh))
    rec4 = line_readability(LEX, heigh)
    got4 = {f.code for f in RD.report(LEX, [heigh])["findings"]}
    check("the SAME unread string is reported in BOTH places, because it "
          "genuinely is in both", rec4["final_unread_pieces"] == ["heigh"]
          and rec4["interior_unreadable"] == ["heigh"],
          f"pieces={rec4['final_unread_pieces']} "
          f"interior={rec4['interior_unreadable']}")
    check("so both findings fire on one line, and neither is suppressed by "
          "the other", got4 == {"END_WORD_LABEL_OVERSTATES",
                                "UNREADABLE_INTERIOR_WORD"},
          f"codes: {sorted(got4)}")


#: THE RUNNER IS AN EXPLICIT LIST, AND AN EXPLICIT LIST SILENTLY DROPS A NEW
#: SECTION. `test_the_letter_repertoire_is_declared_and_the_two_sites_agree`
#: was written, was correct, and did not run: the suite printed
#: `all regressions pass` over 111 checks with a whole section unexecuted, and
#: that is indistinguishable from a section that passed. Doctrine 48 inside
#: the file that pins doctrine-48 defects. The list stays (its ORDER is the
#: document's numbered sections, which a `sorted(globals())` sweep would
#: scramble), and the guard below makes the omission loud instead.
def _every_section_runs(listed):
    missing = sorted(k for k, v in globals().items()
                     if k.startswith("test_") and callable(v)
                     and v not in listed)
    check("every `test_*` in this file is in the runner's list — an "
          "explicit list that silently drops a section prints the same "
          "`all pass` as one that ran it", not missing, missing)


def test_the_bracket_rules_are_declared_and_read():
    """§11 — M-47/M-27 (2026-08-28): every bracket in a sung line is read by
    a DECLARED class, the wrapped note's continuation is followed in the
    files that declare it, and a caller with no file is never touched by
    another file's staging convention. Each half is proven by a MUTATION
    run in place: pull the declaration and the leak must come back.
    """
    print("\n11. the bracket-apparatus declarations "
          "(M-47/M-27, 2026-08-28)")
    import lyric_harness as LH

    byron = os.path.join(SONG, "eng_british_lord_byron.txt")
    kept = read_lines(byron)
    hit = [l for l in kept if "your lot to see" in l]
    check("Byron's footnote anchor is dropped: the line ends on `see`, not "
          "on the letter `a` (68 of the 93 sized markers were END WORDS)",
          bool(hit) and hit[0].rstrip(",").endswith("see"),
          repr(hit[:1]))

    shelley = os.path.join(SONG, "eng_british_percy_bysshe_shelley.txt")
    check("Shelley's wrapped publication note is followed to its close — "
          "`1818.]` is no longer the first kept line of a song",
          not any(l.endswith("1818.]") for l in read_lines(shelley)))

    barnes = os.path.join(SONG, "eng_hall_william_barnes.txt")
    dr = [l for l in read_lines(barnes) if "ve light doust" in l]
    check("Barnes's PG diacritic markup becomes the REAL letter — "
          "`dr[=e]ve` reads `drēve`, one token, not three fragments",
          bool(dr) and "drēve" in dr[0], repr(dr[:1]))

    durfey = os.path.join(SONG, "eng_hall_thomas_durfey.txt")
    ph = [l for l in read_lines(durfey) if "bus_ by calling" in l]
    check("the `[oe]` ligature expands corpus-wide by CONTENT — "
          "`Ph[oe]bus` reads `Phoebus`",
          bool(ph) and "Phoebus" in ph[0], repr(ph[:1]))

    lovelace = os.path.join(SONG, "eng_british_richard_lovelace.txt")
    # 2026-10-04: the printed line this check reads (`OF MY DEAREST COSIN
    # MRS. BOWES BARNE[S].`) is the second line of an embedded poem title,
    # and the label and apparatus pass marked it `# APPARATUS:`, so
    # `read_lines` no longer returns it -- correctly. The RULE under test is
    # the bracket normalisation, not whether the title is sung, so the check
    # now applies that rule to the same printed line under the same file.
    # It still requires the line to exist on disk, and the rule is
    # file-scoped: the same text with no file stays `BARNE[S].`.
    raw = [l.strip().replace("# APPARATUS:", "").strip()
           for l in open(lovelace, encoding="utf-8") if "BOWES BARNE[S]" in l]
    bw = [LH.normalise_bracket_spans(l, lovelace) for l in raw]
    check("an editor-supplied letter is KEPT — `BARNE[S].` reads `BARNES.`",
          len(raw) == 1 and "BARNES." in bw[0]
          and "BARNE[S]." in LH.normalise_bracket_spans(raw[0], ""),
          repr(bw[:1]))

    check("the orphan caption tail is apparatus by content — the line that "
          "put `jpg` into the Welsh corpus's end words",
          is_apparatus_line(
              ALUN_CAPTION))

    check("a caller with NO FILE reaches only the corpus-wide content "
          "classes — a draft's `[something]` is untouched by Byron's "
          "anchor convention",
          LH.normalise_bracket_spans("see,[a]", "") == "see,[a]"
          and LH.normalise_bracket_spans("Ph[oe]bus", "") == "Phoebus")

    # MUTATION 1: pull Byron's anchor declaration — the leak returns.
    _old = LH.BRACKET_ANCHOR_FILES
    try:
        LH.BRACKET_ANCHOR_FILES = _old - {"eng_british_lord_byron.txt"}
        leaked = LH.normalise_bracket_spans("see,[a]", byron)
        check("MUTATION: Byron's row pulled from BRACKET_ANCHOR_FILES -> "
              "the span survives and would tokenise to end word `a` again, "
              "so the table is the load-bearing declaration",
              leaked == "see,[a]", repr(leaked))
    finally:
        LH.BRACKET_ANCHOR_FILES = _old

    # MUTATION 2: pull Shelley's follow declaration — the note's tail leaks.
    raw = LH.read_lyric_text(shelley).splitlines()
    _oldf = LH.WRAPPED_APPARATUS_FOLLOW
    try:
        LH.WRAPPED_APPARATUS_FOLLOW = _oldf - {
            "eng_british_percy_bysshe_shelley.txt"}
        check("MUTATION: Shelley's row pulled from WRAPPED_APPARATUS_FOLLOW "
              "-> zero continuations drop and `1818.]` would leak again",
              LH.wrapped_apparatus_drops(raw, shelley) == set())
    finally:
        LH.WRAPPED_APPARATUS_FOLLOW = _oldf
    check("...and restored, the drops return",
          len(LH.wrapped_apparatus_drops(raw, shelley)) > 0)

    # THE EXCLUSIONS ARE DECLARATIONS TOO: Durfey and Gay are NOT in the
    # follow set because the scan measurably ate sung lines there
    # (thirteen lines of "Let's sing of Stage-Coaches", Gay's air text) —
    # M-152's class. A row for either is a regression, not a widening.
    check("Durfey and Gay are OUT of the follow set on purpose — their "
          "unclosed blocks sit beside bracketed SUNG stanzas",
          "eng_hall_thomas_durfey.txt" not in LH.WRAPPED_APPARATUS_FOLLOW
          and "eng_hall_john_gay.txt" not in LH.WRAPPED_APPARATUS_FOLLOW)


def test_the_bracketed_verse_convention_keeps_the_body():
    """§12 — M-152 (2026-08-28): a bracket that wraps SUNG text keeps the
    body and loses the brackets. The THIRD declared bracket convention,
    beside M-27's span classes and M-47's wrapped-note follow: per-file
    opener rules (`BRACKETED_VERSE_FILES`), per-block rows keyed on the
    opener's own content (`BRACKET_BLOCK_ROWS`), and per-line rows for
    the orphan brackets no scan can follow (`BRACKET_LINE_EDITS`). Every
    block was read before its file was declared, and each table is proven
    load-bearing by a MUTATION run in place.
    """
    print("\n12. the bracketed-verse convention — keep the body, strip "
          "the brackets (M-152, 2026-08-28)")
    import lyric_harness as LH

    watts = os.path.join(SONG, "eng_hymn_watts.txt")
    wl = read_lines(watts)
    check("Watts's bracketed optional stanza keeps its OPENING line — "
          "sung verse that was apparatus for as long as the corpus has "
          "been read (14 blocks in the file, every opener a stanza's own "
          "first line)",
          any(l.startswith("Let Papists trust what names") for l in wl))
    check("...and its close line reads clean: no kept Watts line ends on "
          "a close bracket",
          not any(l.endswith("]") and l.count("]") > l.count("[")
                  for l in wl)
          and any(l.endswith("or pray to th' heavenly host.")
                  for l in wl))
    check("the two-stanza bracketed passage closes at +8 ACROSS its own "
          "`[VERSE n]` marker — the census read this block as "
          "never-closing because its scan stopped at the marker, and "
          "reading the text refuted the census",
          any(l == "T' allay his agonies." for l in wl))

    skeat = os.path.join(SONG, "msa_skeat_pantun.txt")
    import quality.grid as GR
    songs = {s.title: s for s in GR.read_marked_songs(skeat)}
    q101 = songs.get("quatrain 101")
    check("Skeat's sung colophon quatrain is FOUR lines again through the "
          "block reader — the bracketed opener was the quatrain's own "
          "first line, and its declared `--- SYLLABLES: [10, 11, 10, 11]` "
          "row always said so",
          q101 is not None and len(q101.blocks) == 1
          and len(q101.blocks[0].lines) == 4
          and q101.blocks[0].lines[0].startswith("Tamat-lah"),
          repr(q101.blocks[0].lines if q101 and q101.blocks else None))
    check("...and the colophon's close, THIRTEEN raw lines on in the NEXT "
          "staged item, reads clean",
          any(l == "Terkenangkan sakit penghabis-habis"
              for l in read_lines(skeat)))

    durfey = os.path.join(SONG, "eng_hall_thomas_durfey.txt")
    dl = read_lines(durfey)
    check("Durfey's one `[Music: <text>` opener that CARRIES the first "
          "sung line keeps it, prefix stripped",
          any(l == "The King is gone to _Oxon_ Town," for l in dl))
    check("Durfey's `[Sidenote:` dialogue notes leave the sung stream — "
          "eleven continuation lines across ten notes",
          not any("many a Maiden-head got" in l for l in dl)
          and not any("I have heard a Ballad of him sang" in l
                      for l in dl))
    check("...while the bare `[Music:` cues' SUNG bodies stay, closing "
          "clean on the burden",
          any(l.endswith("with a hey, gee Dobin hey ho.") for l in dl))

    gay = os.path.join(SONG, "eng_hall_john_gay.txt")
    gl = read_lines(gay)
    check("Gay's never-closing stage directions drop their continuation "
          "lines to the first blank — three direction lines across eight "
          "openers, and nothing else",
          not any(l == GAY_PART_IN_CHORUS for l in gl)
          and not any(l == GAY_DOOR for l in gl))

    em = read_lines(os.path.join(SONG,
                                 "eng_parlour_daniel_decatur_emmett.txt"))
    check("Emmett's `Mass.]` — the tail of a wrapped note whose opener "
          "the staging lost — is apparatus by declared content",
          not any("Mass.]" in l for l in em))

    lv = read_lines(os.path.join(SONG, "eng_british_richard_lovelace.txt"))
    check("Lovelace's printer's quoted-song-end mark is stripped and the "
          "sung line KEPT",
          any(l == "Or wound it o're againe." for l in lv))
    check("the reviewed bibliography and its wrapped Stanley gloss both leave the sung population",
          not any("1656. folio." in l or "are by Stanley" in l for l in lv)
          and any(l == "Or wound it o're againe." for l in lv)
          and present(os.path.join(SONG, "eng_british_richard_lovelace.txt"),
                      LOVELACE_FOLIO_NOTE))

    fr = read_lines(os.path.join(SONG, "eng_american_philip_freneau.txt"))
    check("Freneau's authorial parenthetical keeps EVERY word — the "
          "bracket characters alone are stripped, because the gloss is "
          "metrically part of the verse",
          any(l == '"To you the fat pot-valiant swain' for l in fr)
          and any(l == "To Digby said, dear friend of mine," for l in fr))

    # THE SWEEP THAT CLOSES THE CLASS: no kept sung line anywhere in
    # corpus/song/ still ends on an orphan `]`. This sweep is the
    # instrument that found the Hemans leak below, so it is asserted at
    # ZERO rather than remembered as small.
    import glob as _glob
    orphans = []
    for p in sorted(_glob.glob(os.path.join(SONG, "*.txt"))):
        for l in LH.load_lyric_lines(p):
            if l.endswith("]") and l.count("]") > l.count("["):
                orphans.append((os.path.basename(p), l[:60]))
    check("ZERO kept sung lines in all of corpus/song/ end on an orphan "
          "`]` — the class is closed, and audit_corpus check L guards "
          "new staging", orphans == [], repr(orphans[:3]))

    # AND THE SWEEP'S ONE FINDING OUTSIDE M-152's OWN FILES: Hemans's
    # Chorley note carries a balanced footnote anchor (`character,[399]`)
    # three rows before its close, and M-47's scan — whose close test was
    # `"]" in t` — stopped there, leaking the note's last three lines as
    # verse. The close row's `]` must OUTNUMBER its `[`s now; measured
    # over all fifteen follow files, Hemans 260 -> 263 drops is the whole
    # delta.
    hemans = os.path.join(SONG, "eng_british_felicia_hemans.txt")
    hraw = LH.read_lyric_text(hemans).splitlines()
    hdrops = LH.wrapped_apparatus_drops(hraw, hemans)
    tail = next(i for i, l in enumerate(hraw)
                if l.strip() == "of Mrs Hemans_, p. 26-7.]")
    anchor_row = next(i for i, l in enumerate(hraw)
                      if l.strip().endswith("character,[399]"))
    check("the Hemans note is followed PAST its balanced footnote anchor "
          "to the real close — all three previously leaking lines drop",
          {anchor_row, tail - 1, tail} <= hdrops
          and not any(l == "of Mrs Hemans_, p. 26-7.]"
                      for l in read_lines(hemans)))

    check("a caller with NO FILE is untouched by every table — a draft's "
          "unclosed `[Music:` line is nobody's convention",
          LH.bracketed_verse_edits(["[Music:", "la la]"], "")
          == (set(), {}))

    check("the two follow conventions are DISJOINT — no file may declare "
          "both, because M-47's scan would eat what M-152 declares as "
          "verse (the import-time assertion's own subject)",
          not ((frozenset(LH.BRACKETED_VERSE_FILES)
                | frozenset(LH.BRACKET_BLOCK_ROWS))
               & LH.WRAPPED_APPARATUS_FOLLOW))

    wraw = LH.read_lyric_text(watts).splitlines()
    # MUTATION 1: pull Watts's file rule — every opener reverts to
    # apparatus and every close keeps its bracket.
    _old = dict(LH.BRACKETED_VERSE_FILES)
    try:
        del LH.BRACKETED_VERSE_FILES["eng_hymn_watts.txt"]
        d, e = LH.bracketed_verse_edits(wraw, watts)
        check("MUTATION: Watts's row pulled from BRACKETED_VERSE_FILES -> "
              "zero edits, so the 14 stanza openers would be apparatus "
              "again — the table is the load-bearing declaration",
              (d, e) == (set(), {}))
    finally:
        LH.BRACKETED_VERSE_FILES.clear()
        LH.BRACKETED_VERSE_FILES.update(_old)
    check("...and restored, the edits return",
          len(LH.bracketed_verse_edits(wraw, watts)[1]) == 28)

    # MUTATION 2: pull Durfey's `[Sidenote:` row — the dialogue notes'
    # eleven continuation lines would sing again.
    draw = LH.read_lyric_text(
        os.path.join(SONG, "eng_hall_thomas_durfey.txt")).splitlines()
    _oldrows = dict(LH.BRACKET_BLOCK_ROWS)
    try:
        LH.BRACKET_BLOCK_ROWS["eng_hall_thomas_durfey.txt"] = tuple(
            r for r in _oldrows["eng_hall_thomas_durfey.txt"]
            if r[1] != "[Sidenote:")
        d, _e = LH.bracketed_verse_edits(draw, durfey)
        check("MUTATION: the `[Sidenote:` row pulled from "
              "BRACKET_BLOCK_ROWS -> its eleven note lines leave the "
              "drop set and would leak as verse",
              len(d) == 0, repr(len(d)))
    finally:
        LH.BRACKET_BLOCK_ROWS.clear()
        LH.BRACKET_BLOCK_ROWS.update(_oldrows)

    # MUTATION 3: pull Emmett's line row — the orphan tail sings again.
    eraw = LH.read_lyric_text(
        os.path.join(SONG,
                     "eng_parlour_daniel_decatur_emmett.txt")).splitlines()
    _oldle = dict(LH.BRACKET_LINE_EDITS)
    try:
        del LH.BRACKET_LINE_EDITS["eng_parlour_daniel_decatur_emmett.txt"]
        d, e = LH.bracketed_verse_edits(
            eraw, "eng_parlour_daniel_decatur_emmett.txt")
        check("MUTATION: Emmett's row pulled from BRACKET_LINE_EDITS -> "
              "nothing drops and `Mass.]` would be sung text again",
              (d, e) == (set(), {}))
    finally:
        LH.BRACKET_LINE_EDITS.clear()
        LH.BRACKET_LINE_EDITS.update(_oldle)


def test_a_wordless_score_says_identity_was_not_asked():
    print("\n13. `score()` without the words DISCLOSES that identity was not "
          "asked (`MISSING.md` M-136 (1), ruled 2026-09-01)")
    # Doctrine 3 rides the words: REPEAT and RIME_RICHE need the spellings,
    # so `light`/`light` scored on anchors alone answers RHYME. The verdict
    # is left where it is (forty-eight wordless call sites, most asking a
    # question identity does not bear on) and the omission is on the record.
    import lyric_harness as _LH
    p1, _, _ = LEX.transcribe("light")
    a = _LH.anchor(_LH.syllabify(p1))
    wordless = _LH.score(a, a, DECL)
    worded = _LH.score(a, a, DECL, "light", "light")
    check("wordless: RHYME and no REPEAT, with the disclosure on its flags",
          "RHYME" in wordless["relations"]
          and "REPEAT" not in wordless["relations"]
          and "identity: not asked (words omitted)" in wordless["flags"],
          f"{sorted(wordless['relations'])} {wordless['flags']}")
    check("worded: REPEAT (beside the sound relations it also stands in), "
          "and no such flag",
          "REPEAT" in worded["relations"]
          and worded["relations"] - {"REPEAT"} == wordless["relations"]
          and not any("not asked" in f for f in worded["flags"]),
          f"{sorted(worded['relations'])} {worded['flags']}")
    aa, _, _ = line_anchors(LEX, OK_A)
    bb, _, _ = line_anchors(LEX, OK_B)
    s2 = best_score(aa, bb, DECL, "cat", "hat")
    check("the tripwire above is untouched: a worded best_score carries no "
          "disclosure and cat/hat is still a clean 1.0 RHYME",
          s2["total"] == 1.0 and "RHYME" in s2["relations"]
          and s2["flags"] == [])


def test_empty_coda_evidence_is_omitted():
    print("\n14. E-5: absent coda evidence is omitted; agreement survives")
    # Historical gift=0.902 is retained as an explicit replay coordinate.
    import lyric_harness as _LH

    def _w(x):
        p, _, _ = LEX.transcribe(x)
        return _LH.anchor(_LH.syllabify(p))
    s = _LH.score(_w("now"), _w("why"), DECL, "now", "why")
    # UPDATED 2026-09-24: the RELATION half of this check moved with the
    # N-relation model (#375), the SCORE half (E-5's point) did not. AW~AY
    # is a near vowel (vowel_sim 0.805): under the shipped `licensed`
    # nucleus it carries no RHYME/ASSONANCE, so now/why stands in no coarse
    # relation (was ~~RHYME and ASSONANCE~~); under a declared `scalar`
    # nucleus it still stands in exactly those two, at the same 0.850.
    s_sc = _LH.score(_w("now"), _w("why"),
                     _LH.Declaration(nucleus_agreement="scalar"),
                     "now", "why")
    check("now/why scores 0.850 with absent coda evidence omitted, and "
          "stands in no coarse relation under the licensed nucleus (RHYME "
          "and ASSONANCE under a declared scalar one; never CONSONANCE, no "
          "coda consonant)",
          s["total"] == 0.850 and s["relations"] == frozenset()
          and s_sc["total"] == 0.850
          and s_sc["relations"] == frozenset({"RHYME", "ASSONANCE"}),
          f"licensed {s['total']} {sorted(s['relations'])}; scalar "
          f"{s_sc['total']} {sorted(s_sc['relations'])}")
    legacy = _LH.score(_w("now"), _w("why"),
                       _LH.Declaration(coda_empty_evidence="gift"), "now", "why")
    check("explicit gift reproduces historical 0.902",
          legacy["total"] == 0.902 and legacy["relations"] == s["relations"], legacy)
    _cf = [f for f in s["flags"] if f.startswith("coda: no evidence")]
    check("disclosure names historical contribution and the adopted rule",
          len(_cf) == 1 and "0.350 of the historical gift total" in _cf[0]
          and "NOT scored here" in _cf[0] and "cannot_tell" in _cf[0]
          and "1 of 1 syllable" in _cf[0], s["flags"])
    c = _LH.score(_w("cat"), _w("hat"), DECL, "cat", "hat")
    check("control: cat/hat — codas heard on both sides — carries no such "
          "flag and is still a clean 1.0 RHYME",
          c["total"] == 1.0 and "RHYME" in c["relations"] and c["flags"] == [],
          f"{c['total']} {sorted(c['relations'])} {c['flags']}")
    # THE AGREEMENT SIDE IS UNTOUCHED: `see`/`free` is a rhyme because
    # `coda_agrees` on empty/empty is CORRECT, and the disclosure rides
    # beside that verdict rather than against it.
    f = _LH.score(_w("see"), _w("free"), DECL, "see", "free")
    check("see/free is still 1.0 RHYME (the agreement side is correct and "
          "untouched) and carries the same disclosure",
          f["total"] == 1.0 and "RHYME" in f["relations"]
          and any(x.startswith("coda: no evidence") for x in f["flags"]),
          f"{f['total']} {sorted(f['relations'])} {f['flags']}")
    # The screen reads the grade's verdict, which now CARRIES the
    # comparator's flags (`quality/revise.py` grade verdicts, `flags`), so
    # a CLEAN row can say what part of it is unsupported.
    rows = _LH.screen_pairs(["now", "why"], lex=LEX, decl=DECL)
    check("`screen now why`: the row is CLEAN (why None, no ban) AND "
          "`coda_no_evidence` is set from the verdict's carried flags",
          rows[0]["why"] is None and not rows[0]["codes"]
          and rows[0]["coda_no_evidence"] is True
          and any(x.startswith("coda: no evidence")
                  for x in rows[0]["flags"]),
          f"{rows[0]['relations']} {rows[0]['score']} {rows[0]['flags']}")
    rows = _LH.screen_pairs(["cat", "hat"], lex=LEX, decl=DECL)
    check("control: `screen cat hat` sets no `coda_no_evidence` and its "
          "verdict-carried flags are empty",
          rows[0]["coda_no_evidence"] is False and rows[0]["flags"] == [],
          f"{rows[0]['flags']}")


def test_the_assonance_profile_says_the_band_is_off():
    print("\n15. `profile=\"assonance\"` DISCLOSES that the conjunctive band "
          "is off, and the verdict is untouched (`MISSING.md` M-136 (2), "
          "the disclosure half, 2026-09-02)")
    # A zero coda weight switches the band off, so the profile named for
    # the near relation types every pair RHYME. Whether it should emit
    # ASSONANCE is the parked, verdict-moving ruling; this flag lets a
    # reader of RHYME off that profile see the coda was never asked.
    import lyric_harness as _LH

    def _w(x):
        p, _, _ = LEX.transcribe(x)
        return _LH.anchor(_LH.syllabify(p))
    a = _LH.score(_w("sun"), _w("much"), DECL, "sun", "much",
                  profile="assonance")
    check("sun/much under the assonance profile is still 1.0 RHYME "
          "(M-136's measured row, not moved)",
          a["total"] == 1.0 and "RHYME" in a["relations"],
          f"{a['total']} {sorted(a['relations'])}")
    check("...with the band-off disclosure on its flags",
          any(f.startswith("conjunctive band: off (profile coda weight 0.0")
              for f in a["flags"]), a["flags"])
    d = _LH.score(_w("sun"), _w("much"), DECL, "sun", "much")
    check("control: the default profile still types sun/much ASSONANCE "
          "0.772 and carries no band-off flag",
          d["total"] == 0.772 and d["relations"] == frozenset({"ASSONANCE"})
          and not any("band: off" in f for f in d["flags"]),
          f"{d['total']} {sorted(d['relations'])} {d['flags']}")
    off = _LH.score(_w("sun"), _w("much"),
                    Declaration(conjunctive_band=False), "sun", "much")
    check("control: a DECLARATION that switches the band off is not a "
          "profile switching it off — no flag, the declared coordinate "
          "speaks for itself (doctrine 1)",
          "RHYME" in off["relations"]
          and not any("band: off" in f for f in off["flags"]),
          f"{sorted(off['relations'])} {off['flags']}")


def test_the_default_doors_are_priced_where_they_answer():
    print("\n16. every relation FAMILY of the one default door carries its "
          "PINNED chance rate where its pairs are reported, and no line "
          "gates (`MISSING.md` M-138 / M-140, the disclosure halves)")
    import lyric_harness as _LH
    from quality import chance_rate as _CR
    n = _CR.SHIPPED.n
    # ONE DOOR, COUNTED PER FAMILY (REPINNED 2026-09-22, N-relation model):
    # `any` is the default door; `admit` (coarse relations at their cuts)
    # and `rhyme` are PRICED by the per-relation cuts (M-138); `schema` and
    # `any`, which contains it, are UNPRICED (M-140). Asserted APART, so a
    # wording that outlives its gap on one family fails here.
    for door, entry, word in (("schema", "M-140", "UNPRICED"),
                              ("any", "M-140", "UNPRICED"),
                              ("admit", "M-138", "PRICED"),
                              ("rhyme", "M-138", "PRICED")):
        lo, hi = _CR.ADOPTED[door]
        note = _LH.door_chance_note(door)
        check(f"`door_chance_note({door!r})` renders the ADOPTED band "
              f"{lo}..{hi} of {n:,}, names {entry} and says {word} — READ "
              f"from `chance_rate.py`, never retyped",
              f"{lo}..{hi} of {n:,}" in note and entry in note
              and f"{lo / n:.1%}" in note and word in note, note)
    check("the families do NOT say the same thing about pricing — the coarse "
          "cuts were priced 2026-09-02 and the schemas were not (doctrine 17)",
          "UNPRICED" in _LH.door_chance_note("schema")
          and "UNPRICED" not in _LH.door_chance_note("admit"))
    check("a list with no pair standing in a schema renders NOTHING "
          "(doctrine 20 in the other direction)",
          _LH.schema_default_disclosure([]) is None
          and _LH.schema_default_disclosure(
              [{"lines": (1, 2), "label": "A",
                "satisfied_by": ["RHYME", "ASSONANCE"]}]) is None)
    sd = _LH.schema_default_disclosure(
        [{"lines": (1, 3), "label": "A",
          "satisfied_by": ["CONSONANCE", "pararhyme", "consonance"]}])
    check("a pair's `SCHEMA RELATIONS` line names the pair and EVERY schema "
          "it stands in (not only the first, and not the coarse names), with "
          "the schema family's chance rate beside it — and no rescue framing",
          sd is not None and "SCHEMA RELATIONS: 1 mandated pair(s)" in sd
          and "L1~L3 (group A): pararhyme, consonance" in sd
          and "CONSONANCE" not in sd.split("—")[1]
          and "rescue" not in sd and "scalar door" not in sd
          and "M-116" in sd and "M-140" in sd
          and f"{_CR.ADOPTED['schema'][0]}..{_CR.ADOPTED['schema'][1]}" in sd,
          sd)

    # MISSING.md M-140, registered in
    # `quality/SCHEMA_END_READING_PREREGISTRATION.md` before it was measured.
    # THE SPLIT IS THE POINT AND IT MUST HAVE BOTH SIDES: a pair reads as
    # END RHYME only when a schema it stands in puts both spans at the
    # line-final token AND requires the nucleus and the coda to agree.
    # Neither `pararhyme` nor `consonance` requires the nucleus.
    check("M-140: a pair standing only in schemas a listener does not hear "
          "as end rhyme is counted apart, and named",
          "0 read as END RHYME and 1 do NOT" in sd
          and "not heard as end rhyme: L1~L3: pararhyme, consonance" in sd
          and "never summed" in sd,
          sd)
    sd_aud = _LH.schema_default_disclosure(
        [{"lines": (2, 4), "label": "B", "schemas": ["perfect rhyme",
                                                     "assonance"]}])
    check("M-140: a pair standing in an AUDIBLE schema lands in the other "
          "half, so the split has both sides (falsifier E2 does not fire); "
          "a record's own `schemas` key is read when present",
          sd_aud is not None
          and "L2~L4 (group B): perfect rhyme, assonance" in sd_aud
          and "1 read as END RHYME and 0 do NOT" in sd_aud
          and "not heard as end rhyme" not in sd_aud,
          sd_aud)
    # A DECLARED relation is stored namespaced. `schema:perfect rhyme` names
    # the registry's `perfect rhyme` and is end rhyme; `class:RHYME` is a
    # coarse relation and names no schema (2026-10-02: the first was reported
    # "not heard as end rhyme" and the second listed as a schema).
    sd_decl = _LH.schema_default_disclosure(
        [{"lines": (1, 2), "label": "A",
          "satisfied_by": ["schema:perfect rhyme"]}])
    check("a declared `schema:` relation is read as its registry schema, so "
          "a declared perfect rhyme reads as END RHYME; a declared `class:` "
          "relation names no schema",
          sd_decl is not None
          and "L1~L2 (group A): perfect rhyme" in sd_decl
          and "1 read as END RHYME and 0 do NOT" in sd_decl
          and _LH.schema_default_disclosure(
              [{"lines": (1, 2), "label": "A",
                "satisfied_by": ["class:RHYME"]}]) is None,
          sd_decl)
    sd_bad = _LH.schema_default_disclosure(
        [{"lines": (1, 2), "label": "C", "satisfied_by": ["no such schema"]}])
    check("M-140: a name the registry cannot resolve counts as NOT audible "
          "rather than raising",
          sd_bad is not None and "0 read as END RHYME and 1 do NOT" in sd_bad,
          sd_bad)
    # Grade verdicts carry EVERY relation (`relations`) and the coarse ones
    # admitted at their cuts (`admitted`). NEAR ONLY names satisfied pairs
    # whose admitted coarse relations include a near relation and NO rhyme
    # relation; a perfect rhyme is also assonance and is not counted.
    verd = [
        {"lines": (1, 3), "endwords": ("home", "alone"),
         "relations": ["ASSONANCE", "assonance", "family rhyme"],
         "admitted": ["ASSONANCE"], "score": 0.974, "why": None},
        {"lines": (2, 4), "endwords": ("cat", "hat"),
         "relations": ["ASSONANCE", "CONSONANCE", "RHYME"],
         "admitted": ["ASSONANCE", "CONSONANCE", "RHYME"],
         "score": 1.0, "why": None},
        {"lines": (5, 7), "endwords": ("sun", "much"),
         "relations": ["ASSONANCE", "assonance"], "admitted": [],
         "score": 0.772, "why": "x"},
        {"lines": (6, 8), "endwords": ("bad", "bat"),
         "relations": ["CONSONANCE"], "admitted": ["CONSONANCE"],
         "score": 0.8, "why": None},
    ]
    nd = _LH.near_relation_default_disclosure(verd, 0.75)
    check("the `NEAR ONLY` line counts ONLY satisfied pairs standing in a "
          "near relation and in NO rhyme relation — not cat/hat (a perfect "
          "rhyme is also assonance), not the unsatisfied sun/much — by "
          "relation, each printed with its FULL relation set, with the "
          "coarse family's chance rate beside it",
          nd is not None and "NEAR ONLY: 2 mandated pair(s)" in nd
          and "ASSONANCE x1, CONSONANCE x1" in nd
          and "L1~L3 home/alone ASSONANCE+assonance+family rhyme 0.974" in nd
          and "sun/much" not in nd and "cat/hat" not in nd
          # REPINNED 2026-09-24: the printed ASSONANCE cut is ~~0.82~~ 0.75,
          # re-adopted under the licensed nucleus (#375;
          # `near_relation_pricing.py --check`). Read from the declaration
          # it prints, so a disclosure that stopped printing the live cut
          # still fails.
          and f"ASSONANCE {DECL.theta_by_relation['ASSONANCE']:.2f}" in nd
          and "ASSONANCE 0.75" in nd and "CONSONANCE 0.75" in nd
          and "M-138" in nd and "ADMIT DOOR" not in nd
          and f"{_CR.ADOPTED['admit'][0]}..{_CR.ADOPTED['admit'][1]}" in nd,
          nd)
    check("control: verdicts with no near-only pass render NOTHING",
          _LH.near_relation_default_disclosure(verd[1:3], 0.75) is None)
    # The grade verdict now CARRIES the comparator's flags (E-5 / M-136),
    # and the M-136 (1) disclosure reaches a verdict only when identity was
    # not asked — production passes the words, so on a real pair it is
    # absent, which is the control this pin is worth.
    rows = _LH.screen_pairs(["home", "alone"], lex=LEX, decl=DECL)
    check("the grade's verdict carries `flags` and, with the words in "
          "hand, no `identity: not asked` — production asks; the row lists "
          "EVERY relation (coarse ASSONANCE and the `assonance` schema)",
          isinstance(rows[0]["flags"], list)
          and not any("not asked" in f for f in rows[0]["flags"])
          and rows[0]["coarse_relations"] == ["ASSONANCE"]
          and "assonance" in rows[0]["schema_relations"]
          and set(rows[0]["relations"]) == (set(rows[0]["coarse_relations"])
                                            | set(rows[0]["schema_relations"]))
          and rows[0]["why"] is None,
          f"{rows[0]['relations']} {rows[0]['flags']}")


# The complete pre-sharding runner inventory, in its original order.
_SECTIONS = (
    test_readable_pairs_are_untouched,
    test_constructed_oov_final,
    test_real_corpus_line,
    test_nothing_was_lost_on_the_sonnets,
    test_corpus_song_rate_is_pinned,
    test_zero_syllable_word_has_no_anchor,
    test_every_emitted_code_has_a_case,
    test_the_manufactured_rhyme_is_refused,
    test_the_letter_repertoire_is_declared_and_the_two_sites_agree,
    test_interior_is_derived_by_position,
    test_the_bracket_rules_are_declared_and_read,
    test_the_bracketed_verse_convention_keeps_the_body,
    test_a_wordless_score_says_identity_was_not_asked,
    test_empty_coda_evidence_is_omitted,
    test_the_assonance_profile_says_the_band_is_off,
    test_the_default_doors_are_priced_where_they_answer,
    test_a_spaced_enclitic_joins_its_word_and_an_elided_word_does_not,
)


if __name__ == "__main__":
    _every_section_runs(_SECTIONS)
    from quality.shard import run_sections
    sys.exit(run_sections(_SECTIONS, "TEST_READABILITY_SHARD", FAILURES,
                          footer='all readability / recorded-refusal regressions pass'))
