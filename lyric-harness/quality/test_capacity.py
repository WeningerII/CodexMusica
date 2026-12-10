#!/usr/bin/env python3
"""Regressions for the capacity layer (quality/capacity.py).

THE ONE CLAIM THAT MATTERS is NO DRIFT FROM THE GRADER: capacity's
families are explicitly only first-reading construction pools, their tier-1
classes the grader's own homeoteleuton classes, and every committed
witness a group the REAL Reviser still accepts — because a capacity
table that disagrees with the judge is a rumor with a checksum. The
second claim is the doctrine boundary: this layer states ceilings and
never grades a draft (stage 2 is deliberately unbuilt).

Sections:
  1  the anchor mirrors the grader — same-family pairs grade as perfect
     rhymes, the feminine-anchor cases split exactly as _spelled_rime's
     record says, and different families do not rhyme
  2  tier 1 is the grader's tier 1 — a same-class pair carries
     HOMEOTELEUTON in a real grade; different classes of one family
     do not
  3  THE CROWN — the committed artifact's sample witnesses re-grade
     clean through Reviser.inspect, and the ADOPTED constants re-derive
     from the committed table
  4  determinism and the population's declared bounds
  5  the verb — dispatch, WORD lookup, --top, refusals

Run: python3 quality/test_capacity.py
"""

import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)

from quality import capacity as CAP  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402
from quality.revise import Reviser  # noqa: E402
from lyric_harness import Declaration, Lexicon  # noqa: E402
import quality.schemes as SC  # noqa: E402

FAILURES = []
R = Reviser()


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def fam(word):
    phones, oov = R.lex.transcribe_word(word)
    assert not oov, word
    return CAP._rime_key(phones)


def pair_verdict(a, b, reviser=None):
    found = (reviser or R).inspect([f"we carry the evening to the {a}",
                       f"and no one had to tell us about {b}"],
                      SC.mandate([[1, 2]], n_lines=2))
    v = found["grade"]["verdicts"]
    codes = {f.code for fs in found["per_line"].values() for f in fs}
    return (v[0] if v else None), codes


def test_certification_uses_the_named_relation():
    print("\n8. certification asks the artifact's declared RHYME relation")
    bad, drift = CAP._grade_group(R, ['bone', 'sown'])
    check("a real earned rhyme is a valid certification witness", not bad and not drift)
    bad, drift = CAP._grade_group(R, ['bone', 'bin'])
    check("default consonance rescue cannot certify a RHYME witness", drift == {0, 1})
    bad, drift = CAP._grade_group(R, ['wind', 'find'])
    # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): `wind`
    # read W AY1 N D rhymes with `find`, so the pair is no longer left
    # undecided — and once it rhymes, the same-spelled ban (-ind) refuses it.
    # superseded: "unresolved pronunciations cannot certify a RHYME
    # witness", drift == {0, 1}.
    check("wind/find cannot certify a RHYME witness: it rhymes under one of "
          "wind's readings, and the same-spelled ban then refuses the edge",
          bad == {frozenset({0, 1})} and not drift, (bad, drift))
    bad, drift = CAP._grade_group(R, ['hair', 'chair'])
    check("a satisfied relation cannot hide a same-spelling ban", bad == {frozenset((0, 1))} and not drift)


def test_parts_cannot_reuse_an_old_judge():
    import tempfile
    from unittest.mock import patch
    from pathlib import Path
    classes = {str(n): ['bone'] for n in range(CAP.CERTIFY_MIN_CLASSES)}
    with tempfile.TemporaryDirectory() as temp, \
            patch.object(CAP, 'families', return_value={('OW', 'N'): classes}), \
            patch.object(CAP, 'certify', return_value=(['bone', 'sown'], 1)) as certify, \
            patch.object(CAP, 'certification_identity', return_value='old-judge') as identity:
        Path(temp, 'OW-N.tsv').write_text('99\tuncertified stale words\n')
        first = CAP.derive(R, parts_dir=temp, log=lambda _: None)
        again = CAP.derive(R, parts_dir=temp, log=lambda _: None)
        check("unbound legacy parts are ignored; identical bound parts can resume",
              first == again and first[0]['chain_lo'] == 2 and certify.call_count == 1)
        identity.return_value = 'changed-judge'
        moved = CAP.derive(R, parts_dir=temp, log=lambda _: None)
        check("changed judge/source identity requires fresh certification",
              moved == first and certify.call_count == 2)


