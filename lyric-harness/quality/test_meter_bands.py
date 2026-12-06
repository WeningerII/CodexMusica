#!/usr/bin/env python3
"""Regressions for the calibration runner (quality/meter_bands.py).

THE ONE CLAIM THAT MATTERS: the envelope is computed over exactly the lines
the preregistration declares — the grader's own reader, exclusion instead of
imputation, nearest-rank percentiles — so the numbers in
RESULTS_METER_BANDS.md are re-derivable and not remembered (doctrine 58).

Sections:
  1  nearest rank — the declared percentile method against hand-computed
     cases, including the edges where an off-by-one would hide
  2  the lyric-line filter — comments, source markers, structure markers and
     blanks are OUT; the words are IN
  3  exclusion, not imputation — a numeral and an OOV token each put the
     line OUT with the cause named; conservation holds exactly
  4  determinism — the same file measures identically twice
  5  a real corpus file — every record obeys 0 <= prominent <= syllables
  6  the proposal is DERIVED — bands equal the named percentiles of the
     measured values, never a copied constant

Run: python3 quality/test_meter_bands.py
"""

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from quality.meter_bands import (AMENDMENT_MIN_KEPT_FRACTION,  # noqa: E402
                                 Calibration, CalibrationRefused,
                                 ExcludedLine, LineRecord, amendment,
                                 lyric_lines, measure_corpus, measure_line,
                                 nearest_rank, per_file_exclusion,
                                 percentile_table, proposed_bands, reader,
                                 reader_trial)

import re  # noqa: E402

import lyric_harness as LH  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402
from quality import fit as FT  # noqa: E402
from quality import meter_bands as MB  # noqa: E402

FAILURES = []

# ---------------------------------------------------------------------------
# THE LINES ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed lines)
# ---------------------------------------------------------------------------
# Six hundred sung lines of 4 to 9 words, letters and ordinary punctuation
# only, are drawn and read in order. Each line a check needs is the first
# drawn line of its kind, and the kind is what the reader the measure reads
# with says of it (`quality.fit.read_line` under the v1 scheme: the tokens
# it refuses, each with its cause, and the units whose prominence it leaves
# undecided). `measure_line` adds nothing to that reading but a tuple, and
# the checks below hold it to exactly that.

def _read(line, phon=None):
    with LH.reader_scheme_scope("v1"):
        return (FT.read_line(line, phon=phon) if phon is not None
                else FT.read_line(line))


def _kind(line, phon=None):
    """-> (the reader's refusal causes, and the undecided-prominence cause
    when a unit carries none), as a set."""
    lu = _read(line, phon)
    causes = {r.cause for r in lu.refused}
    if any(u.prominence is None for u in lu.units):
        causes.add("PROMINENCE_UNDECIDED")
    return causes


def _runs(lu):
    """-> (longest run of prominent units, longest run of weak ones), an
    undecided unit ending both: counted here from the units themselves."""
    best = {1: 0, 0: 0}
    kind, n = None, 0
    for u in lu.units:
        if u.prominence in (0, 1) and u.prominence == kind:
            n += 1
        else:
            kind, n = u.prominence, 1
        if kind in best:
            best[kind] = max(best[kind], n)
    return best[1], best[0]


