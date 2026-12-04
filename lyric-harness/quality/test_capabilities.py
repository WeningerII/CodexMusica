#!/usr/bin/env python3
"""Regressions for the DECLARED-COORDINATE CONSTRUCTORS — the seven
capabilities that stood between `quality/relations.REGISTRY`'s schemas and a
judge (77 on 2026-08-22), closed 2026-08-22 on the owner's ruling "all 77, no exceptions". The
registry now holds ~~77~~ ~~78~~ ~~80~~ 79 (M-40, a61fe4e69); §8 counts it as
`len(R.REGISTRY)`.

WHAT EVERY SECTION HERE ASSERTS, and it is the same shape each time because
the shape is the point:

  1. UNDECLARED, THE SCHEMA REFUSES — and refuses NAMING the capability, not
     returning an empty result. "Nobody asked about the beat of this draft"
     and "this draft has no offbeat rhymes" are different answers and doctrine
     20 forbids spelling them the same.
  2. DECLARED, THE SCHEMA ANSWERS — and the answer is SELECTIVE, i.e. the
     constructor supplied evidence rather than a rubber stamp. Two schemas in
     this registry (`trite rhyme`, which came out 2026-11-22 by the owner's
     ruling, and `offbeat internal rhyme`) carried a bare
     `requires=` gate and NOTHING that read the resource, so stamping the
     capability would have fired them on every rhyme in the draft —
     `relations.UNPROVIDABLE` predicted that in as many words. Each now has a
     predicate, and §7 is the check that would catch a regression to a stamp.
  3. NOTHING IS INFERRED. Every one of these is a DECLARATION: the writer,
     the editor or the scanner says it. Where this repo could have guessed —
     a stub resolver, a sense inventory, a beat from the meter — it does not,
     and the measurements behind those refusals are quoted at each site.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from quality import relations as R                          # noqa: E402
from quality import schema_witnesses as SW                  # noqa: E402
from quality.phonology import get as get_phon, Syllable     # noqa: E402
from quality.declared_inputs import PeriodPhonology         # noqa: E402
import lyric_harness as lh                                  # noqa: E402

FAILURES = []


def check(label, ok, evidence=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if evidence:
        print(f"          {evidence}")
    if not ok:
        FAILURES.append(label)


def _stream(lines):
    return R.build_stream(lines, get_phon("eng"),
                          declaration={"language": "eng"})


def _pairs(st, name):
    return R.line_pairs_for(R.REGISTRY[name], st)


def _refused(out, cap):
    return isinstance(out, R.Refusal) and cap in (out.missing or ())


def test_orthography():
    print("\n1. `orthography` — eye rhyme")
    d = ["it was a word i could not love", "and yet i felt the shadows move"]
    st = _stream(d)
    check("undeclared, `eye rhyme` REFUSES naming the surface",
          _refused(_pairs(st, "eye rhyme"), "orthography"))
    R.declare_orthography(st, lh.spelled_rime)
    check("declared, it answers — and finds `love`/`move`, which is a rhyme "
          "to the EYE and not to the ear",
          _pairs(st, "eye rhyme") == frozenset({(1, 2)}),
          str(_pairs(st, "eye rhyme")))


def test_delivery():
    print("\n2. `delivered` / `sung` — the surfaces called unobtainable")
    d = ["the boat went out sailing", "and we could hear the king"]
    st = _stream(d)
    check("undeclared, `wrenched rhyme` REFUSES naming `delivered`",
          _refused(_pairs(st, "wrenched rhyme"), "delivered"))
    before = [(u.tok_syl, u.syl.prominence) for u in st.units
              if u.token_text == "sailing"]
    R.declare_delivery(st, {"sailing": {"prominence": 1}})
    after = [(u.tok_syl, u.syl.prominence)
             for u in st.alt["delivered"].units if u.token_text == "sailing"]
    check("the override LANDS on the rhyme-bearing syllable and the PAGE is "
          "untouched — a delivery re-voices, it does not rewrite",
          before != after and before[-1][1] == 0 and after[-1][1] == 1,
          f"page {before} -> delivered {after}")
    check("...and the schema then judges instead of refusing",
          not isinstance(_pairs(st, "wrenched rhyme"), R.Refusal))
    R.declare_delivery(st, {}, name="sung")
    check("`sung` is the same constructor under the other name",
          st.supply("sung").state == "present")
    try:
        R.declare_delivery(st, {"x": {"tempo": 3}})
        ok = False
    except R.NoReferent as e:
        ok = "deliverable" in str(e)
    check("a field that is not deliverable REFUSES — a delivery re-voices "
          "prominence/nucleus/coda/moras and never invents a syllable", ok)


def test_stub_resolution():
    print("\n3. `stub_resolution` — refrain by reference")
    d = ["oh my poor nelly gray they have taken her away",
         "and i will never see my darling any more",
         "the moon is on the hill and the night is very still",
         "oh my poor nelly gray, &c."]
    st = _stream(d)
    check("undeclared, `refrain by reference` REFUSES naming the resolution",
          _refused(_pairs(st, "refrain by reference"), "stub_resolution"))
    st = _stream(d)
    R.declare_stub_resolution(st, {3: (0, 2)})
    check("declared, the stub line resolves and the schema finds it — L4 "
          "stands for the chorus at L1-L2 and now MATCHES L1",
          _pairs(st, "refrain by reference") == frozenset({(1, 4)}),
          str(_pairs(st, "refrain by reference")))
    # THE DERIVED HALF — the 18.7% that resolve uniquely.
    st3 = _stream(d)
    rep = R.search_stub_resolution(st3, is_stub=lh.is_chorus_stub)
    check("`search_stub_resolution` resolves the UNAMBIGUOUS stub with "
          "nothing declared — the incipit matches exactly one earlier line",
          rep["resolved"] == {3: (0, 1)} and not rep["ambiguous"],
          str({k: rep[k] for k in ("stubs", "resolved", "ambiguous",
                                   "unmatched")}))
    R.declare_stub_resolution(st3, rep["resolved"])
    check("...and the schema then finds the reference, so the derivation and "
          "the declaration COMPOSE — they are the same map, and the "
          "declaration wins where both speak",
          _pairs(st3, "refrain by reference") == frozenset({(1, 4)}),
          str(_pairs(st3, "refrain by reference")))
    check("the span it returns is ONE LINE, not a guessed chorus length — a "
          "stub stands for a whole chorus and the incipit finds only its "
          "FIRST line; widening it would be inventing the edition's "
          "judgement, which is the thing BLOCKERS says cannot be made here",
          rep["resolved"][3] == (0, 1))

    # NO INCIPIT IS NOT NO MATCH, and the two were one field until 2026-08-23.
    # A bare `&c.` tokenises to a single `c`: it names no line, so incipit
    # matching is not a method that FAILS on it, it is a method that does not
    # APPLY. Counting them together inflated the miss rate — the same
    # doctrine-20 collapse this whole campaign is about, committed in fresh
    # code and caught by measuring the corpus instead of quoting a number.
    st4 = _stream(d + ["&c."])
    rep4 = R.search_stub_resolution(st4, is_stub=lh.is_chorus_stub)
    check("a bare `&c.` is NO_INCIPIT, not a miss — the method does not "
          "apply to it, and that is a third answer",
          rep4["no_incipit"] == [4] and not rep4["unmatched"],
          str({k: rep4[k] for k in ("stubs", "resolved", "unmatched",
                                    "no_incipit")}))
    check("...and the tokeniser is this module's own, so punctuation does "
          "not decide a match: `\"gray, &c.\"` and `\"gray\"` share an "
          "incipit, which a `str.split()` fallback got wrong",
          "gray" in [t.lower() for t in R.tokenise("nelly gray, &c.")])

    # THE INCIPIT LENGTH IS NO LONGER A CONSTANT, and the resolution carries
    # WHICH length decided it. ~~STUB_INCIPIT_WORDS = 3~~ was declared with a
    # story and never measured; the measurement (in the function's own
    # docstring) shows no single length is right, because a short incipit
    # reaches more stubs and a long one carries more evidence.
    check("the resolution records its EVIDENCE — the incipit length that "
          "decided it — so a five-word match and a two-word one are not "
          "reported as the same claim",
          rep["evidence"].get(3) == 5,
          f"evidence {rep['evidence']}, lengths tried {rep['lengths_tried']}")
    check("...and it resolves at the LONGEST length the stub can form, not "
          "at a fixed one: this stub carries five words and is decided on "
          "five, having never needed the fallback",
          rep["lengths_tried"] == (5, 4, 3, 2)
          and max(rep["evidence"].values()) == 5)
    check("a caller may still pin ONE length, which is what the measurement "
          "sweep in the docstring was run with",
          R.search_stub_resolution(_stream(d), is_stub=lh.is_chorus_stub,
                                   incipit=3)["lengths_tried"]
          == (3,))
    # THE PROPERTY THE CORPUS MEASUREMENT FOUND, asserted as a property
    # rather than as a corpus number: longest-first can never resolve FEWER
    # than a fixed length, because every fixed length is one of the rungs it
    # falls through. On the corpus it resolved 469 of 989 against the best
    # fixed length's 363; here it is checked on a fixture so the suite does
    # not depend on the corpus being present.
    # A FIXTURE THAT DISCRIMINATES. The first version of this check ran on
    # `d` above, where every strategy resolves the same single stub —
    # `longest-first 1; fixed 2:1, 3:1, 4:1, 5:1` — so it passed and proved
    # nothing. That is the same can-only-pass shape found twice already this
    # session (test_homeoteleuton §5, test_verbs §6), committed in a check
    # written to guard against exactly it.
    #
    # `the wind blows, &c.` tokenises to four tokens ending in `c`, so:
    #   at 5 words it has NO INCIPIT; at 4 the `c` blocks the match against
    #   `... cold tonight`; at 3 `the wind blows` matches uniquely.
    # Fixed-5 and fixed-4 therefore resolve NOTHING and longest-first
    # resolves it on the 3-word rung.
    disc = ["the wind blows cold tonight",
            "and no one waits for me",
            "the wind blows, &c."]
    def _resolve(**kw):
        return R.search_stub_resolution(_stream(disc),
                                        is_stub=lh.is_chorus_stub, **kw)

    _lf = len(_resolve()["resolved"])
    _fixed = {w: len(_resolve(incipit=w)["resolved"]) for w in (2, 3, 4, 5)}
    check("longest-first never resolves FEWER than any fixed length — every "
          "fixed length is a rung it falls through — and on a stub the long "
          "rungs cannot reach it resolves where fixed 4 and 5 return NOTHING "
          "(on the corpus: 469 of 989 against the best fixed length's 363)",
          _lf >= max(_fixed.values()) and _lf == 1
          and _fixed[5] == 0 and _fixed[4] == 0,
          f"longest-first {_lf}; fixed " + ", ".join(
              f"{w}:{n}" for w, n in sorted(_fixed.items())))
    check("...and it records the rung that decided it, so the weaker "
          "evidence is visible rather than averaged away",
          _resolve()["evidence"] == {2: 3},
          str(_resolve()["evidence"]))

    for bad, why in (({3: 3}, "a span, not a line"),
                     ({3: (3, 4)}, "a span containing itself"),
                     ({3: (0, 99)}, "outside the stream")):
        try:
            R.declare_stub_resolution(_stream(d), bad)
            ok = False
        except R.NoReferent:
            ok = True
        check(f"a resolution that is {why} REFUSES at declaration time", ok)


def test_senses():
    print("\n4. `sense` — antanaclasis")
    d = ["put out the light and then put out the light",
         "she sat beside the river bank alone",
         "and took her money to the nearest bank"]
    st = _stream(d)
    check("undeclared, `antanaclasis` REFUSES naming `sense`",
          _refused(_pairs(st, "antanaclasis"), "sense"))
    banks = [(u.line, u.token) for u in st.units if u.token_text == "bank"]
    R.declare_senses(st, {banks[0]: "riverside", banks[1]: "financial"})
    check("declared per POSITION, the figure is found — one word, two senses",
          _pairs(st, "antanaclasis") == frozenset({(2, 3)}),
          str(_pairs(st, "antanaclasis")))
    st2 = _stream(d)
    R.declare_senses(st2, {})
    check("...and with NO sense declared for those positions the figure is "
          "NOT found: silence means an ordinary repeat, never a figure — the "
          "safe direction, and the reason a word-keyed map cannot express "
          "this schema at all",
          _pairs(st2, "antanaclasis") == frozenset(),
          str(_pairs(st2, "antanaclasis")))

    # THE DERIVED ROUTE — computed, not declared, and OPT-IN.
    from quality import senses as SEN
    if SEN.available():
        st3 = R.build_stream(d, get_phon("eng"),
                             declaration={"language": "eng",
                                          "derive_senses": True})
        check("with `derive_senses=True` the figure is found with NOTHING "
              "declared — WordNet, POS-tagged, simplified Lesk, keyed on the "
              "lexicographer file. This is the half that was declaration-only "
              "until 2026-08-23",
              _pairs(st3, "antanaclasis") == frozenset({(2, 3)}),
              str(_pairs(st3, "antanaclasis")))
        check("...and the POS constraint is load-bearing: `sat` reads the "
              "SAME semantic field in both lines, so an ordinary repeat of a "
              "past-tense verb does NOT fire. Without it Lesk returned "
              "`saturday.n.01` on one line and `ride.v.01` on the other",
              SEN.sense_of("sat", "she sat beside the river bank".split(),
                           "v")
              == SEN.sense_of("sat", "the cat sat on the mat".split(), "v"))
        check("the DERIVATION IS NOT THE DEFAULT, and the rate is why: "
              "measured over 40 corpus songs it separates 9.42% of "
              "shared-word line pairs and the samples are refrains, not puns "
              "— so a stream that declares neither still REFUSES (doctrine "
              "16/22: an uncalibrated cut is stated as a rate, not adopted)",
              _refused(_pairs(_stream(d), "antanaclasis"), "sense"))
    else:
        check("WordNet absent — the derived route REFUSES rather than "
              "silently treating every word as monosemous "
              "(`python3 quality/fetch_data.py` stages it)",
              _refused(_pairs(_stream(d), "antanaclasis"), "sense"))


def test_period_surface():
    print("\n5. `earlier` / `poet` — a SOURCED period or dialect reading")

    class _EarlyModern:
        T = {"love": "UW", "prove": "UW"}

        def syllabify(self, w):
            v = self.T.get(w.lower())
            if v is None:
                raise KeyError(w)
            return [Syllable(text=w, onset=("L",), nucleus=v, coda=("V",),
                             prominence=1, moras=1)]

    d = ["a thing i could not love", "a thing i could not prove"]
    st = _stream(d)
    check("undeclared, `historical rhyme` REFUSES naming `earlier`",
          _refused(_pairs(st, "historical rhyme"), "earlier"))
    pp = PeriodPhonology(_EarlyModern(), "eng", "1590-1620, London English",
                         reconstruction="constructed fixture (doctrine 94)",
                         source="quality/test_capabilities.py")
    R.declare_period_surface(st, pp, name="earlier")
    check("declared, `love`/`prove` reads as a rhyme on the period surface "
          "and as a NON-rhyme on the modern one, which is the definition",
          _pairs(st, "historical rhyme") == frozenset({(1, 2)}),
          str(_pairs(st, "historical rhyme")))
    try:
        PeriodPhonology(_EarlyModern(), "eng", "1590-1620",
                        reconstruction="", source="x")
        ok = False
    except ValueError as e:
        ok = "reconstruction" in str(e)
    check("an UNSOURCED period phonology still refuses to construct — the "
          "constructor joined the seam, it did not open a hole in it", ok)
    try:
        R.declare_period_surface(_stream(d), _EarlyModern(), name="earlier")
        ok = False
    except R.NoReferent as e:
        ok = "PeriodPhonology" in str(e)
    check("...and a BARE phonology is refused here, so the period/"
          "reconstruction/source checks cannot be routed around", ok)


def test_lifts():
    print("\n6. `lifts` — the scanner BLOCKERS said did not exist")
    d = ["hige sceal the heardra heorte the cenre",
         "the silver salmon slipped the sullen stream"]
    st = _stream(d)
    check("undeclared, `alliterative long line` REFUSES naming `lifts`",
          _refused(_pairs(st, "alliterative long line"), "lifts"))
    rep = R.search_lifts(st)
    check("`search_lifts` derives a map from PROMINENCE and names its source",
          st.supply("lifts").state == "present"
          and rep["source"].startswith("prominence"),
          f"{rep['lines']} line(s), source={rep['source']!r}")
    check("...and both lift schemas then judge instead of refusing",
          not isinstance(_pairs(st, "alliterative long line"), R.Refusal)
          and not isinstance(
              _pairs(st, "fourth lift must not alliterate"), R.Refusal))
    st2 = _stream(d)
    R.declare_lifts(st2, {0: (0, 2, 4, 6)})
    check("`declare_lifts` takes a hand scansion and does NOT check it "
          "against prominence — a declared scansion is the caller's claim "
          "and a checker outranking it would be doctrine 1 inverted",
          st2.frames.lifts == {0: (0, 2, 4, 6)}
          and st2.frames.lift_source == "declared")
    check("the count per half-line is a PARAMETER, not a fiat — the "
          "alliterative long line's four is a convention of the form",
          R.LIFTS_PER_HALF_LINE == 2 and R.HALVES_PER_LINE == 2)


def test_beat_and_selectivity():
    print("\n7. `beat`, and THE CHECK THAT CATCHES A RUBBER STAMP")
    d = ["the rattle and the cattle in the meadow",
         "a shadow on the window of the widow"]
    st = _stream(d)
    check("undeclared, `offbeat internal rhyme` REFUSES naming `beat` — "
          "doctrine 4's default is untouched",
          _refused(_pairs(st, "offbeat internal rhyme"), "beat"),
          str(_pairs(st, "offbeat internal rhyme"))[:90])
    by = {}
    for k, u in enumerate(st.units):
        by.setdefault(u.line, []).append(k)
    R.declare_beat(st, {ln: tuple(v[::3]) for ln, v in by.items()})
    check("declared, it answers — doctrine 4 refuses an INFERRED grid and "
          "always allowed 'a declared tempo', which is what this is",
          not isinstance(_pairs(st, "offbeat internal rhyme"), R.Refusal),
          str(_pairs(st, "offbeat internal rhyme")))
    check("the schema keeps BOTH the capability gate and the placement — the "
          "gate is what makes an undeclared grid a refusal, the placement is "
          "what makes a declared one selective, and either alone is one of "
          "the two defects this schema has had",
          "beat" in R.REGISTRY["offbeat internal rhyme"].capabilities()
          and any(p.kind == "off_beat" for p in
                  R.REGISTRY["offbeat internal rhyme"].placement))

    # THE SAME DEFECT, THE OTHER SCHEMA. `trite rhyme` carried
    # `requires=("frequency",)` and two AGREE channels, so a stamped
    # capability would have labelled every perfect rhyme trite —
    # `UNPROVIDABLE`'s `would_manufacture` said exactly that.
    st3 = _stream(["we walked out in the sun", "and everything was fun",
                   "i wore a bright red cap", "he heard the thunder clap"])
    # REPINNED 2026-11-22 (owner's ruling: the 30 declared trite pairs come
    # out everywhere, and `trite rhyme` with them). ~~"`trite rhyme` is
    # SELECTIVE: it flags the declared pair sun/fun and NOT cap/clap"~~ and
    # ~~"...and it reads the DECLARED pair list"~~. The same two pairs now
    # show the new truth: sun/fun is an ordinary perfect rhyme, exactly as
    # cap/clap is, and no schema reads the declared list.
    got = _pairs(st3, "perfect rhyme")
    check("sun/fun is an ordinary perfect rhyme now, exactly as cap/clap is — "
          "no schema singles out a declared trite pair",
          "trite rhyme" not in R.REGISTRY
          and not isinstance(got, R.Refusal) and {(1, 2), (3, 4)} <= got,
          str(got))
    check("...and nothing reads the declared pair list: no schema names "
          "`quotient:trite`",
          not [n for n, sch in R.REGISTRY.items()
               if "quotient:trite" in sch.capabilities()])

    # THE SIBLING QUOTIENT, WHICH NOTHING WAS EXERCISING (2026-08-23).
    # `eng.English` began declaring BOTH `trite` and `manner` on 2026-08-22.
    # `trite` got the check above (until it came out, 2026-11-22); `manner`
    # got none, and the gap was found
    # by stubbing each function in `quality/quotients.py` one at a time and
    # asking which checks noticed — `manner` was answered by nothing in the
    # tree, because `test_relations.py` exercises `family rhyme` through an
    # `EnglishFixture` that declares no quotients and never touches the
    # SHIPPED partition. A capability with no regression behind it is the
    # same defect as a capability with no predicate behind it, one layer out.
    st4 = _stream(["i heard the alley cat", "he wore a paper cap",
                   "she called the empty can", "they left it on the mat"])
    fam = _pairs(st4, "family rhyme")
    perf = _pairs(st4, "perfect rhyme")
    check("`family rhyme` runs on the SHIPPED English phonology's own manner "
          "partition — no caller declaration, no fixture",
          not isinstance(fam, R.Refusal)
          and "quotient:manner" in R.REGISTRY["family rhyme"].capabilities(),
          f"{fam}")
    check("...and the partition is doing the work its label claims: it adds "
          "cat/cap and cap/mat, which are T~P at the coda and both stops, to "
          "the perfect rhymes — a superset, not a relabelling",
          fam > perf and (1, 2) in fam and (2, 4) in fam,
          f"family {sorted(fam)} vs perfect {sorted(perf)}")
    check("...and it EXCLUDES every pair carrying `can`, whose N is a nasal "
          "— which is the half a stamped capability could never have given, "
          "since a schema that only gates fires on everything or nothing",
          not any(3 in p for p in fam),
          f"pairs touching line 3 (`can`): "
          f"{sorted(p for p in fam if 3 in p) or 'none'}")
    _ph = get_phon("eng")
    _saved = _ph.quotients
    try:
        _ph.quotients = {}
        _bare = R.build_stream(
            ["i heard the alley cat", "he wore a paper cap",
             "she called the empty can", "they left it on the mat"],
            _ph, declaration={"language": "eng"})
        _out = R.line_pairs_for(R.REGISTRY["family rhyme"], _bare)
    finally:
        _ph.quotients = _saved
    check("...and withdrawing the phonology's declaration puts the schema "
          "straight back to REFUSING by name — so the shipped partition is "
          "what makes it answer, not the channels it would have anyway",
          isinstance(_out, R.Refusal) and _out.capability == "quotient:manner",
          f"{_out if isinstance(_out, R.Refusal) else sorted(_out)}")


def test_the_whole_registry():
    print("\n8. THE CENSUS — every schema askable, and it is DERIVED")
    print(f"     (the witness tables' contrast words are drawn at seed "
          f"{SW.SEED}; set LYRIC_DRAW_SEED to replay another)")
    from quality import schema_census as CEN
    rep = CEN.census()
    check(f"all {len(R.REGISTRY)} schemas are askable with every declarable coordinate "
          "declared — 0 blocked",
          len(rep["blocked"]) == 0 and len(rep["live"]) == len(R.REGISTRY),
          f"{len(rep['live'])} live / {len(R.REGISTRY)}, "
          f"{len(rep['blocked'])} blocked: {sorted(rep['blocked'])}")
    # REPINNED 2026-09-25 from 21: `broken rhyme` left the roster when
    # `a_is_split_token` stopped counting as an intra-line placement (its
    # partner is the END of the next line), so it is a line-pair relation.
    check("20 of them are INTRA-LINE and are read by the figures route, not "
          "by a mandate — a pair of lines cannot stand in a one-line figure",
          len(rep["intra"]) == 20 and "broken rhyme" not in rep["intra"],
          len(rep["intra"]))
    check("3 answer under their OWN phonology, which is a language "
          "coordinate (M-4) and not a gap in the registry",
          len(rep["other_language"]) == 3, rep["other_language"])
    # M-311. A census-only witness (monorhyme over a stanza, a chain across
    # two, a deprecated schema the draw pool must not certify)
    # is graded with the sections it needs, and must answer exhibit-yes,
    # contrast-no exactly as a DRAWABLE_EXHIBITS row does.
    framed = {n: rep["semantic_status"][n].get("verdicts")
              for n in SW.CENSUS_EXHIBITS}
    check("every CENSUS_EXHIBITS row answers [True, False] through "
          "Reviser.grade with its declared sections, if any (M-311)",
          all(v == [True, False] for v in framed.values()), framed)
    # ...and a recorded grader finding stays a finding only while the grader
    # is still wrong. The day a repair makes a row answer as expected this
    # goes red, so the row moves to the exhibit tables instead of sitting
    # here as evidence of a defect that no longer exists (doctrine 17).
    fixed = [n for n, f in rep["witness_findings"]
             if f["verdicts"] and f["verdicts"] == f["expected"]]
    check("every `schema_witnesses.WITNESS_FINDINGS` row is still graded wrongly "
          "or refused — a repaired one belongs in DRAWABLE_EXHIBITS or "
          "CENSUS_EXHIBITS (M-311)", not fixed, fixed)
    # The check above covers a finding only if the census graded it, so the
    # census must re-grade EVERY name in the table, not the ones it prints.
    graded = sorted(n for n, _ in rep["witness_findings"])
    check("...and the census re-grades every `WITNESS_FINDINGS` name, so the "
          "check above reaches each of them (M-311)",
          graded == sorted(SW.WITNESS_FINDINGS), graded)
    # F7: `enjambed rhyme` was once counted validated on a LINKED-rhyme
    # witness (the same Torry Anderson pair as `linked rhyme`). It must stay
    # out of the exhibit tables and unvalidated while the schema still
    # accepts that linked pair — the row above goes red the day it does not.
    enj = dict(rep["witness_findings"]).get("enjambed rhyme") or {}
    check("`enjambed rhyme` is a finding, not a witness: absent from "
          "DRAWABLE_EXHIBITS, unvalidated, and still accepting the "
          "linked-not-enjambed pair it must refuse (M-311 F7)",
          "enjambed rhyme" not in SW.DRAWABLE_EXHIBITS
          and rep["semantic_status"]["enjambed rhyme"]["status"]
          == "unvalidated"
          and enj.get("verdicts", [None])[0] is True
          and enj.get("expected", [None])[0] is False,
          enj)
    # THE COUNT ABOVE ~~IS 77~~ WAS 77 (IT IS `len(R.REGISTRY)`, 78 SINCE M-40)
    # AND THREE OF THOSE WERE LIVE ON A FIXTURE. That
    # was true before 2026-08-23 too -- `earlier` and `poet` have always been
    # constructed inputs -- and the census did not say so, so "77 askable"
    # read as "77 working". `proest` joined them the day the invented Welsh
    # circumflex rule came out of `cym.Welsh`. Pinned here so the disclosure
    # cannot quietly disappear from the report the way it was never in it.
    #
    # ~~FIVE~~ FOUR SINCE 2026-09-25: `平仄 tonal template` left the list when
    # `quality/sourced_tables.py` shipped Wang Li's 五絕 仄起 pattern and the
    # census began declaring the sourced one. The list SHRINKS only by a
    # table; the other four still name what they wait for. Its witness is
    # graded on the figures route (`quality/figure_exhibits.py`), which
    # declares the sourced table there (review of #396).
    check(f"...and the census NAMES the ones that answer only on a fixture it "
          f"declares itself — {len(R.REGISTRY)} askable is not "
          f"{len(R.REGISTRY)} shipped, and the report has to be the thing "
          f"that says so (doctrine 94)",
          rep["fixture_only"] == ["dialect rhyme", "historical rhyme",
                                  "proest", "rhyming slang"],
          str(rep["fixture_only"]))
    from quality import sourced_tables as ST
    check("...and each of the four has a written SOURCE-NEEDED row naming "
          "the published work that would lift it (doctrine 39)",
          sorted(ST.UNSOURCED) == rep["fixture_only"]
          and all("Not written" in v for v in ST.UNSOURCED.values()),
          str(sorted(ST.UNSOURCED)))
    row = rep["semantic_status"]["平仄 tonal template"]
    from quality import figure_exhibits as FE
    check("...and the schema that left carries a witness AND a contrast "
          "graded through the SOURCED table, not the census fixture, on the "
          "figures route that declares it",
          row["status"] == "witness_and_contrast"
          and row["verdicts"] == [True, False]
          and row["evidence"] == FE.EVIDENCE
          and FE.FIGURE_EXHIBITS["平仄 tonal template"]["declare"]
          == ("tonal_template", ST.TONAL_FORM)
          and FE.DECLARERS["tonal_template"]
          is ST.declare_regulated_template, str(row))
    # NAMING THE COORDINATE, not just the schema. A reason that says "needs
    # more work" is the bare verdict doctrine 20 refuses; a reason that names
    # `earlier`, `poet` or `quotient:vowel_class` tells a caller with the
    # table exactly which declaration lifts it.
    _missing = {n: [c for c in R.REGISTRY[n].capabilities()
                    if c in CEN.FIXTURE_ONLY[n]]
                for n in rep["fixture_only"]}
    check("...and every one of them carries a written reason that NAMES the "
          "capability it is standing in for, so a caller holding the table "
          "knows which declaration lifts it",
          all(_missing[n] and len(CEN.FIXTURE_ONLY[n]) > 80
              for n in rep["fixture_only"]),
          str({n: (_missing[n], len(CEN.FIXTURE_ONLY[n]))
               for n in rep["fixture_only"]}))



def test_semantic_witnesses_m313():
    """9. `MISSING.md` M-313: the repetition figures and the non-English
    pair rhymes — which carry a quoted witness and contrast through the
    grade route, and, for the rest, that each recorded blocker still names
    what actually stops it (doctrine 48: the reason is re-derived, not
    trusted)."""
    print("\n9. M-313 — repetition figures and non-English pair rhymes")
    from quality import schema_census as CEN
    from quality.phonology import declared
    from quality.revise import Reviser
    from quality.schemes import mandate
    rep = CEN.census()
    sem = rep["semantic_status"]
    ok = ("anadiplosis", "polyptoton", "repetition", "epistrophe / radif")
    check("four carry a quoted witness AND an independent contrast through "
          "`Reviser.grade` — verdicts exactly [True, False]",
          all(sem[n]["status"] == "witness_and_contrast" for n in ok),
          {n: sem[n].get("verdicts") for n in ok})
    stale = sorted(n for n in CEN.SEMANTIC_BLOCKERS
                   if sem[n]["status"] != "unvalidated")
    check("every recorded blocker still blocks: a schema that starts "
          "answering has its blocker text removed, not left standing",
          not stale, stale)
    rv = Reviser()

    def _grade(name, lines, *groups):
        m = mandate([list(g) for g in groups], n_lines=len(lines),
                    default_relation="schema:" + name)
        return rv.grade(list(lines), m)
    ep_lines = SW.CONTEXT_CONTROLS["epistrophe / radif"][0]
    g = _grade("epistrophe / radif", ep_lines[1:], ("1", "2"))
    check("WHY epistrophe is a context row: its two-line contrast, alone, "
          "REFUSES on an empty `refrain_tail` frame rather than violating",
          g["refusals"] and "refrain_tail" in g["refusals"][0]["reason"]
          and not g["violations"],
          [r["reason"][:90] for r in g["refusals"]])
    # ON REVIEW: homoioteleuton was counted validated on possessing~estimate,
    # a contrast that differs in rhyme as well as affix and so cannot show
    # the rule over-generous. With two quoted rhymes that are NOT
    # homoioteleuton it is a finding (M-313 F8); this goes red the day the
    # rule stops accepting them, so the row can move back to the witnesses.
    from quality import morphology as MO
    ht = dict(rep["witness_findings"]).get("homoioteleuton") or {}
    check("homoioteleuton is a FINDING, not a witness: `forbidden` (so never "
          "drawable), out of CONTEXT_CONTROLS, unvalidated, and grading "
          "flatter~matter and day~May True where both must be False",
          R.REGISTRY["homoioteleuton"].normative == "forbidden"
          and "homoioteleuton" not in SW.DRAWABLE_EXHIBITS
          and "homoioteleuton" not in SW.CONTEXT_CONTROLS
          and sem["homoioteleuton"]["status"] == "unvalidated"
          and ht.get("verdicts") == [True, False, True, True]
          and ht.get("expected") == [True, False, False, False],
          ht)
    check("...and the blocker's two premises hold: flatter and matter read "
          "one shared `-er`, and day and May carry no affix at all",
          MO.affix("flatter") == MO.affix("matter") == "-er"
          and MO.affix("day") == MO.affix("May") == "",
          [MO.segment(w) for w in ("flatter", "matter", "day", "May")])
    for name, cap in (("antanaclasis", "'sense'"),
                      ("refrain by reference", "'stub_resolution'")):
        lines, w, c = SW.CONTEXT_CONTROLS[name]
        g = _grade(name, lines, w, c)
        check(f"{name}: both controls REFUSE and the refusal names {cap} — "
              f"the grade route has no seam to declare it",
              sem[name].get("verdicts") == [None, None]
              and all(cap in r["reason"] for r in g["refusals"]),
              [r["reason"][:90] for r in g["refusals"]])
    # REPINNED (stage 4, 2026-11-16): ~~the canonical one-substitution
    # instance was judged NOT to stand, a finding against the definition~~.
    # The row is the one-word diff now, so the witness stands and its
    # contrast does not.
    check("incremental repetition: the one-substitution witness stands, "
          "its contrast does not",
          sem["incremental repetition"]["status"] == "witness_and_contrast"
          and sem["incremental repetition"].get("verdicts") == [True, False],
          sem["incremental repetition"].get("verdicts"))
    langs = {n: {t.lang for t in R.REGISTRY[n].traditions}
             for n in ("qafiya (before the radif)", "dvitiyakshara-prasa",
                       "monai")}
    have = set(declared())
    check("the language premises: qafiya's traditions are ara/fas/hin; "
          "dvitiyakshara-prasa's and monai's are Dravidian or Sanskrit; of "
          "those only fas and san have a phonology",
          langs["qafiya (before the radif)"] == {"ara", "fas", "hin"}
          and langs["dvitiyakshara-prasa"] == {"tel", "kan", "san", "tam"}
          and langs["monai"] == {"tam"}
          and set().union(*langs.values()) & have == {"fas", "san"},
          (langs, sorted(have)))
    check("the shape premise: monai and dvitiyakshara-prasa quantify over "
          "a stanza, which a two-token mandate cannot carry",
          not R.pair_scope_representable(R.REGISTRY["monai"])
          and not R.pair_scope_representable(
              R.REGISTRY["dvitiyakshara-prasa"]))


def test_sourced_tonal_template():
    print("\n10. THE 平仄 TEMPLATE FROM A SOURCED TABLE (Wang Li, 五絕)")
    from quality import sourced_tables as ST
    from quality.phonology import get as get_phonology
    ltc = get_phonology("ltc")
    tmpl = R.REGISTRY["平仄 tonal template"]

    def held(lines, form=ST.TONAL_FORM, strict=False):
        st = R.build_stream(list(lines), ltc, declaration={"language": "ltc"})
        info = ST.declare_regulated_template(st, form, strict)
        got = R.line_pairs_for(tmpl, st)
        return got, info

    got, info = held(ST.TONAL_WITNESS)
    check("登鸛雀樓 fits the SOURCED 仄起 pattern on all four lines, 更 (a "
          "多音字) on a slot the source marks free",
          got.lines == {1, 2, 3, 4} and not got.undecided_lines,
          f"held {sorted(got.lines)}, undecided {sorted(got.undecided_lines)}")
    check("...and the declaration's source names the form and Wang Li, not "
          "the caller", "Wang Li" in info["source"]
          and ST.TONAL_FORM in info["source"], info["source"])
    got, _ = held(ST.TONAL_CONTRAST)
    check("the CONTRAST — each couplet's lines swapped, the same tone "
          "readings — fits on NO line",
          got.lines == set() and not got.undecided_lines,
          f"held {sorted(got.lines)}, undecided {sorted(got.undecided_lines)}")
    got, _ = held(ST.TONAL_WITNESS, strict=True)
    check("the strict 正格 (licences removed) fails 欲窮千里目 and leaves 更 "
          "undecided: the licence is the source's, and it is doing work",
          got.lines == {1, 2} and got.undecided_lines == {4},
          f"held {sorted(got.lines)}, undecided {sorted(got.undecided_lines)}")
    # ~~"...and the same poem held to the 平起 pattern fits no line"~~ —
    # struck 2026-09-25 (review of #396): the 平起 forms are no longer
    # shipped, because their 中 licences were not in what was read.
    refused = {}
    for form in ST.REFUSED_FORMS:
        try:
            ST.regulated_template(form)
            refused[form] = "ANSWERED"
        except KeyError as e:
            refused[form] = str(e)
    check("the three 五絕 forms whose licences were not read REFUSE, and say "
          "why, rather than answering on a pattern derived by 對/粘",
          len(ST.REFUSED_FORMS) == 3 and sorted(ST.WUJUE) == [ST.TONAL_FORM]
          and all("REFUSED, not derived" in v for v in refused.values()),
          refused)
    try:
        ST.regulated_template("七絕 仄起 首句入韻")
        ok = False
    except KeyError as e:
        ok = "not a sourced form" in str(e)
    check("a form the table does not source (七言) REFUSES rather than being "
          "derived here", ok)


def test_the_witness_tables_are_not_in_the_engine():
    """THE OWNER'S RULING OF 2026-12-01: no typed writing in the engine. The
    four tables of exhibit, contrast and finding lines are evidence for the
    census and these tests, and nothing the song program runs reads them, so
    they live in `quality/schema_witnesses.py`, outside what `lyric_harness`
    can import, and `relations` holds none of them."""
    print("\n11. THE WITNESS TABLES ARE OUTSIDE THE ENGINE (the owner's "
          "ruling, 2026-12-01)")
    tables = ("DRAWABLE_EXHIBITS", "CENSUS_EXHIBITS", "WITNESS_FINDINGS",
              "CONTEXT_CONTROLS")
    left = [t for t in tables if hasattr(R, t)]
    check("`relations` holds none of the four witness tables",
          not left, f"still in relations: {left or 'none'}")
    from quality import schema_witnesses as SW
    check("`quality/schema_witnesses.py` holds all four",
          all(isinstance(getattr(SW, t, None), dict) for t in tables),
          [t for t in tables if not isinstance(getattr(SW, t, None), dict)])
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "map"))
    import build as map_build
    reach = map_build.import_closure()
    check("the song program's import closure reaches `relations` and not "
          "`schema_witnesses`, so no shipped module holds the tables",
          "quality/relations.py" in reach
          and "quality/schema_witnesses.py" not in reach,
          f"{len(reach)} modules in the closure")


def test_the_witness_rows_read_their_corpus_lines():
    """THE OWNER'S RULING OF 2026-12-01: real source text is cited by file
    and line, never quoted. A row of the witness tables that is a line of a
    corpus file is `schema_witnesses.cite(file, line, digest)`, read from the
    corpus when the module loads, and an edited contrast is that read line
    with one word swapped. The files searched are the corpus files the
    module names, in a citation or a comment: a constructed row that happens
    to match a line of some other file is not a quotation of it. A name is
    any `.txt` file name the module holds, whatever its prefix, and each
    must be exactly one corpus file, so a row read from a file outside the
    `eng_` songs (`whitman.txt`, or a file of another language) is searched
    too."""
    print("\n12. A WITNESS ROW THAT IS A REAL LINE READS IT FROM ITS FILE AND "
          "LINE (the owner's ruling, 2026-12-01)")
    import ast
    import glob
    import re
    from quality import corpus_lines as CL
    from quality import schema_witnesses as SW
    with open(os.path.join(HERE, "schema_witnesses.py"),
              encoding="utf-8") as f:
        src = f.read()
    corpus = os.path.join(os.path.dirname(HERE), "corpus")
    named = sorted(set(re.findall(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.txt\b",
                                  src)))
    paths = {n: glob.glob(os.path.join(corpus, "**", n), recursive=True)
             for n in named}
    check("every corpus file the module names is in the corpus",
          all(len(v) == 1 for v in paths.values()),
          sorted(n for n, v in paths.items() if len(v) != 1))
    whole, near = {}, {}
    for name, found in paths.items():
        for p in found:
            with open(p, encoding="utf-8") as f:
                for line in CL.sung_lines(f.read()):
                    ws = tuple(CL.words_of(line))
                    whole.setdefault(ws, name)
                    for i in range(len(ws)) if len(ws) >= 4 else ():
                        near.setdefault(ws[:i] + (None,) + ws[i + 1:], name)
    tables = ("DRAWABLE_EXHIBITS", "CENSUS_EXHIBITS", "WITNESS_FINDINGS",
              "CONTEXT_CONTROLS")
    quoted, edited = [], []
    for node in ast.parse(src).body:
        if not (isinstance(node, ast.Assign) and any(
                getattr(t, "id", "") in tables for t in node.targets)):
            continue
        for n in ast.walk(node.value):
            if not (isinstance(n, ast.Constant) and isinstance(n.value, str)):
                continue
            ws = tuple(CL.words_of(n.value))
            if ws and ws in whole:
                quoted.append(f":{n.lineno} {whole[ws]}")
            elif len(ws) >= 4 and any(
                    ws[:i] + (None,) + ws[i + 1:] in near
                    for i in range(len(ws))):
                edited.append(f":{n.lineno}")
    print(f"     ({len(named)} corpus files named, {len(whole)} of their "
          f"lines searched)")
    check("no row quotes a line of those files; each reads it with `cite`",
          not quoted, f"{len(quoted)} quoted: {quoted[:6]}")
    check("no row is one of those lines with one word changed by hand",
          not edited, f"{len(edited)} edited: {edited[:6]}")
    print(f"     (contrast words drawn at seed {getattr(SW, 'SEED', None)}: "
          + "; ".join(f"{t.split('/', 1)[1]} {w}" for t, (w, _)
                      in sorted(getattr(SW, "DRAWN", {}).items())) + ")")
    cite = getattr(SW, "cite", None)
    try:
        cite("sonnets.txt", 1, "0000000000")
        moved = None
    except Exception as e:  # noqa: BLE001 - the type is what is checked
        moved = e
    check("`cite` refuses a line whose digest does not match, naming the "
          "file and line",
          type(moved).__name__ == "CitationMoved"
          and "corpus/sonnets.txt:1 " in str(moved), repr(moved))


if __name__ == "__main__":
    for fn in (test_orthography, test_delivery, test_stub_resolution,
               test_senses, test_period_surface, test_lifts,
               test_beat_and_selectivity, test_the_whole_registry,
               test_semantic_witnesses_m313,
               test_sourced_tonal_template,
               test_the_witness_tables_are_not_in_the_engine,
               test_the_witness_rows_read_their_corpus_lines):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("every capability the registry names is DECLARABLE, every "
          "declaration is the caller's, and nothing is inferred")