def test_source_capsule_tracks_judge_helpers():
    import ast
    import tempfile
    from pathlib import Path
    source = """class Reviser:
    def __init__(self): pass
    def grade(self): return self.helper()
    def helper(self): return 1
    def earned_pair_ban(self, verdict): return None
    def _spelled_rime(self, word): return word
    def brief(self): return 1
"""
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp, 'revise.py')
        def capsule(text):
            path.write_text(text)
            return ast.dump(CAP._certification_source(path), include_attributes=False)
        original = capsule(source)
        menu = capsule(source.replace('def brief(self): return 1', 'def brief(self): return 2'))
        judge = capsule(source.replace('def helper(self): return 1', 'def helper(self): return 2'))
        check("unconsumed menu changes do not invalidate a pair witness", original == menu)
        check("a transitively consumed judge helper invalidates a pair witness", original != judge)
        path = Path(temp, 'floor.py')
        floor = 'class Finding:\n    severity = "note"\nPROFILES = [1]\n'
        original = capsule(floor)
        check("unused floor thresholds do not invalidate pair proof", original == capsule(floor.replace('[1]', '[2]')))
        check("the consumed Finding type remains bound", original != capsule(floor.replace('"note"', '"flag"')))


def test_published_rows_retain_actual_proof_source():
    import tempfile
    from pathlib import Path
    row = {"relation": CAP.ADOPTED_RELATION, "family": "OW-N", "words": 2,
           "classes": 2, "chain_hi": 2, "certified": 1, "chain_lo": 2,
           "witness": "bone sown", "examples": "bone sown"}
    with tempfile.TemporaryDirectory() as temp:
        path = str(Path(temp, 'table.tsv'))
        try:
            CAP.emit_table([row], path)
            unbound_refused = False
        except ValueError:
            unbound_refused = True
        check("certified rows cannot be silently stamped with unrelated default inputs", unbound_refused)
        rows = CAP.CertifiedRows('a' * 64)
        rows.append(row)
        CAP.emit_table(rows, path)
        check("publication retains the actual derivation's source identity", CAP.read_certification_source(path) == 'a' * 64)
        check("source metadata is independent of the table fingerprint and rows", CAP.read_table(path)[0] == row)
        text = Path(path).read_text().replace(CAP.SOURCE_HEADER + '\t' + 'a' * 64, CAP.SOURCE_HEADER + '\tbroken')
        Path(path).write_text(text)
        check("a corrupt source receipt is missing proof, never a match", CAP.read_certification_source(path) is None)