def _draw():
    drawn = CL.lines(600, "meter-bands/lines",
                     CL.filter_from("4-9", letters=True))
    low = reader("fallback-low")
    adopted = MB.reader(MB.ADOPTED_READER)
    got = {"clean": [], "oov": None, "unresolved": None, "undecided": None,
           "dialect": None, "clot": None, "spread": None, "short": None}
    for line in drawn:
        causes = _kind(line)
        if not causes:
            # a clean line whose count is also the dictionary's
            if (len(got["clean"]) < 6
                    and _read(line).syllables == CL.syllables(line)):
                got["clean"].append(line)
            runs = _runs(_read(line, adopted))
            if got["clot"] is None and runs[0] >= 4:
                got["clot"] = line
            elif got["spread"] is None and runs[0] <= 3 and runs[1] >= 1:
                got["spread"] = line
        elif causes == {"OUT_OF_LEXICON"}:
            if got["oov"] is None:
                got["oov"] = line
            elif (got["dialect"] is None and not _kind(line, low)
                    and len(low.derived(line)) >= 2):
                got["dialect"] = line
        elif causes == {"UNRESOLVED_READING"} and got["unresolved"] is None:
            got["unresolved"] = line
        elif causes == {"PROMINENCE_UNDECIDED"} and got["undecided"] is None:
            got["undecided"] = line
    missing = sorted(k for k, v in got.items()
                     if k != "short" and (v is None or v == []
                                          or (k == "clean" and len(v) < 6)))
    if missing:
        raise SystemExit(f"draw seed {CL.seed()}: 600 drawn lines hold no "
                         f"line of kind {missing}")
    # a line with a numeral, as the collection prints them. Only 34 files
    # print a digit in a sung line of 12 words or fewer, so the pool is
    # allowed to be that narrow (`min_files`); it is every file that has one.
    for line in CL.lines(30, "meter-bands/numeral",
                         lambda l: len(l.split()) <= 12
                         and re.search(r"\d", l) is not None,
                         min_files=30):
        if "NUMERAL" in _kind(line):
            got["numeral"] = line
            break
    else:
        raise SystemExit(f"draw seed {CL.seed()}: no drawn numeral line is "
                         f"refused as a numeral")
    # a line of at most three syllables by the dictionary
    got["short"] = CL.lines(1, "meter-bands/short", CL.filter_from(
        syllable_span="2-3", letters=True))[0]
    return got


DRAWN = _draw()
CLEAN = DRAWN["clean"]
print(f"lines drawn at seed {CL.seed()} (set {CL.SEED_ENV} to draw others): "
      f"{DRAWN}")


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def test_nearest_rank():
    print("\n1. nearest rank, the declared method — hand-computed cases")
    v = [15, 20, 35, 40, 50]
    check("p30 of [15,20,35,40,50] is 20 — ceil(0.30*5)=2, the 2nd smallest "
          "(the textbook nearest-rank case)", nearest_rank(v, 30) == 20,
          nearest_rank(v, 30))
    check("p50 of five values is the 3rd — ceil(2.5)=3, where a floor would "
          "give the 2nd", nearest_rank(v, 50) == 35)
    check("p100 is the maximum", nearest_rank(v, 100) == 50)
    check("p1 of N=5 is the minimum — ceil(0.05)=1",
          nearest_rank(v, 1) == 15)
    check("N=1: every percentile is the one value",
          all(nearest_rank([7], p) == 7 for p in (1, 50, 99, 100)))
    check("the answer is always a value that OCCURS — no interpolation "
          "invented", nearest_rank([1, 2], 50) in (1, 2))
    for bad_args, why in ((([], 50), "a percentile of nothing"),
                          (([1], 0), "p=0 is outside (0, 100]"),
                          (([1], 101), "p=101 is outside (0, 100]")):
        try:
            nearest_rank(*bad_args)
            check(f"refuses {bad_args} — {why}", False, "no refusal raised")
        except CalibrationRefused:
            check(f"refuses {bad_args} — {why}", True)


SYNTH = f"""# author: nobody
# source: fabricated for test_meter_bands section 2
--- TITLE: A TEST
[VERSE 1]
{CLEAN[0]}
{CLEAN[1]}

[CHORUS]
{CLEAN[2]}
"""


def test_lyric_filter():
    print("\n2. the lyric-line filter — structure OUT, words IN")
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "eng_synth.txt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(SYNTH)
        got = lyric_lines(p)
    texts = [t for _, t in got]
    check("exactly the 3 word-lines survive — comments, ---, [markers] and "
          "blanks are all structural", len(got) == 3, texts)
    check("...and they are the right 3, in file order with real line numbers",
          texts == CLEAN[:3]
          and [n for n, _ in got] == [5, 6, 9], got)