def test_the_anchor():
    print("\n1. the family key mirrors the COMPARATOR's anchor (last "
          "prominent, secondary included)")
    # gasoline/tambourine is the pair that caught the first draft of
    # this file conflating the two anchors: the primary-first key split
    # them while the judge heard the final -ine.
    same = [("hair", "chair"), ("bone", "sown"), ("night", "quite"),
            ("gasoline", "tambourine")]
    ok = True
    for a, b in same:
        v, _ = pair_verdict(a, b)
        if fam(a) != fam(b) or v is None or v["why"] is not None:
            ok = False
    check("the registered same-family anchor controls retain their actual "
          "default relation verdicts; this does not certify all family pairs", ok)
    # SPLIT 2026-08-23, because the two halves stopped having one answer
    # (doctrine 17). This asserted `fam(a) != fam(b) AND the pair does not
    # grade as satisfied` over both pairs at once, under the DEFAULT door.
    # When the default widened to every admittable relation on 2026-08-22,
    # `hair`/`hire` began SATISFYING as CONSONANCE 0.792 — correctly: the
    # band types it, and doctrine 24 says a rule that would delete a category
    # relabels instead. The family half never moved.
    #
    # The two pairs also fail for DIFFERENT reasons, which the merged check
    # could not say: `bone`/`bin` fails on the SCALAR at 0.671 under every
    # door, `hair`/`hire` fails only on the RELATION and only under a
    # narrowed one. That distinction is the whole of `admits`'s two clauses.
    ok = all(fam(a) != fam(b) for a, b in [("hair", "hire"), ("bone", "bin")])
    check("clearly unrelated pairs sit in different FAMILIES — the key is "
          "the judge's own equivalence and it does not depend on any "
          "declared door",
          ok,
          f"hair={fam('hair')} hire={fam('hire')}; "
          f"bone={fam('bone')} bin={fam('bin')}")
    # REPINNED 2026-08-25 (M-116): under the whole-vocabulary DEFAULT the
    # pair now SATISFIES — bone/bin stand in the consonance schema (coda N
    # agrees) and the schema route is categorical, so the scalar 0.671 no
    # longer decides at the bare door. The scalar claim is still true and
    # is measured where admit sets exist: a DECLARED door (any narrowing,
    # here one that still admits CONSONANCE so the relation clause cannot
    # answer first) is not overridden by the rescue
    # (`lyric_harness.admit_is_default`), and the pair then refuses on
    # theta. The family half never moved: satisfied-by-schema does not put
    # the two words in one family.
    v_bin, _ = pair_verdict("bone", "bin")
    check("under the whole-vocabulary DEFAULT `bone`/`bin` SATISFIES by "
          "schema, and the rescue DISCLOSES which schemas answered — an "
          "uncalibrated pass stays tellable from a scalar pass",
          v_bin is not None and v_bin["why"] is None
          and "consonance" in (v_bin.get("satisfied_by") or []),
          str(v_bin and (v_bin["why"], v_bin.get("satisfied_by"))))
    nr3 = Reviser(decl=Declaration(admit=("CONSONANCE", "RHYME",
                                          "RIME_RICHE")))
    f_bin = nr3.inspect(["we carry the evening to the bone",
                         "and no one had to tell us about bin"],
                        SC.mandate([[1, 2]], n_lines=2))
    v_bin_n = (f_bin["grade"]["verdicts"] or [None])[0]
    check("`bone`/`bin` does not grade as a satisfied rhyme under any "
          "DECLARED door — it fails on the SCALAR, which no admit set can "
          "widen past, and a declared narrowing is not overridden by the "
          "whole-vocabulary default (doctrine 1)",
          v_bin_n is not None
          and "theta_rhyme" in (v_bin_n["why"] or ""),
          str(v_bin_n and v_bin_n["why"]))
    unresolved = R.inspect(["we carry the evening to the hair",
                            "and no one had to tell us about hire"],
                           SC.mandate([[1, 2]], n_lines=2))["grade"]
    # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): the
    # obligation holds if ANY of hire's own readings holds it, and HH AY1 R
    # stands in CONSONANCE with hair, which the default door admits.
    # superseded: "unresolved hire readings refuse the default obligation"
    # (refused 1, judged 0).
    _vh = (unresolved["verdicts"] or [None])[0]
    check("hire's two readings no longer refuse the default obligation: one "
          "of them stands in CONSONANCE with hair, and that is enough",
          unresolved["pairs_refused"] == 0 and unresolved["pairs_judged"] == 1
          and _vh is not None and _vh["why"] is None
          and "CONSONANCE" in (_vh.get("satisfied_by") or []),
          str(_vh and (_vh["why"], _vh.get("satisfied_by"))))
    lex = Lexicon(pronunciations=[{
        "line": "and no one had to tell us about hire", "token": 9, "word": "hire",
        "phones": ["HH", "AY1", "R"], "basis": "dictionary",
        "source": "Capacity regression: explicit monosyllabic performance reading"}])
    v_hair, _ = pair_verdict("hair", "hire", Reviser(lex=lex))
    narrow = Reviser(lex=lex, decl=Declaration(admit=("RHYME", "RIME_RICHE")))
    f_n = narrow.inspect(["we carry the evening to the hair",
                          "and no one had to tell us about hire"],
                         SC.mandate([[1, 2]], n_lines=2))
    v_narrow = (f_n["grade"]["verdicts"] or [None])[0]
    check("with explicit monosyllabic hire, `hair`/`hire` clears the scalar as CONSONANCE, so whether it "
          "SATISFIES is entirely the declared door: the default admits it, "
          "a rhyme-only declaration refuses it BY RELATION",
          (v_hair is not None and v_hair["why"] is None
           and v_narrow is not None
           # the narrowed door names the relation it refused on
           and "CONSONANCE" in (v_narrow["why"] or "")
           and "no admitted relation" in (v_narrow["why"] or "")),
          f"default: {v_hair and (v_hair['relations'], v_hair['score'], v_hair['why'])}; "
          f"narrowed: {v_narrow and v_narrow['why']}")
    # Families are strictly FINER than the graded band: silver/deliver
    # sit in different perfect classes (the feminine anchors SIL vs LIV)
    # while the band may still admit them — capacity states what a
    # PERFECT chain sustains, and this pin keeps that scope honest.
    check("silver/deliver: different families — perfect classes, finer "
          "than the admitted band",
          fam("silver") != fam("deliver"))


def test_tier1():
    print("\n2. tier 1 is the grader's tier 1, not a re-implementation")
    v_hc, codes = pair_verdict("hair", "chair")
    # 2026-10-27, D6 on #519: a pair that holds is not charged in a real
    # grade any more; capacity measures with `earned_pair_ban` directly.
    check("a same-class pair is NOT charged in a REAL grade",
          "HOMEOTELEUTON" not in codes, codes)
    ban = R.earned_pair_ban(v_hc) if v_hc is not None else None
    check("...and `earned_pair_ban`, capacity's accessor, still classes it "
          "HOMEOTELEUTON", ban is not None and ban.code == "HOMEOTELEUTON",
          ban and ban.code)
    _, codes = pair_verdict("bone", "sown")
    check("different classes of one family do not (bone -one / sown "
          "-own)", "HOMEOTELEUTON" not in codes)
    fams = CAP.families(R)
    _, codes_tb = pair_verdict("taught", "thought")
    check("capacity's classes ARE _spelled_rime values — hair/chair share "
          "a class; bone's family splits -one from -own; and "
          "taught/thought (-aught/-ought, an earned pair the grader "
          "leaves unbanned) sit in DIFFERENT classes even though their "
          "last letters agree, which is what separates the real spelled "
          "rime from any suffix lookalike",
          any("hair" in ws and "chair" in ws
              for ws in fams[fam("hair")].values())
          and "one" in fams[fam("bone")] and "own" in fams[fam("bone")]
          and "HOMEOTELEUTON" not in codes_tb
          and not any("taught" in ws and "thought" in ws
                      for ws in fams[fam("taught")].values()))


#: THE CROWN'S SIX FAMILIES RUN IN PARALLEL, and the body lives here rather
#: than inside the section so a worker process can reach it. MEASURED
#: 2026-09-01: `test_capacity.py` is 678s over seven sections and
#: `test_the_crown` alone is 628s (92.6%) -- six witnesses, each re-graded
#: through the real `Reviser`, strictly serial inside one process. That made
#: this file the SECOND largest item in the whole cheap pool behind
#: `test_plan.py`, and after the two giants were given a runner each it was
#: the pool's wall outright. The six are independent by construction: each
#: reads its own row and returns a string.
#:
#: THE SIX ARE UNEVEN AND THAT IS THE CEILING, not the worker count --
#: measured 156.0 / 105.0 / 104.3 / 92.6 / 90.2 / 78.5s. Packed into four
#: lanes that is ~183s, a 3.4x cut; a fifth worker would change nothing,
#: because two of the six have to share a lane whatever the width.
#:
#: FORK IS PINNED rather than left to the default. Under `spawn` a worker
#: re-imports this module, which builds a `Reviser` at import; under `fork`
#: it inherits the one already built. Both are correct and only one is
#: predictable, and the default has moved between Python versions, so it is
#: named here instead of being inherited (doctrine 66).
#:
#: DETERMINISM IS UNTOUCHED. Each family is a pure function of its own row,
#: no worker reads what another writes, and the driver consumes results in
#: CHECK_SAMPLE order, so `bad` is assembled exactly as the serial loop
#: assembled it and no verdict depends on which worker finished first.
def _crown_one(item):
    """-> `(name, complaint or None)` for one family's witness, re-graded
    through the real Reviser."""
    name, certified, witness, chain_lo = item
    if not certified:
        return name, f"{name}: missing/uncertified"
    words = witness.split()
    if len(words) != chain_lo:
        return name, f"{name}: witness length != chain_lo"
    pairs, drift = CAP._grade_group(R, words)
    if pairs or drift:
        return name, (f"{name}: {len(pairs)} banned pair(s), "
                      f"{len(drift)} drift")
    return name, None