def test_exclusion_not_imputation():
    print("\n3. exclusion, not imputation (doctrine 79)")
    syl, prom, derived, causes = measure_line(CLEAN[3])
    check("a clean line is MEASURED — no causes, the dictionary's own "
          "syllable count, plausible prominence, and derived 0 under the "
          "default reader by construction",
          causes == () and syl == CL.syllables(CLEAN[3])
          and 0 < prom <= syl and derived == 0,
          f"{CLEAN[3]!r}: {syl} syllables, {prom} prominent, causes {causes}")
    _, _, _, causes = measure_line(DRAWN["numeral"])
    check("a numeral puts the line OUT with the cause NAMED — its count is a "
          "lower bound, and a lower bound in a percentile is a lie",
          "NUMERAL" in causes, (DRAWN["numeral"], causes))
    _, _, _, causes = measure_line(DRAWN["oov"])
    check("an out-of-lexicon token puts the line OUT with the cause NAMED",
          causes == ("OUT_OF_LEXICON",), (DRAWN["oov"], causes))

    # A line the reader leaves ambiguous belongs in the exclusion test, not
    # the measured pool.
    for text, cause in ((DRAWN["undecided"], "PROMINENCE_UNDECIDED"),
                        (DRAWN["unresolved"], "UNRESOLVED_READING")):
        _, _, _, uncertain = measure_line(text)
        check("pronunciation ambiguity is excluded with its own cause: " + cause,
              cause in uncertain, uncertain)

    with tempfile.TemporaryDirectory() as td:
        with open(os.path.join(td, "eng_synth.txt"), "w",
                  encoding="utf-8") as fh:
            fh.write(SYNTH + DRAWN["numeral"] + "\n")
        cal = measure_corpus(root=td, corpus_glob="eng_*.txt")
    check("conservation holds EXACTLY — measured + excluded == lyric lines "
          "(4 lyric, 3 measured, 1 excluded)",
          cal.lyric_lines == 4 and len(cal.records) == 3
          and len(cal.excluded) == 1,
          f"lyric {cal.lyric_lines}, measured {len(cal.records)}, "
          f"excluded {len(cal.excluded)}")
    check("...and the excluded fraction and cause tally say so",
          cal.excluded_fraction == 0.25
          and cal.exclusion_causes.get("NUMERAL") == 1,
          cal.exclusion_causes)
    try:
        measure_corpus(root="/nonexistent-dir-xyz", corpus_glob="eng_*.txt")
        check("an empty population is REFUSED, not an empty table", False)
    except CalibrationRefused as e:
        check("an empty population is REFUSED, not an empty table",
              "no corpus files" in str(e), str(e)[:70])


def test_determinism():
    print("\n4. determinism — the sweep is a function of the corpus")
    with tempfile.TemporaryDirectory() as td:
        with open(os.path.join(td, "eng_synth.txt"), "w",
                  encoding="utf-8") as fh:
            fh.write(SYNTH)
        a = measure_corpus(root=td, corpus_glob="eng_*.txt")
        b = measure_corpus(root=td, corpus_glob="eng_*.txt")
    check("the same corpus measures identically twice",
          a.records == b.records and a.excluded == b.excluded
          and a.lyric_lines == b.lyric_lines)
    check("...and the sweep RECORDS which declared reader produced it, so "
          "the REPRODUCE line can never name a different run's command",
          a.reader_mode == "default", a.reader_mode)


def test_real_file():
    print("\n5. one real corpus file — the reader's arithmetic holds")
    root = os.path.dirname(HERE)
    cal = measure_corpus(root=root,
                         corpus_glob=os.path.join(
                             "corpus", "song", "eng_american_alice_cary.txt"))
    check("the file yields records, and every one obeys "
          "0 <= prominent <= syllables (prediction P2's per-line half)",
          len(cal.records) > 0
          and all(0 <= r.prominent <= r.syllables for r in cal.records),
          f"{len(cal.records)} measured, {len(cal.excluded)} excluded "
          f"of {cal.lyric_lines}")
    check("conservation holds on real data too",
          len(cal.records) + len(cal.excluded) == cal.lyric_lines)


def test_proposal_is_derived():
    print("\n6. the proposal is DERIVED from the envelope, not remembered")
    with tempfile.TemporaryDirectory() as td:
        with open(os.path.join(td, "eng_synth.txt"), "w",
                  encoding="utf-8") as fh:
            fh.write(SYNTH)
        cal = measure_corpus(root=td, corpus_glob="eng_*.txt")
    bands = proposed_bands(cal)
    syl = [r.syllables for r in cal.records]
    prom = [r.prominent for r in cal.records]
    check("DENSITY == (p5, p95) of the measured syllables, recomputed here "
          "independently",
          bands["DENSITY"] == (nearest_rank(syl, 5), nearest_rank(syl, 95)),
          bands["DENSITY"])
    check("PROMINENCE == (p5, p95) of the measured prominents",
          bands["PROMINENCE"] == (nearest_rank(prom, 5),
                                  nearest_rank(prom, 95)),
          bands["PROMINENCE"])
    check("the proposal DISCLOSES its cut and population beside the numbers",
          bands["cut"] == (5, 95) and bands["population"] == len(cal.records))
    t = percentile_table(syl)
    check("the table serves every preregistered point",
          set(t) == {1, 5, 25, 50, 75, 95, 99})