def test_the_crown():
    print("\n3. THE CROWN — the committed artifact against the judge")
    rows = CAP.read_table()
    by_fam = {r["family"]: r for r in rows}
    items = []
    for name in CAP.CHECK_SAMPLE:
        r = by_fam.get(name)
        items.append((name, bool(r and r["certified"]),
                      r["witness"] if r else "", r["chain_lo"] if r else 0))
    # `CAPACITY_WORKERS=1` runs the six serially, byte-identical to the
    # pre-parallel section, so the coordinate is a SHAPE one and never a
    # semantics one.
    _w = int(os.environ.get("CAPACITY_WORKERS", "0") or 0) or min(
        4, os.cpu_count() or 1)
    if _w > 1:
        import concurrent.futures as _cf                # noqa: PLC0415
        import multiprocessing as _mp                   # noqa: PLC0415
        with _cf.ProcessPoolExecutor(
                max_workers=_w,
                mp_context=_mp.get_context("fork")) as _ex:
            _graded = list(_ex.map(_crown_one, items))
    else:
        _graded = [_crown_one(_it) for _it in items]
    # CHECK_SAMPLE order, explicitly. `map` already preserves it; naming it
    # says the reduction does not depend on completion order.
    _by_name = dict(_graded)
    bad = [_by_name[name] for name in CAP.CHECK_SAMPLE if _by_name[name]]
    check(f"every sample witness ({len(CAP.CHECK_SAMPLE)} families, "
          f"including the deepest) re-grades CLEAN through the real "
          f"Reviser — chain_lo is what the judge accepted, by "
          f"construction and still",
          not bad, bad or "all clean")
    summary = CAP.summarize(rows)
    check("the ADOPTED constants re-derive from the committed table — a "
          "committed number nothing re-measures is a rumor",
          summary == CAP.ADOPTED,
          {k: (summary.get(k), CAP.ADOPTED.get(k))
           for k in CAP.ADOPTED if summary.get(k) != CAP.ADOPTED.get(k)})
    check("chain_lo never exceeds chain_hi, and certification covers "
          "exactly the declared floor",
          all((r["chain_lo"] or 0) <= r["chain_hi"] for r in rows)
          and all(bool(r["certified"])
                  == (r["classes"] >= CAP.CERTIFY_MIN_CLASSES)
                  for r in rows))


def test_determinism_and_bounds():
    print("\n4. determinism, and the population's declared bounds")
    f1 = CAP.families(R)
    f2 = CAP.families(R)
    check("the tier-1 derivation is deterministic",
          {CAP.fam_label(k): sorted(map(sorted, v.values()))
           for k, v in f1.items()}
          == {CAP.fam_label(k): sorted(map(sorted, v.values()))
              for k, v in f2.items()})
    pop = CAP.population(R.lex)
    check("the population is the DECLARED one: frequency-lexicon words, "
          "alphabetic, two letters up, readable — nothing else",
          all(w.isalpha() and len(w) >= 2 and w in R.lex.freq_rank
              for w in pop))


def run(*argv):
    p = subprocess.run([sys.executable, "lyric_harness.py", *argv],
                       capture_output=True, text=True, cwd=ROOT)
    return p.returncode, p.stdout, p.stderr


def _table_words():
    """-> {"certified": {word: family}, "uncertified": {word: family}}: the
    RHYME rows of the committed capacity table, read with csv straight off
    `CAP.TABLE_PATH` (not through the module under test), each word of a
    row's `examples` filed under that row's family. A word listed under two
    families is left out, so the expected family is never ambiguous."""
    import csv
    with open(CAP.TABLE_PATH, encoding="utf-8") as f:
        rows = list(csv.DictReader((ln for ln in f if not ln.startswith("#")),
                                   delimiter="\t"))
    seen, out = {}, {"certified": {}, "uncertified": {}}
    for r in rows:
        if r["relation"] != "RHYME":
            continue
        side = "certified" if r["certified"] == "1" else "uncertified"
        for w in r["examples"].split():
            seen.setdefault(w, set()).add((side, r["family"]))
    for w, homes in seen.items():
        if len(homes) == 1:
            (side, fam), = homes
            out[side][w] = fam
    return out


def test_the_verb():
    print("\n5. the capacity verb")
    # ~~`capacity fire` and `capacity key`~~: typed words, DRAWN 2026-12-10.
    # Each side of the certification floor is asked of a sung end word drawn
    # by seed from the collection, kept only if the committed table lists it
    # among one family's examples; the expected family and branch are read
    # off that table row, never off the verb.
    table = _table_words()
    low = CL.draw_words(1, "capacity/uncertified",
                        where=lambda w: w in table["uncertified"])[0]["word"]
    high = CL.draw_words(1, "capacity/certified",
                         where=lambda w: w in table["certified"])[0]["word"]
    fam = table["uncertified"][low]
    rc, out, _ = run("capacity", low)
    check(f"`capacity {low}` answers: family {fam} (the table's row), its "
          f"class named as tier-1 banned, and the family said to sit below "
          f"the certification floor",
          rc == 0 and f"family {fam} under" in out and "HOMEOTELEUTON" in out
          and "below the certification floor" in out
          and "chain_lo" not in out, f"rc {rc}")
    fam = table["certified"][high]
    rc, out, _ = run("capacity", high)
    check(f"`capacity {high}` answers: family {fam} (the table's row), its "
          f"class named as tier-1 banned, and the certified witness shown",
          rc == 0 and f"family {fam} under" in out and "HOMEOTELEUTON" in out
          and "chain_lo" in out, f"rc {rc}")
    rc, out, _ = run("capacity", "--top=5")
    check("`capacity --top=5` separates construction upper bounds from earned witnesses",
          rc == 0 and out.count("chain_hi") >= 5
          and "Construction pools" in out and "first-reading upper bounds" in out
          and "not earned-chain witnesses" in out
          and "The ceiling of English" not in out)
    rc, out, err = run("capacity")
    check("no argument refuses at exit 2", rc == 2, f"rc {rc}")
    rc, out, err = run("capacity", low, "--nope")
    check("an unknown flag refuses at exit 2 (doctrine 20)", rc == 2)
    unread = CL.nonword("capacity/unreadable")
    rc, out, err = run("capacity", unread)
    check(f"an unreadable word ({unread!r}, drawn) refuses naming CMUdict — "
          f"UNKNOWN is not absent", rc == 2)


def test_the_judge_is_recorded():
    print("\n6. the artifact records the judge it was certified against")
    import tempfile
    # THE DEFECT THIS PINS. `chain_lo` is certified THROUGH the grader, whose
    # tier-2 ban reads two CORPUS-DERIVED tables. On 2026-08-20 `66eb44e`
    # rebuilt both over the loaded corpus and every committed witness had been
    # certified against the old ranking: §3 went red with six families
    # carrying banned pairs and 0 drift, and no instrument could say why. The
    # cause took a before/after re-grade under both tables to establish. With
    # the md5s in the artifact it is one line of output.
    fp = CAP.judge_fingerprint()
    check("the fingerprint covers exactly the declared eng-song tables",
          tuple(sorted(fp)) == tuple(sorted(CAP.judge_files())),
          f"{sorted(fp)} vs {sorted(CAP.judge_files())}")
    check("...and the file list is READ from that declaration, not re-listed "
          "here (doctrine 1)",
          "song_endword_en.tsv" in " ".join(CAP.judge_files()))
    check("every entry is an md5 or the ABSENT sentinel",
          all(v == "ABSENT" or (len(v) == 32 and all(c in "0123456789abcdef"
                                                     for c in v))
              for v in fp.values()), str(fp))

    rows = [{"relation": CAP.ADOPTED_RELATION, "family": "AY", "words": 2,
             "classes": 2, "chain_hi": 2,
             "certified": 0, "chain_lo": "", "witness": "", "examples": "sky"}]
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "t.tsv")
        CAP.emit_table(rows, path)
        check("emit -> read_judge round-trips the fingerprint",
              CAP.read_judge(path) == fp, str(CAP.read_judge(path)))
        check("...and the rows still read back past the comment line",
              len(CAP.read_table(path)) == 1)

        # A MOVED judge must be DETECTABLE and must NAME the table.
        txt = io.open(path, encoding="utf-8").read()
        moved = txt.replace(fp[CAP.judge_files()[1]], "0" * 32, 1)
        io.open(path, "w", encoding="utf-8").write(moved)
        rec = CAP.read_judge(path)
        diff = sorted(k for k in set(rec) | set(fp) if rec.get(k) != fp.get(k))
        check("a moved table is detected, and only that one",
              diff == [CAP.judge_files()[1]], str(diff))

        # NO judge line is a THIRD state, not an empty one (doctrine 20).
        io.open(path, "w", encoding="utf-8").write(
            "\t".join(CAP.COLUMNS) + "\n")
        check("an artifact with no judge line reads None, not {} — "
              "'records no judge' and 'certified against nothing' are "
              "different statements",
              CAP.read_judge(path) is None, repr(CAP.read_judge(path)))