def _cal(records, excluded):
    """A hand-built Calibration — the amendment is aggregation over the
    sweep's records, so its logic is testable without a corpus or a
    lexicon."""
    c = Calibration(files=len({r.path for r in records}
                              | {e.path for e in excluded}),
                    raw_lines=0, lyric_lines=len(records) + len(excluded))
    c.records = list(records)
    c.excluded = list(excluded)
    return c


def test_the_amendment():
    print("\n7. the amendment — the registered subset test "
          "(METER_BANDS_PREREGISTRATION_AMENDMENT.md)")
    # File A: 10 lines, all read. File B: 10 lines, 6 excluded — 60% is
    # over the declared 15%, so B is HIGH and A is LOW.
    a_recs = [LineRecord("A", i, 8, 4) for i in range(1, 11)]
    b_recs = [LineRecord("B", i, 8, 4) for i in range(1, 5)]
    b_excl = [ExcludedLine("B", i, ("OUT_OF_LEXICON",))
              for i in range(5, 11)]
    rates = per_file_exclusion(_cal(a_recs + b_recs, b_excl))
    check("per-file rates are the file's OWN conservation — A 0/10, B 6/10",
          rates["A"] == (10, 0, 0.0) and rates["B"] == (10, 6, 0.6), rates)

    res = amendment(_cal(a_recs + b_recs, b_excl))
    check("the split lands as declared — A LOW, B HIGH",
          res["low_files"] == 1 and res["high_files"] == 1)
    check("the floor is measured against MEASURED lines — LOW keeps 10/14",
          res["floor_met"] and abs(res["kept_fraction"] - 10 / 14) < 1e-9,
          f"{res['kept_fraction']:.3f}")
    check("identical distributions agree at every registered point and the "
          "verdict is ADOPTED",
          res["adopted"] and all(d == 0 for q in res["deltas"].values()
                                 for d in q.values()), res["verdict"][:60])

    # B's CERTAIN lines are longer (10 syllables) and numerous enough to
    # drag the pool's p50 exactly TWO away from the LOW subset's — the
    # smallest warp past the registered ±1, chosen so that a tolerance
    # quietly widened to ±5 would wrongly ADOPT and go red here (mutation
    # M4's first draft used a delta of 6, which even the widened mutant
    # refused — a check that cannot fail is decoration, doctrine 48).
    b_long = [LineRecord("B", i, 10, 5) for i in range(1, 12)]
    b_excl2 = [ExcludedLine("B", i, ("OUT_OF_LEXICON",))
               for i in range(12, 15)]
    res = amendment(_cal(a_recs + b_long, b_excl2))
    check("a warped pool is caught — deltas exceed ±1 and the verdict is "
          "NOT ADOPTED (the licence is the agreement, not the wish)",
          not res["adopted"]
          and any(abs(d) > 1 for q in res["deltas"].values()
                  for d in q.values()),
          res["deltas"])

    # LOW keeps 3 of 13 measured — under the 40% floor: REFUSED, and no
    # envelope is even computed from the thin subset.
    a_thin = [LineRecord("A", i, 8, 4) for i in range(1, 4)]
    b_many = [LineRecord("B", i, 8, 4) for i in range(1, 11)]
    b_excl3 = [ExcludedLine("B", i, ("OUT_OF_LEXICON",))
               for i in range(11, 15)]
    res = amendment(_cal(a_thin + b_many, b_excl3))
    check("a too-thin subset is REFUSED, not licensed from — "
          f"{AMENDMENT_MIN_KEPT_FRACTION:.0%} floor",
          not res["floor_met"] and not res["adopted"]
          and "REFUSED" in res["verdict"] and "deltas" not in res,
          res["verdict"][:70])