def test_the_relation_is_a_coordinate():
    """§7 — M-41 (2026-08-28): the family count is a function of a relation
    the headline used to drop. Every capacity number now names its
    relation: the artifact rows carry it, `read_table` refuses a table
    without the column, `families()` takes it as a declared coordinate,
    and the entry's own comparison table re-derives as a command."""
    print("\n7. the relation is a coordinate of every capacity number "
          "(M-41, 2026-08-28)")
    import tempfile

    from lyric_harness import ADMITTABLE_RELATIONS
    check("the relation vocabulary IS the mandate door's — one definition, "
          "checked at import (a capacity under a relation no mandate can "
          "admit would be a number about nothing a writer can declare)",
          set(CAP.RELATION_KEYS) == set(ADMITTABLE_RELATIONS),
          f"{sorted(CAP.RELATION_KEYS)}")

    try:
        CAP.relation_key("SLANT")
        refused = False
    except ValueError as e:
        refused = "SLANT" in str(e) and "RHYME" in str(e)
    check("an undeclared relation REFUSES naming itself and the vocabulary",
          refused)

    # M-41's OWN COMPARISON TABLE, re-derived over the identical
    # population — the measurement that carried the entry is a command
    # now (`--families=RELATION`) and these are its pinned rows.
    # REPINNED 2026-10-30 (M-322, the English sound inventory): the vowel
    # before a coda R is respelled in every first reading -- IH/IY -> IA,
    # EH/AE/EY -> EA, UH/UW -> UA -- so the families those vowels split now
    # merge. RHYME ~~(12387, 8131, 399, 1)~~, ASSONANCE ~~(15, 0, 5269,
    # 2382)~~, RIME_RICHE ~~(37462, 35471, 7, 1)~~. CONSONANCE and
    # PROMOTED_RHYME do not move (neither keys the vowel).
    # REPINNED (the marked-letter fold): a word written with a mark on a
    # letter now reads through its plain spelling, so the population grows
    # 39,969 -> 40,107 and every partition moves with it. RHYME ~~(12381,
    # 8130, 399, 1)~~, ASSONANCE ~~(18, 0, 5052, 2279)~~, CONSONANCE ~~(3527,
    # 1905, 2002, 1)~~, RIME_RICHE ~~(37459, 35466, 7, 1)~~, PROMOTED_RHYME
    # ~~(331, 116, 3541, 3)~~.
    for rel, want in (
            ("RHYME", (12384, 8118, 399, 1)),
            ("ASSONANCE", (18, 0, 5061, 2289)),
            ("CONSONANCE", (3527, 1903, 2048, 1)),
            ("RIME_RICHE", (37472, 35396, 8, 1)),
            # 2026-09-22: PROMOTED_RHYME joined ADMITTABLE_RELATIONS; its
            # key is the final UNSTRESSED syllable's rime (words ending on
            # a stressed vowel cannot stand in it). Measured by
            # `python3 quality/capacity.py --families=PROMOTED_RHYME`.
            ("PROMOTED_RHYME", (331, 116, 3549, 3))):
        s = CAP.family_summary(R, rel)
        got = (s["families"], s["singletons"], s["max"], s["median"])
        check(f"{rel}: families/singletons/max/median pin at {want} — "
              + ("the shipped partition" if rel == "RHYME" else
                 "the object the narrowness sentence is about, two orders "
                 "of magnitude away" if rel == "ASSONANCE" else
                 "declared key, measured here"),
              got == want, f"{got}")
    # ~~fifteen~~ -> eighteen, 2026-10-30 (M-322): the key reads the FIRST
    # reading, whose stressed vowels are now the 15 ARPABET ones plus NEAR
    # (IA), SQUARE (EA) and CURE (UA), respelled in place. The other new
    # vowels appear only in appended alternates, which the key does not read.
    check("eighteen assonance families is about the stressed vowel "
          "inventory of English — the sanity check that the key is the "
          "right one rather than an artefact (M-41's own words; the 15 "
          "ARPABET stressed vowels plus NEAR, SQUARE and CURE)",
          CAP.family_summary(R, "ASSONANCE")["families"] == 18)

    check("the default partition IS the adopted relation's — "
          "families() with nothing declared reproduces families("
          "relation='RHYME') family-for-family",
          len(CAP.families(R)) == 12384)  # ~~12387~~ 2026-10-30, M-322;
    # REPINNED ~~12381~~ (the marked-letter fold, above).

    # THE ARTIFACT CARRIES THE COORDINATE ON EVERY ROW, and a table
    # WITHOUT the column is unreadable rather than silently read as
    # RHYME (the mutation: yesterday's schema).
    rows = CAP.read_table()
    check("every committed row names the adopted relation",
          all(r["relation"] == CAP.ADOPTED_RELATION for r in rows),
          f"{sorted({r['relation'] for r in rows})}")
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "old_schema.tsv")
        old_cols = tuple(c for c in CAP.COLUMNS if c != "relation")
        with io.open(path, "w", encoding="utf-8") as fh:
            fh.write("\t".join(old_cols) + "\n")
            fh.write("AY\t2\t2\t2\t0\t\t\tsky\n")
        try:
            CAP.read_table(path)
            unreadable = False
        except ValueError:
            unreadable = True
        check("MUTATION: a relation-less table (yesterday's schema) is "
              "REFUSED at read — the coordinate cannot be dropped by "
              "shipping an old file",
              unreadable)


def test_one_spelling_is_one_word():
    """THE POPULATION COUNTS A WORD ONCE, HOWEVER IT WAS TYPESET (2026-11-24,
    found while repinning #913). Reader scheme v2 reads a Latin ligature
    letter as its letters (bug-hunt finding 14), so a spelling the frequency
    table holds with one (an OCR'd `\ufb01` for `fi`) became readable and
    entered the population beside the word it spells, as a second word, and
    in two families as a second class. Capacity is a count of words; one
    word typeset two ways is not two."""
    print("\n12. one spelling the reader reads alike is one word")
    import lyric_harness as LH
    pop = CAP.population(R.lex)
    read_as = {}
    for w in pop:
        read_as.setdefault(LH.expand_ligatures(w), []).append(w)
    shared = {k: v for k, v in read_as.items() if len(v) > 1}
    check("no two words of the population are one spelling to the reader",
          not shared, f"{len(shared)} spellings held twice: "
          f"{sorted(shared.items())[:8]}")
    typeset = [w for w in R.lex.freq_rank
               if LH.expand_ligatures(w) != w]
    check("and the premise holds: the frequency table does hold spellings "
          "with a ligature letter, so the check above can fail",
          bool(typeset), f"{len(typeset)} such spellings")
    check("a ligature spelling reads as the word it spells, letter for "
          "letter (the reader's own table)",
          all(R.lex.transcribe_word(w) == R.lex.transcribe_word(
              LH.expand_ligatures(w)) for w in typeset
              if LH.expand_ligatures(w) in R.lex.entries))


if __name__ == "__main__":
    # DEALT ACROSS CI SHARDS AND TIMED, through the one idiom in
    # `quality/shard.py` (2026-09-05, `MISSING.md` M-244). `TEST_CAPACITY_SHARD=k/n`
    # runs the sections whose index here is ≡ k-1 (mod n); unset runs them
    # all, byte-identical to the serial block this replaces. The tuple's
    # ORDER is the balance: put the slowest first, from the SECTION COST
    # printout every run leaves behind.
    from quality.shard import run_sections
    _SECTIONS = (test_the_anchor, test_tier1, test_the_crown,
               test_determinism_and_bounds, test_the_verb,
               test_the_judge_is_recorded, test_the_relation_is_a_coordinate,
               test_certification_uses_the_named_relation,
               test_parts_cannot_reuse_an_old_judge,
               test_source_capsule_tracks_judge_helpers,
               test_published_rows_retain_actual_proof_source,
               test_one_spelling_is_one_word)
    sys.exit(run_sections(_SECTIONS, "TEST_CAPACITY_SHARD", FAILURES,
                          footer="capacity states what the language holds, in the judge's own "
          "units — and grades nothing"))