def test_the_reader_trial():
    print("\n8. the reader trial — certain vs derived "
          "(METER_BANDS_PREREGISTRATION_READER.md)")
    # THE SEAM. The dialect word the default reader refuses is READ by the
    # declared fallback reader, counted, and TAGGED as derived — refusals
    # and syllables from one source of truth (the phonology), so the two
    # can never disagree about which words were read.
    ph = reader("fallback-low")
    syl, prom, derived, causes = measure_line(DRAWN["dialect"], phon=ph)
    check("the line the default reader refuses is READ under "
          "fallback-low, with the derived tokens COUNTED, not hidden",
          causes == () and derived >= 2
          and syl >= len(DRAWN["dialect"].split()) and 0 <= prom <= syl,
          f"{DRAWN['dialect']!r}: {syl} syllables, {prom} prominent, "
          f"{derived} derived")
    _, _, derived0, causes0 = measure_line(DRAWN["dialect"])
    check("...and the same line under the DEFAULT reader is still refused — "
          "run one stays reproducible, byte for byte",
          "OUT_OF_LEXICON" in causes0 and derived0 == 0,
          f"causes {causes0}")
    try:
        reader("cmudict-plus-vibes")
        check("an undeclared reader mode is refused by name", False)
    except CalibrationRefused as e:
        check("an undeclared reader mode is refused by name",
              "not declared" in str(e), str(e)[:60])

    # The trial's verdicts, on hand-built records. CERTAIN: forty lines of
    # (8,4). DERIVED: twenty of (8,5) — syllables agree exactly, prominent
    # differs by exactly +1 at every point: BOTH within tolerance -> both
    # adopt.
    cert = [LineRecord("A", i, 8, 4, 0) for i in range(1, 41)]
    der = [LineRecord("B", i, 8, 5, 2) for i in range(1, 21)]
    t = reader_trial(_cal(cert + der, []))
    check("agreement within ±1 on both quantities adopts BOTH pool bands",
          t["gate_met"] and t["verdicts"]["DENSITY"]
          and t["verdicts"]["PROMINENCE"]
          and t["adopted"]["DENSITY"] is not None
          and t["adopted"]["PROMINENCE"] is not None
          and "BOTH" in t["verdict"], t["verdict"][:50])

    # DERIVED prominent runs 2 hotter — the smallest disagreement past the
    # registered ±1 (a tolerance quietly widened would wrongly adopt here,
    # the same minimal-warp lesson mutation M4 taught section 7). Syllables
    # still agree: the declared PARTIAL outcome, DENSITY adopts alone.
    der_hot = [LineRecord("B", i, 8, 6, 2) for i in range(1, 21)]
    t = reader_trial(_cal(cert + der_hot, []))
    check("a stress channel running 2 hot refuses PROMINENCE while DENSITY "
          "still adopts — the declared PARTIAL outcome",
          t["verdicts"]["DENSITY"] and not t["verdicts"]["PROMINENCE"]
          and t["adopted"]["DENSITY"] is not None
          and t["adopted"]["PROMINENCE"] is None
          and "PARTIAL" in t["verdict"],
          t["tables"]["PROMINENCE"]["deltas"])

    # The hard gate: 30 measured (20 certain + 10 derived, so a mutant that
    # opens the gate proceeds to a verdict and fails THIS check by name
    # instead of crashing on an unrelated refusal), 11 excluded = 26.8% >
    # 25% — STOPPED, and no split, no tables, no adoption computed past it.
    excl = [ExcludedLine("A", i, ("OUT_OF_LEXICON",)) for i in range(50, 61)]
    t = reader_trial(_cal(cert[:20] + der[:10], excl))
    check("past the exclusion ceiling the trial STOPS AT THE GATE — "
          "nothing adopts and no table is computed to be tempted by",
          not t["gate_met"] and t["adopted"] == {}
          and "STOPPED" in t["verdict"] and "tables" not in t,
          f"exclusion {t['exclusion']:.3f}")

    # A sweep with no derived lines has nothing on trial.
    try:
        reader_trial(_cal(cert, []))
        check("a trial with no derived lines is REFUSED, not vacuously "
              "passed", False)
    except CalibrationRefused as e:
        check("a trial with no derived lines is REFUSED, not vacuously "
              "passed", "derived" in str(e), str(e)[:60])


def test_the_adoption_check():
    print("\n9. the drift instrument — shipped constants vs a re-derived "
          "trial")
    from quality.meter_bands import (ADOPTED, ADOPTED_READER,
                                     adoption_check)
    check("the shipped constants are the adopted ones — DENSITY [5,12], "
          "PROMINENCE [2,7], at the registered reader",
          ADOPTED == {"DENSITY": (5, 12), "PROMINENCE": (2, 7)}
          and ADOPTED_READER == "fallback-low")
    # The comparison logic, on synthetic sweeps via `expected` — the
    # production default (expected=None -> ADOPTED) is exercised by the CI
    # step `python3 quality/meter_bands.py --check`, which runs the real
    # 49-second derivation.
    cert = [LineRecord("A", i, 8, 4, 0) for i in range(1, 41)]
    der = [LineRecord("B", i, 8, 4, 2) for i in range(1, 21)]
    cal = _cal(cert + der, [])
    cal.reader_mode = "fallback-low"
    ok, msg = adoption_check(cal, expected={"DENSITY": (8, 8),
                                            "PROMINENCE": (4, 4)})
    check("matching constants PASS with the derivation quoted",
          ok and "re-derive exactly" in msg, msg[:70])
    ok, msg = adoption_check(cal, expected={"DENSITY": (5, 12),
                                            "PROMINENCE": (4, 4)})
    check("a drifted band FAILS with both values NAMED — shipped and "
          "re-derived", not ok and "DENSITY" in msg and "[5, 12]" in msg
          and "[8, 8]" in msg, msg[:90])
    cal_wrong = _cal(cert + der, [])
    cal_wrong.reader_mode = "default"
    ok, msg = adoption_check(cal_wrong, expected={"DENSITY": (8, 8)})
    check("a sweep read with the WRONG reader is refused before any "
          "comparison — checking against the wrong instrument checks "
          "nothing", not ok and "wrong instrument" in msg, msg[:70])
    hot = [LineRecord("B", i, 8, 6, 2) for i in range(1, 21)]
    cal_hot = _cal(cert + hot, [])
    cal_hot.reader_mode = "fallback-low"
    ok, msg = adoption_check(cal_hot, expected={"DENSITY": (8, 8),
                                                "PROMINENCE": (4, 6)})
    check("a trial that no longer adopts a shipped band FAILS naming the "
          "verdict, not just the numbers",
          not ok and "no longer adopts" in msg, msg[:90])


def test_the_enforcement():
    """10. THE ENFORCEMENT IS DELETED. The syllable band went 2026-09-28 and
    the prominence band [2, 7] on 2026-10-01, both by owner ruling and
    neither replaced (*"yes, cut the 2-7 rule too"*, CLAUDE.md standing
    rule 5). The measured figures stay in `meter_bands.ADOPTED` and the
    drift checks above still re-derive them; nothing in the grader charges
    a line for its count. superseded: the PROMINENCE_OUT_OF_BAND flag, the
    BAND_UNJUDGED note and their lower-bound asymmetry."""
    print("\n10. THE ENFORCEMENT IS DELETED — no band charges a line, at "
          "either end, readable or not")
    from quality.revise import Reviser
    R = Reviser()
    # Drawn: a rhyme pair for the two grouped lines, a line of at most three
    # syllables, the stress-clot line said twice over (a count far past any
    # band), the drawn numeral line, and the long line with that numeral.
    first, fourth = CL.draw_pairs(1, "meter-bands/unenforced", "rhyme",
                                  where=CL.filter_from("5-9", plain=True))[0]
    long_line = DRAWN["clot"] + " " + DRAWN["clot"]
    numeral = re.search(r"\d+", DRAWN["numeral"]).group(0)
    lines = [
        first,
        DRAWN["short"],
        long_line,
        fourth,
        DRAWN["numeral"],
        long_line + " " + numeral,
    ]
    found = R.inspect(lines, mandate="AXXAXX")
    per = found["per_line"]
    banded = {ln: sorted(f.code for f in fs
                         if "BAND" in f.code or "OUT_OF_BAND" in f.code)
              for ln, fs in per.items()}
    banded = {ln: c for ln, c in banded.items() if c}
    check("no line carries a band finding — not the line of at most three "
          "syllables, not the long line with a stress clot twice over, not a "
          "line with an unreadable token", banded == {}, (lines, banded))
    check("...and the codes are gone from the census vocabulary too, so "
          "nothing downstream can wait on them",
          not any(code in ("PROMINENCE_OUT_OF_BAND", "BAND_UNJUDGED",
                           "DENSITY_OUT_OF_BAND")
                  for fs in per.values() for code in (f.code for f in fs)))


def test_the_adjacency_is_disclosed():
    """11. M-115 — THE BAND IS A COUNT AND BOTH OF ITS EVASIONS ARE
    AUDIBLE. A blind prosody judge quoted them back on lines the band had
    cleared: "'and the' strings two limp function words together as
    audible padding" on a diluted repair, and "six stressed monosyllables
    stack" on a line the band PASSES at seven — a clot the count cannot
    see. The ADJACENCY is derivable from the same reader that counts, and
    it is disclosed now: `LineUnits.prominence_runs`, carried per line
    through `inspect()` and rolled up by the report. DISCLOSED AND NEVER
    CHARGED — whether a run is a defect is a band question needing its
    own corpus measurement, stated as an FPR (doctrine 22)."""
    print("\n11. M-115 — the adjacency beside the count, disclosed")
    from quality import fit as FT
    from quality import meter_bands as MB
    from quality.revise import Reviser

    def units_of(text):
        return FT.read_line(text, phon=MB.reader(MB.ADOPTED_READER))

    # The clot: a drawn line whose units hold four or more prominent ones in
    # a row. The spread: a drawn line whose longest such run is three or
    # fewer, with a weak unit somewhere. Both are chosen by counting the
    # reader's own units (`_runs`), never by the property under test, and
    # the property must give the same two numbers.
    clot = units_of(DRAWN["clot"])
    spread = units_of(DRAWN["spread"])
    rp_c, _ = clot.prominence_runs
    rp_s, rw_s = spread.prominence_runs
    check("the property counts what the units hold, on both lines",
          clot.prominence_runs == _runs(clot)
          and spread.prominence_runs == _runs(spread),
          f"clot {clot.prominence_runs} against {_runs(clot)}, spread "
          f"{spread.prominence_runs} against {_runs(spread)}")
    check("a stress clot reads as a LONG run and the alternating line "
          "does not — same reader, same counts, different adjacency",
          rp_c >= 4 and rp_s <= 3,
          f"clot {rp_c} ({DRAWN['clot']!r}), spread {rp_s} "
          f"({DRAWN['spread']!r})")
    check("...and the weak run reads the other evasion — strung function "
          "words are a run of weak syllables the count cannot see",
          rw_s >= 1, f"weak run {rw_s}")
    # An UNDECIDED unit breaks BOTH runs (doctrine 20): counting it
    # either way would decide a reading the phonology refused.
    class _U:
        def __init__(self, p):
            self.prominence = p
            self.prominent = p == 1
    lu = FT.LineUnits(text="x", units=(
        _U(1), _U(1), _U(None), _U(1), _U(1), _U(1)))
    check("an undecided unit breaks both runs rather than joining either",
          lu.prominence_runs == (3, 0), str(lu.prominence_runs))
    # The whole path: inspect carries the per-line map as CALL metadata.
    found = Reviser().inspect(
        [DRAWN["clot"], DRAWN["spread"]], "AA")
    runs = found.get("prominence_runs") or {}
    check("`inspect()` carries {line: (stress run, weak run)} for EVERY "
          "line — a key, never a Finding, and nothing charges it",
          set(runs) == {1, 2} and runs[1][0] >= 4,
          str(runs))
    # THE MUTATION, hand-proven: flatten the property and the map goes
    # flat — so the checks above are the derivation doing the work.
    keep = FT.LineUnits.prominence_runs
    try:
        FT.LineUnits.prominence_runs = property(lambda self: (0, 0))
        check("MUTATION: with the runs flattened, the clot reads 0 — the "
              "disclosure reads the property, not the fixture",
              units_of(DRAWN["clot"])
              .prominence_runs == (0, 0))
    finally:
        FT.LineUnits.prominence_runs = keep
    check("...and the mutation is reverted",
          units_of(DRAWN["clot"])
          .prominence_runs[0] >= 4)


if __name__ == "__main__":
    for fn in (test_nearest_rank, test_lyric_filter,
               test_exclusion_not_imputation, test_determinism,
               test_real_file, test_proposal_is_derived,
               test_the_amendment, test_the_reader_trial,
               test_the_adoption_check, test_the_enforcement,
               test_the_adjacency_is_disclosed):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("the envelope is measured the way the registration says it is")
