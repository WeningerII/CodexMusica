#!/usr/bin/env python3
"""Span provenance — does the number, its label and its evidence agree?

BACKLOG adversary 7, item 1.2. `line_anchors` returns SEVERAL candidate anchor
spans per line; `best_score` takes the max over all pairs of them; every
consumer then printed that number beside `endwords[i]/endwords[j]`. When the
winning span is an interior mosaic reach the report names a pair that had
nothing to do with the number — `go/receipt 0.579` was `get to go` against the
last syllable of `receipt`. Doctrine 45: a checker that silently picks a
coordinate is making a claim it never states.

WHAT IS PINNED HERE

1. the original bad report line, as a REPRODUCTION rather than a description
2. every syllable `line_anchors` produces carries the word it came from
3. `best_score` names the winning span pair and the size of the search
4. `search_k` is recorded — doctrine 56's precondition, since a max over k
   hypotheses needs a null under the same search and you cannot build one
   without knowing k
5. a tie at the maximum is REPORTED, because then the named span is one of
   several and picking in silence is the same defect one level down
6. the provenance is ABSENT rather than invented when an anchor was built
   outside `line_anchors`
7. the consumers actually print it: check_scheme, the graph, the chains
8. attribution preserves the currently adopted oracle and its exact refusals;
   explicitly re-adopted pronunciation coverage changes retain their history

and, added 2026-08-11 when the floor turned out not to be the ceiling:

10. THE SPANS CANNOT BE SEPARATED FROM THE NUMBER. Carrying them as a KEY met
   the acceptance and not the point: a key is a flag, and a flag gets dropped.
   `best_score` returns a `Scored` whose TYPE is the marker (the `Readings`
   precedent) and whose `spans` cannot be deleted, popped, or replaced by
   anything that is not an `Attribution` (the `FitRefusal.__bool__` precedent:
   the separation RAISES rather than quietly succeeding).
11. the report line CHECKS ITS OWN CLAIM. `report_pair` renders the number and
   the two words a caller wants beside it in one call, and says so when they
   are not the pair that was compared.
12. the five-way span partition, and the SUBSTITUTED member of it: a
   hyphenated token whose pieces did not all reach the lexicon is a label
   naming a string the harness never read — `hill-zide` anchored on `hill`.
   Found by the G2P cell over the song corpus, folded in here because it is
   `go/receipt` one level down, and pinned on the SONNETS, where it also
   occurs and where nothing was looking for it.
13. the sweep itself: `quality/audit_spans.py`, adversary 7's instrument, and
   the numbers it reports over the oracle.

and, separately (BACKLOG 2.4), that the refrain-pointer stub is not an English
printing convention and its language is a declared coordinate.
"""

import re
import os
import dataclasses
import sys
import json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import lyric_harness as lh  # noqa: E402
from quality.corpus_lines import cite  # noqa: E402

#: REAL LINES, CITED, NOT QUOTED (the owner's ruling of 1 Dec 2026: real
#: source text is cited by file and line, never quoted). Each is read from
#: `corpus/<path>` when this module loads; `cite` fails, naming the file and
#: line, if the corpus line moves or changes.
SONNETS_37 = cite("sonnets.txt", 37, "e163f91bf4")
SONNETS_38 = cite("sonnets.txt", 38, "bf9d8df68b")
MYNYDDOG_672 = cite("song/cym_song_mynyddog.txt", 672, "887cf3c9c2")
MYNYDDOG_299 = cite("song/cym_song_mynyddog.txt", 299, "15138a746f")
MYNYDDOG_935 = cite("song/cym_song_mynyddog.txt", 935, "0f1f3284d1")
HANBY_30 = cite("song/eng_parlour_benjamin_hanby.txt", 30, "ea7c751949")
UUDEMPIA_187 = cite("song/fin_kanteletar_uudempia.txt", 187, "e4d4b402bc")
ADDISON_9 = cite("song/eng_hymn_addison.txt", 9, "a51aadc31e")
LAULUKIRJA_2639 = cite("song/fin_wahanen_laulukirja.txt", 2639, "3fc6961d22")
LAULUKIRJA_2832 = cite("song/fin_wahanen_laulukirja.txt", 2832, "35ef38a065")
LAULUKIRJA_2928 = cite("song/fin_wahanen_laulukirja.txt", 2928, "ffcdbdc3e4")
LAULUKIRJA_2984 = cite("song/fin_wahanen_laulukirja.txt", 2984, "9b12994f89")
LAULUKIRJA_3059 = cite("song/fin_wahanen_laulukirja.txt", 3059, "c855bf07da")
GALL_189 = cite("song/eng_celtic_msm_richard_gall.txt", 189, "257fa26c05")
KANTELETAR_7328 = cite("song/fin_kanteletar.txt", 7328, "af69d1f5f5")
KANTELETAR_7956 = cite("song/fin_kanteletar.txt", 7956, "36cb763943")
KANTELETAR_8114 = cite("song/fin_kanteletar.txt", 8114, "017576bc9e")
KANTELETAR_8123 = cite("song/fin_kanteletar.txt", 8123, "0c45885da2")
KANTELETAR_8132 = cite("song/fin_kanteletar.txt", 8132, "b089c2569b")
KANTELETAR_8141 = cite("song/fin_kanteletar.txt", 8141, "e82a83da41")
KANTELETAR_26503 = cite("song/fin_kanteletar.txt", 26503, "ca9b4d2258")
HANBY_54 = cite("song/eng_parlour_benjamin_hanby.txt", 54, "2d0a53ba3b")

LEX = lh.Lexicon()
DECL = lh.Declaration()
FAILURES = []
with open(os.path.join(HERE, "report_slang_oracle.json")) as _stream:
    ORACLE = json.load(_stream)
ATTRIBUTION = ORACLE["span_attribution"]


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def anchors(text, promote=False):
    return lh.line_anchors(LEX, text, promote=promote)[0]


# ---------------------------------------------------------------------------

def test_the_original_bad_report_line():
    print("\n1. the report line that started this: `go/receipt 0.579 RHYME`")
    aa = anchors("I don't get to go")
    bb = anchors("how they read the address like a receipt")
    s = lh.best_score(aa, bb, DECL, "go", "receipt")
    check("the original scalar remains 0.579 and the pair stands in NO "
          "relation (an empty relation set, printed NO_RELATION)",
          s["total"] == 0.579 and s["relations"] == frozenset()
          and lh.relation_label(s) == "NO_RELATION",
          f"total {s['total']}  relations {sorted(s['relations'])}")
    sp = s["spans"]
    check("the winning LEFT span is the mosaic reach, not the end word",
          sp["a"]["words"] == ["get", "to", "go"], sp["a"]["text"])
    check("the winning RIGHT span is part of a word, and says which part",
          sp["b"]["words"] == ["receipt"] and sp["b"]["partial_word"]
          and sp["b"]["runs"][0]["syllables"] == 1
          and sp["b"]["runs"][0]["word_syllables"] == 2,
          lh.span_label(sp["b"]))
    check("the pair is flagged MOSAIC on the left only",
          sp["mosaic"] and sp["mosaic_a"] and not sp["mosaic_b"])
    note = lh.spans_note(s)
    check("and the printable note names both spans and the search size",
          # REPINNED 2026-10-30: ~~k=6~~ -> k=12, `go` gains its rule-derived
          # toe reading G OE1 (M-322), so the search covers twice the readings.
          "get to go" in note and "receipt" in note and "k=12" in note,
          note)


def test_every_syllable_knows_its_word():
    print("\n2. anchors carry word provenance, and it is derived from the "
          "NUCLEUS")
    # THE COUNT IS THE POINT. Until 2026-08-23 this closed on
    # `check("every syllable ... is tagged", True, "word, widx, ...")`: the
    # loop could visit zero syllables -- three anchor lists of empty anchors
    # would do it -- and the report still printed PASS, and it named four
    # fields while testing one. Both halves are now asserted (doctrine 17).
    WANT = {"word", "widx", "syl_in_word", "word_syllables"}
    tagged = 0
    for ancs in (anchors("I don't get to go"),
                 anchors("how they read the address like a receipt"),
                 anchors("the cattle waded through the silt")):
        assert ancs
        for a in ancs:
            for syl in a:
                if not WANT <= set(syl):
                    check("every syllable is tagged", False,
                          f"missing {sorted(WANT - set(syl))} on {syl}")
                    return
                tagged += 1
    check("every syllable of every candidate anchor is tagged",
          tagged > 0,
          f"{tagged} syllables over three lines, each carrying "
          f"{', '.join(sorted(WANT))}")
    # syllabify maximises the onset of the NEXT syllable, so consonants cross
    # word boundaries and the vowel is the only phone whose word is certain.
    a = anchors("a nation")[0]
    check("a word's own syllable count is recorded, not the span's",
          all(s["word_syllables"] == 2 for s in a if s["word"] == "nation"),
          f"{[(s['word'], s['syl_in_word'], s['word_syllables']) for s in a]}")
    # the promoted variant is a COPY of the last syllable and must keep its tag
    prom = anchors("I don't get to go", promote=True)
    check("the metrically-promoted variant keeps its word tag",
          all("widx" in s for a in prom for s in a),
          f"{len(prom)} candidates with promotion on")


def test_search_size_is_recorded():
    print("\n3. doctrine 56 — a max over k hypotheses records k")
    aa = anchors("I don't get to go")
    bb = anchors("how they read the address like a receipt")
    s = lh.best_score(aa, bb, DECL, "go", "receipt")
    sp = s["spans"]
    check("search_k is the product of the two candidate counts",
          sp["search_k"] == len(aa) * len(bb) == sp["candidates_a"]
          * sp["candidates_b"],
          f"k={sp['search_k']} = {len(aa)} x {len(bb)}")
    check("`beat` is GONE — it was `search_k - 1` stored as a bare key that "
          "no production path read (M-137); a derived value is the reader's "
          "arithmetic, not a banked field",
          "beat" not in sp, sorted(sp))
    # M-137: the two factors are CONSUMED now, by the null under the same
    # search, and the consumer reports them apart from their product.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import search_null as SN
    shape = SN.search_shape([(aa, bb, "go", "receipt")], DECL)
    check("`search_null.search_shape` reads candidates_a/candidates_b and "
          "reports k as their product, per side",
          shape["pairs"] == 1 and shape["mean_k"] == sp["search_k"]
          and shape["mean_a"] == sp["candidates_a"]
          and shape["mean_b"] == sp["candidates_b"], shape)
    check("`span_kind` ITERATES `SPAN_KINDS` — the declared order is the "
          "enforced order, one statement (M-137)",
          tuple(lh._SPAN_KIND_TESTS) == lh.SPAN_KINDS
          and "for kind in SPAN_KINDS" in
          __import__("inspect").getsource(lh.span_kind),
          lh.SPAN_KINDS)
    check("the winning anchors themselves are returned, not just their words",
          sp["anchor_a"] in aa and sp["anchor_b"] in bb)
    check("a max over k is not a max over 1 here — the search is real",
          sp["search_k"] > 1,
          "so a bare maximum quotes a search back at itself until k is known")
    # MISSING.md M-135 — REPOINTED 2026-09-18, and the thing it pins is the
    # OPPOSITE of what it pinned before. Until today this asserted
    # `decl_fields == []`: the declaration named no search, so the same bare
    # theta faced a k=6 total and a k=1 total and nothing said so. The
    # coordinate has landed, so the absence is no longer the finding and
    # pinning it would keep the defect rather than the fix (doctrine 17's
    # shape, applied to a check).
    #
    # WHAT IT PINS NOW IS THE HALF OF THE RULING THAT SURVIVED MEASUREMENT.
    # M-135 proposed declaring the search AND refusing a realized k beyond a
    # calibrated bound. Cutting this module's own sweep by realized k found
    # no such bound exists, so the refusal half was WITHDRAWN and replaced by
    # disclosure. This section therefore requires three things at once: that
    # the search is real, that it is now NAMED, and that naming it gates
    # NOTHING — because a session reading the field could reasonably assume a
    # declared coordinate refuses something, and here it deliberately does
    # not.
    # endword_only returns ONE candidate, not a list — best_score wants lists.
    one = lh.best_score([SN.endword_only(aa)], [SN.endword_only(bb)], DECL,
                        "go", "receipt")
    decl_fields = [f.name for f in dataclasses.fields(DECL)
                   if "search" in f.name.lower() or f.name == "k"]
    check("the k=6 search beats its own k=1 restriction, and the search is "
          "now a DECLARED coordinate (MISSING.md M-135)",
          one["spans"]["search_k"] == 1
          and s["total"] > one["total"]
          and decl_fields == ["search"]
          and "search_k" in DECL.search,
          f"k={sp['search_k']} scores {s['total']:.3f} vs k=1 "
          f"{one['total']:.3f}; declaration k-fields {decl_fields}")
    # AND IT GATES NOTHING, which is the withdrawn half made mechanical. Both
    # totals face the identical bare theta: the declaration states what the
    # maximum was taken over and moves no admission.
    # NOT `x == x`. The first draft of this check compared one expression to
    # itself, which is the species this repository's own test discipline
    # section is about: a condition no change to the tree can move. The
    # discriminating question is whether the NEW COORDINATE moves a score,
    # so it is asked by changing the coordinate and re-scoring.
    other = dataclasses.replace(DECL, search="a different declared search")
    s_other = lh.best_score(aa, bb, other, "go", "receipt")
    check("declaring the search moves NO verdict — re-scoring under a "
          "DIFFERENT declared search is byte-identical, and no k bound "
          "exists to refuse anything",
          s_other["total"] == s["total"]
          and s_other["relations"] == s["relations"]
          and s_other["spans"]["search_k"] == sp["search_k"]
          and not any(f.name.startswith("theta_search")
                      or f.name.endswith("_k_max")
                      for f in dataclasses.fields(DECL)),
          f"{s_other['total']:.6f} == {s['total']:.6f} under a changed "
          f"`search`; no k bound is declared, because M-135's refusal half "
          f"is withdrawn on the measurement that the two populations invert")
    # THE MIXTURE IS DISCLOSED, AND THE MODAL BUCKET IS THE ONE THAT FAILS.
    # This is the finding that replaced the bound: the adopted scalar clears
    # on an average its own modal bucket does not reach.
    modal = SN.PER_K_CROSSOVER[("sonnets", (3, 4))]
    check("the adopted crossover is a MIXTURE: the sonnet bucket carrying "
          "the mode has a crossover ABOVE theta_rhyme and buys nothing",
          SN.CROSSOVER < DECL.theta_rhyme
          and modal["crossover"] > DECL.theta_rhyme
          and modal["buys_pp"] <= 0.0,
          f"adopted {SN.CROSSOVER} < theta {DECL.theta_rhyme}, but the "
          f"k=3-4 bucket's {modal['crossover']} sits above it and buys "
          f"{modal['buys_pp']:+.2f} pp over {modal['pairs']} pairs")


def test_a_tie_at_the_maximum_is_reported():
    print("\n4. a tie means the named span is ONE of several")
    # A REAL tie from the oracle, not a constructed one: sonnet 1 L1-L2, where
    # `increase` and `die` each carry two dictionary readings and two of the
    # eight pairings reach the same maximum. `best_score` keeps the FIRST, and
    # a report that named it without saying it had a twin would be doctrine
    # 45's defect one level down.
    aa = anchors(SONNETS_37)
    bb = anchors(SONNETS_38)
    s = lh.best_score(aa, bb, DECL, "increase", "die")
    sp = s["spans"]
    check("a real oracle pair with two spans at the maximum reports the tie",
          # REPINNED 2026-10-30: ~~search_k == 8~~ -> 16, `increase` gains
          # rule-derived meat readings (M-322); the tie is unmoved at 2.
          sp["search_k"] == 16 and sp["tied_at_max"] == 2,
          f"{sp['tied_at_max']} tied of k={sp['search_k']}")
    check("and the printed note says so",
          "tied at the max" in lh.spans_note(s), lh.spans_note(s))
    # a clean win must NOT claim a tie
    s2 = lh.best_score(anchors("the cat"), anchors("a hat"), DECL,
                       "cat", "hat")
    check("a single-winner pair does not claim one",
          s2["spans"]["tied_at_max"] == 1,
          f"{s2['spans']['tied_at_max']} of {s2['spans']['search_k']}")
    check("`tied_at_max` counts pairs at the max, so it is never 0",
          s["spans"]["tied_at_max"] >= 1 and s2["spans"]["tied_at_max"] >= 1)


def test_provenance_is_absent_rather_than_invented():
    print("\n5. an anchor built elsewhere gets NO provenance, not a guess")
    # quality/eval_matrix.py builds anchors with anchor(syllabify(...)) and
    # calls best_score on them. Those syllables have no word tags, and a
    # provenance record that is sometimes invented is worse than one that is
    # sometimes absent.
    raw = lh.anchor(lh.syllabify(LEX.transcribe("nation")[0]))
    s = lh.best_score([raw], [raw], DECL, "nation", "nation")
    check("span_provenance returns None on an untagged anchor",
          lh.span_provenance(raw) is None)
    check("best_score still returns a `spans` record with the search size",
          s["spans"]["search_k"] == 1 and s["spans"]["a"] is None)
    check("spans_note degrades to `?` rather than naming a word it cannot see",
          "?" in lh.spans_note(s), lh.spans_note(s))
    check("an empty anchor has no provenance", lh.span_provenance([]) is None)
    check("spans_note on a score with no spans key is empty",
          lh.spans_note({"total": 1.0}) == ""
          and lh.spans_note(None) == "")


def test_the_consumers_print_it():
    print("\n6. every consumer that pairs a number with a word carries it")
    # Shakespeare 9, L10 / L12: `enjoys it` ~ `destroys it`, reported for the
    # life of the project as `it/it REPEAT`. A real mosaic rhyme carrying a
    # verdict about a pronoun.
    lines = ["Look what an unthrift in the world doth spend",
             "The wretched enjoys it",
             "But beauty's waste hath in the world an end",
             "That which he destroys it"]
    res = lh.check_scheme(LEX, lines, "ABAB", DECL)
    check("check_scheme.pair_scores carries `spans` on every pair",
          all("spans" in p for p in res["pair_scores"]),
          f"{len(res['pair_scores'])} pairs")
    check("...and a rendered `spans_note` beside it",
          all("spans_note" in p for p in res["pair_scores"]))
    p24 = next(p for p in res["pair_scores"] if p["lines"] == (2, 4))
    check("the endwords and the scored spans are SEPARATE fields, and they "
          "DIFFER on the case that named this defect",
          p24["endwords"] == ("it", "it")
          and p24["spans"]["a"]["words"] == ["enjoys", "it"]
          and p24["spans"]["b"]["words"] == ["destroys", "it"],
          f"endwords {p24['endwords']} score {p24['score']} "
          f"{p24['relations']}  ::  {p24['spans_note']}")
    check("the printed note is non-empty exactly where there is provenance",
          bool(p24["spans_note"]))

    g = lh.rhyme_graph(LEX, lines, DECL, theta=0.5)
    check("rhyme_graph found edges to report on", len(g["edges"]) > 0,
          f"{len(g['edges'])} edges")
    check("rhyme_graph edge tuples keep their 4-field shape",
          all(len(e) == 4 for e in g["edges"]),
          "test_readability pins `g['edges'] == [(2, 3, 1.0, 'RHYME')]`, so "
          "a fifth field would break a reader that unpacks it")
    check("...and edge_spans is index-aligned with edges and carries a note",
          len(g["edge_spans"]) == len(g["edges"])
          and all(g["edge_spans"][k]["nodes"] == (e[0], e[1])
                  and g["edge_spans"][k]["note"]
                  for k, e in enumerate(g["edges"])),
          str(g["edge_spans"][0]["note"]) if g["edge_spans"] else "")

    chains = lh.infer_chains(LEX, lines, DECL, theta_chain=0.5)
    check("infer_chains reports which of a chain's pairs were mosaic",
          all("mosaic_pairs" in c for c in chains),
          "mean_coherence is a mean over pairs and the endwords beside it "
          "are only the pairs' labels")
    # REPOINTED 2026-08-11 after `Declaration.coda_agreement="identity"`
    # shipped (cell BA). Sonnet 17's eyes/lies/age/rage chain was the witness
    # here — a mean_coherence printed beside four end words, with one pair
    # scored on `poet lies` against `poet's rage`, a mosaic contribution to a
    # number labelled with bare monosyllables. Under the shipped coda channel
    # that chain correctly SPLITS: `lies`~`rage` has codas Z and JH, which the
    # old scalar coda blurred together and the identity predicate does not.
    # `python3 -c "...infer_chains..."` over all 152 sonnets finds it now
    # splits into two length-2 chains (eyes/lies, age/rage) with no mosaic
    # pair between them. The capability this check exists to pin — that a
    # chain's mean_coherence can rest on a MULTI-WORD span, not just the bare
    # end word — still needs a real witness, and sonnet 19 supplies one that
    # survives the comparator change: L13/14, `thy wrong` ~ `live young`.
    # REPOINTED 2026-09-22 (the N-relation model): sonnet 19's `thy wrong`
    # ~ `live young` no longer chains — coarse relations now start on a
    # lexically stressed syllable and read the consonants between vowels —
    # so the witness moved, MEASURED over all 152 sonnets, to sonnet 14,
    # whose chain rests on `minutes tell` ~ `rain and wind`: a multi-word
    # span on both sides behind a mean labelled with bare end words.
    # RE-MEASURED 2026-09-24 on the merged tree (#375's N-relation model with
    # its shipped defaults — `nucleus_agreement="licensed"`, ASSONANCE cut
    # 0.75 — plus #377): the witness above was never observed on this tree.
    # The same all-152-sonnets `infer_chains` sweep finds sonnet 14's chain
    # find/derive/thrive resting on `heaven find` ~ `-together thrive`
    # (MOSAIC both sides), so sonnet 14 stays the witness and only the words
    # move. superseded: `minutes tell` ~ `rain and wind` (2026-09-22).
    import battery
    s14 = battery.parse_sonnets(battery.corpus_path("sonnets.txt"))[13]
    got = [m for c in lh.infer_chains(LEX, s14, DECL)
           for m in c["mosaic_pairs"]]
    check("...and on a real chain it names the mosaic pairs behind the mean",
          any("heaven find" in m["note"] and "together thrive" in m["note"]
              and "MOSAIC (both sides)" in m["note"]
              for m in got),
          str([m["note"] for m in got][:1]))


def test_the_oracle_does_not_move():
    print("\n7. attribution preserves the adopted pronunciation-aware oracle")
    import battery
    sonnets = battery.parse_sonnets(battery.corpus_path("sonnets.txt"))
    check("152 sonnets parse", len(sonnets) == 152, f"{len(sonnets)}")
    mandated = judged = refused = viol = 0
    mosaic_scored = 0
    refusal_coordinates, violation_coordinates, mosaic_coordinates = [], [], []
    for number, sn in enumerate(sonnets, 1):
        res = lh.check_scheme(LEX, sn, "ABABCDCDEFEFGG", DECL)
        mandated += res["pairs_mandated"]
        judged += res["pairs_judged"]
        refused += res["pairs_refused"]
        viol += len(res["violations"])
        refusal_coordinates.extend([number, *r["lines"]] for r in res["refusals"])
        by_pair = {p["lines"]: p for p in res["pair_scores"]}
        for v in res["violations"]:
            violation_coordinates.append([number, v[0], v[1]])
            sp = by_pair[(v[0], v[1])]["spans"]
            if sp and sp["mosaic"]:
                mosaic_scored += 1
                mosaic_coordinates.append([number, v[0], v[1]])
    for key, got in (("mandated", mandated), ("judged", judged), ("refused", refused)):
        check(f"{key} agrees with the shared oracle ({ORACLE['current'][key]})",
              got == ORACLE["current"][key] == battery.EXPECTED[key], str(got))
    check("the exact refusal and violation coordinates agree, not only their counts",
          sorted(refusal_coordinates) == ORACLE["current_partition"]["refused"]
          and sorted(violation_coordinates) == ORACLE["current_partition"]["violations"])
    # Reads battery.EXPECTED rather than a second literal (doctrine 48) -- this
    # file held its own copy of the oracle's pin and went stale on it once
    # already, when cell BA's coda-identity fix moved 81 -> 82.
    check(f"violations {battery.EXPECTED['violations']} "
          f"({battery.EXPECTED['violations'] / judged:.1%} of judged)",
          viol == battery.EXPECTED["violations"],
          f"{viol} ({viol / judged:.1%})")
    # This is the measurement the change exists to make. It is asserted as a
    # RANGE rather than a point so it fails on a structural change and not on
    # a corpus edit -- but it must never be zero, because zero would mean the
    # instrument is not looking.
    # REPINNED 2026-08-23: ~~9 of 81~~ -> ~~8 of 35~~ (doctrine 17), and
    # AGAIN 2026-08-25 -> 4 of 12: the whole-vocabulary default (M-116)
    # retired 23 more violations — a DOOR change, not a span change, the
    # same ladder step M-59 was. The two checks above pin
    # `battery.EXPECTED["violations"]` and both pass, so the oracle
    # already carried 12 and only these literals were behind.
    # AND THE LABEL WENT STALE WITHOUT THE CHECK FAILING, 2026-09-02: the
    # near-relation pricing (`MISSING.md` M-138) took the oracle 12 -> 14
    # and `mosaic_scored` did NOT move, so the assertion held while the
    # sentence a reader trusts said "of the 12" beside a rendering that
    # said "4 / 14". The COUNT is what this check pins and it is unmoved —
    # the two new violations are ordinary end-word comparisons, not mosaic
    # ones — so only the denominator in the label is corrected. Doctrine
    # 91: a count is a coordinate of the RENDERING, not only of the check.
    # 2026-09-08: 4/14 -> 3/4. Sonnet33 L2-L4 eye/alchemy is now
    # honestly refused for unresolved schema evidence. The three surviving
    # mosaics are identical-word REPEAT violations; no span rule changed.
    # 2026-09-22: 3/4 -> 4/7 as the missing slang capability stops
    # refusing three pairs. Sonnet33 is judged again; spans are unchanged.
    check(f"{ATTRIBUTION['mosaic_violations']} of {viol} violations have a mosaic span",
          mosaic_scored == ATTRIBUTION["mosaic_violations"]
          and sorted(mosaic_coordinates) == ATTRIBUTION["mosaic_coordinates"],
          f"{mosaic_scored} / {viol} "
          f"= {mosaic_scored / viol:.1%} of the oracle's violations named a "
          f"pair of words that did not produce their number")


def test_the_spans_cannot_be_separated_from_the_number():
    print("\n10. the spans are not a KEY on the score, they are the OBJECT")
    aa = anchors("I don't get to go")
    bb = anchors("how they read the address like a receipt")
    s = lh.best_score(aa, bb, DECL, "go", "receipt")
    check("best_score returns a Scored — the TYPE is the marker, so there is "
          "no flag to forget", isinstance(s, lh.Scored),
          f"{type(s).__name__}; and a Scored is still a dict, so every "
          f"existing reader works: {isinstance(s, dict)}")
    check("a single-pair `score` is NOT a Scored — the two are "
          "distinguishable by isinstance, not by remembering a key",
          not isinstance(lh.score(aa[0], bb[0], DECL, "go", "receipt"),
                         lh.Scored))
    for op, fn in (("del s['spans']", lambda: s.__delitem__("spans")),
                   ("s.pop('spans')", lambda: s.pop("spans")),
                   ("s['spans'] = None",
                    lambda: s.__setitem__("spans", None))):
        try:
            fn()
            check(f"{op} RAISES", False, "it did not")
        except TypeError:
            check(f"{op} RAISES rather than quietly succeeding", True)
    check("...and the record survived all three attempts",
          s["spans"]["a"]["words"] == ["get", "to", "go"])
    check("an Attribution is FROZEN: a provenance record that can be edited "
          "after the fact is one that can be invented",
          _raises(lambda: s["spans"].__setitem__("mosaic", False), TypeError)
          and _raises(lambda: s["spans"].update({"kind_a": "exact"}),
                      TypeError))
    check("the derived questions are on the object, not recomputed by each "
          "consumer", s.spans.differs and not s.spans.exact
          and s.spans.kinds == ("reach", "part"))
    check("`claims` evaluates the assertion a report line makes",
          not s.claims("go", "receipt"),
          "two words and a number on one line IS an assertion")
    check("str(Scored) cannot print a bare number",
          "get to go" in str(s) and str(s).startswith("0.579"), str(s)[:70])


def test_the_report_line_checks_its_own_claim():
    print("\n11. `report_pair` — one call renders the label AND the evidence")
    aa = anchors("I don't get to go")
    bb = anchors("how they read the address like a receipt")
    s = lh.best_score(aa, bb, DECL, "go", "receipt")
    out = lh.report_pair(s, "go", "receipt")
    check("the head line is the number beside the words, as before",
          out[0] == "(go/receipt): 0.579  NO_RELATION", out[0])
    check("and the line BELOW it says the named pair is not the evidence",
          any("NAMED PAIR IS NOT THE EVIDENCE" in ln for ln in out),
          out[1] if len(out) > 1 else "")
    check("naming which side and how", "reaches past `go`" in out[1]
          and "is part of `receipt`" in out[1], out[1])
    ok = lh.best_score(anchors("the cat"), anchors("a hat"), DECL,
                       "cat", "hat")
    check("a pair whose words ARE the evidence gets no banner",
          not any("NOT THE EVIDENCE" in ln
                  for ln in lh.report_pair(ok, "cat", "hat")),
          str(lh.report_pair(ok, "cat", "hat")))
    # The banner is graded: a declared anchor cut remains reconstructable,
    # unlike reach/substitution. The historical 380/1014 part-only count
    # predates the explicit pronunciation refusals; this contrast is exact.
    q = lh.best_score(anchors("dawn"), anchors("again"), DECL, "dawn", "again")
    r = lh.report_pair(q, "dawn", "again")
    check("an anchor cut alone is printed in the label and does NOT raise "
          "the banner — the rendering says less than the count, on purpose",
          not any("NOT THE EVIDENCE" in ln for ln in r)
          and "last 1 of 2 syllables" in r[-1]
          and not q.spans.exact, r[-1])


def test_a_hyphen_can_substitute_the_rhyme_word():
    print("\n12. SUBSTITUTED — the label names a string that was never read")
    # `Lexicon.transcribe` splits a token on its hyphens and looks each piece
    # up separately, so a compound whose pieces do not all read still yields
    # phones from the ones that do. Found by the G2P cell over the song
    # corpus; this is the same defect as `go/receipt` one level down, and the
    # first instrument that can SEE it is the span record.
    read, unread = lh.token_pieces(LEX, "hill-zide")
    check("token_pieces splits the compound and says which half read",
          read == ["hill"] and unread == ["zide"], f"{read} / {unread}")
    #
    # THE ANCHOR HALF IS A REFUSAL AS OF 2026-08-11 (cell AG), and this test
    # used to end with `line_readability` still saying READABLE. It was
    # written that way on purpose — cell AB's brief forbade moving a verdict —
    # and the decision was left open with its price attached. It is taken
    # here: the honest output when the harness cannot read the rhyme word is a
    # refusal, not a score against a different word (doctrine 79). The price
    # is in `quality/RESULTS_HYPHEN_REFUSAL.md`, measured on both populations.
    check("`unread_final_piece` is TRUE on `hill-zide`: the last piece is "
          "unread and an earlier one read",
          lh.unread_final_piece(LEX, "hill-zide") == (["hill"], ["zide"]),
          str(lh.unread_final_piece(LEX, "hill-zide")))
    check("and FALSE on `threshing-floor`, where the last piece IS the rhyme "
          "word — the report half, which is not refused",
          lh.unread_final_piece(LEX, "threshing-floor") == (None, None),
          str(lh.token_pieces(LEX, "threshing-floor")))
    a = anchors("Upon the zunny hill-zide")
    check("`line_anchors` now returns NO anchor for the line — the refusal is "
          "on the SHIPPED path, not only in the record, so `score` returns "
          "NO_ANCHOR to every caller and the two cannot drift apart",
          a == [], f"{len(a)} anchors")
    rec = lh.line_readability(LEX, "Upon the zunny hill-zide")
    check("`line_readability` says NOT readable, and names the cause `piece`",
          not rec["readable"] and rec["final_unreadable"]
          and rec["final_unreadable_cause"] == "piece",
          f"{rec['readable']} / {rec['final_unreadable_cause']}")
    check("the reason names the pieces both ways round and charges the "
          "LEXICON rather than the poet (doctrine 79)",
          "zide" in rec["reason"] and "hill" in rec["reason"]
          and "not the poet" in rec["reason"], rec["reason"])
    check("`zide` is NOT filed as an INTERIOR unreadable — it is part of the "
          "END word, and the two mean opposite things downstream "
          "(doctrine 28; the misfiling was 328 of 328 cases)",
          "zide" not in rec["interior_unreadable"]
          and rec["final_unread_pieces"] == ["zide"]
          and rec["interior_unreadable"] == ["zunny"],
          f"interior {rec['interior_unreadable']}, "
          f"final pieces {rec['final_unread_pieces']} — and `zunny` IS "
          f"interior and stays there, which is the separation working "
          f"rather than the category being emptied")
    #
    # AND THE `substituted` SPAN KIND IS STILL REACHABLE, which is the point
    # of checking it here: a doctrine whose demonstration has been optimised
    # away is a sentence nobody can check (doctrine 84). The REPORT half is
    # untouched by the refusal — the last piece IS the rhyme word — so the
    # label that names what was read still fires, on Shakespeare.
    check("`wilful-slow` still reads on its LAST piece and is still typed "
          "SUBSTITUTED — the report defect survives the anchor fix",
          lh.token_pieces(LEX, "wilful-slow") == (["slow"], ["wilful"])
          and lh.unread_final_piece(LEX, "wilful-slow") == (None, None),
          str(lh.token_pieces(LEX, "wilful-slow")))
    t = lh.line_readability(LEX, "Shall neigh no dull flesh in his wilful-slow")
    check("and that line stays READABLE, with the overstating label recorded "
          "separately from any refusal",
          t["readable"] and t["final_unread_pieces"] == ["wilful"]
          and t["final_unreadable_cause"] is None,
          f"{t['readable']} / {t['final_unread_pieces']}")
    lab = lh.span_label(lh.span_provenance(anchors(
        "Shall neigh no dull flesh in his wilful-slow")[0]))
    check("the label names the piece that was read and the piece that was not",
          "read as slow" in lab and "wilful not in the lexicon" in lab, lab)
    # AND IT IS IN THE SONNETS. Sonnet 51 L13 and sonnet 81 L10 are mandated,
    # judged, and both pass CORRECTLY on the last piece -- so the oracle could
    # never have caught this, which is doctrine 95's shape exactly.
    import battery
    sonnets = battery.parse_sonnets(battery.corpus_path("sonnets.txt"))
    tokens, mand = set(), []
    scheme = "ABABCDCDEFEFGG"
    for si, sn in enumerate(sonnets, 1):
        res = lh.check_scheme(LEX, sn, scheme, DECL)
        refl = {r["lines"] for r in res["refusals"]}
        for p in res["pair_scores"]:
            if lh.SPAN_SUBSTITUTED not in p["spans_kinds"]:
                continue
            for sp in (p["spans"]["a"], p["spans"]["b"]):
                for r in (sp or {"runs": []})["runs"]:
                    if r["unread"]:
                        tokens.add((si, r["word"]))
            i, j = p["lines"]
            if lh.same_scheme_class(scheme[i - 1], scheme[j - 1]) \
               and (i, j) not in refl:
                mand.append((si, p["lines"], p["endwords"], p["score"]))
    check("three sonnet tokens carry an unread hyphen piece",
          sorted(tokens) == [(28, "swart-complexion'd"), (51, "wilful-slow"),
                             (81, "o'er-read")], str(sorted(tokens)))
    check("2 pairs are MANDATED and JUDGED on one, and both score 1.0 — "
          "correct answers on a label that overstates, which is exactly why "
          "152 sonnets could never have caught this (doctrine 95's shape)",
          len(mand) == 2 and all(h[3] == 1.0 for h in mand), str(mand))
    check("the third is NOT an end word: sonnet 28 L11 ends on `night` and "
          "`swart-complexion'd` is reached by a MOSAIC span, so the "
          "substitution rides inside a span label rather than an end-word "
          "label — two defects of this cell's compounding",
          not any("swart" in w for _, _, ew, _ in mand for w in ew),
          "and it is not mandated with anything, so it costs no verdict")


def test_the_sweep_runs_and_reports_three_counts():
    print("\n13. adversary 7's instrument: quality/audit_spans.py")
    import battery
    import audit_spans
    r = audit_spans.sweep_battery(LEX, DECL, verbose=False)
    check("three counts, always (doctrine 79)",
          all(r[key] == ORACLE["current"][key]
              for key in ("mandated", "judged", "refused")),
          f"mandated {r['mandated']} judged {r['judged']} "
          f"refused {r['refused']}")
    # REPINNED 2026-08-11: 81 -> battery.EXPECTED['violations'] after cell BA's
    # coda-identity fix. Reading the oracle's own pin rather than a second
    # literal is the fix, not just the new digit -- this file held a stale
    # copy once already.
    check("violations match the oracle's own pin — the sweep reads the same "
          "oracle the battery does",
          r["violations"] == battery.EXPECTED["violations"],
          str(r["violations"]))
    check(f"{ATTRIBUTION['current']['claimed']} of {r['judged']} judged pairs name their evidence",
          r["claimed"] == ATTRIBUTION["current"]["claimed"],
          f"{r['claimed']} / {r['judged']}; the other "
          f"{r['judged'] - r['claimed']} name a pair that did not")
    # REPINNED 2026-08-23: ~~36 of 82~~ -> 7 of 35, and the RATE moved in a
    # direction worth stating (doctrine 17/79). `claimed` over all JUDGED
    # pairs is 632/1014 and is UNMOVED — the check above still passes — so
    # nothing about attribution changed. What changed is which pairs are
    # still violations: of the 47 that left when the door widened, 29 were
    # well-attributed and 18 were not, so the well-attributed ones left
    # FASTER than the rest and the surviving violations are more often
    # mis-attributed than before — 43.9% claimed then, 20.0% now.
    #
    # That is the expected direction rather than a surprise: a pair demoted
    # to CONSONANCE or ASSONANCE is an ordinary end-word comparison, which
    # is exactly the population that DOES name the words that produced its
    # number. Widening the door retires those first and leaves the mosaic
    # and reach cases standing.
    # REPINNED 2026-08-25 with the M-116 ladder step: ~~7 of 35~~ -> 2 of
    # 12, the same direction M-59's repin took and for the stated reason —
    # a pair demoted to an ordinary end-word comparison is the population
    # that DOES name its own words, so the door retires those first and
    # leaves the mosaic and reach cases standing.
    # REPINNED 2026-09-02 with the near-relation pricing (`MISSING.md`
    # M-138): ~~2 of 12~~ -> **4 of 14**, AND THE DIRECTION INVERTS, which
    # is the half worth reading. Every earlier repin on this line followed a
    # door WIDENING, which retires well-attributed pairs first and drives
    # the claimed share DOWN. This door TIGHTENED — ASSONANCE cut at 0.82 —
    # so it ADDS pairs, and it adds them from exactly the population the
    # widenings were retiring: sonnet 49 `pass`/`was` and sonnet 91
    # `costs`/`boast` are ordinary end-word assonance comparisons, so BOTH
    # name the words that produced their number. The share goes 16.7% ->
    # 28.6% and the mechanism is the same one read backwards, which is the
    # check confirming the argument rather than merely absorbing a number.
    # 2026-09-08: 632/1014 -> 605/967 and 4/14 -> 1/4. The47
    # new uncertainty refusals contain exactly27 previously claimed pairs.
    # The remaining exact violation is sonnet42's her/her; all three others
    # are reach/reach. Exact rows below prevent equal counts hiding a shift.
    check(f"{ATTRIBUTION['current']['violations_claimed']} of {r['violations']} violations name their evidence",
          r["violations_claimed"] == ATTRIBUTION["current"]["violations_claimed"],
          f"{r['violations_claimed']} / {r['violations']}")
    severe = sum(v for k, v in r["viol_kinds"].items()
                 if any(x in (lh.SPAN_REACH, lh.SPAN_SUBSTITUTED,
                              lh.SPAN_UNATTRIBUTED) for x in k))
    # REPINNED 2026-08-23: ~~9~~ -> ~~8~~, and 2026-08-25 -> 4 with the
    # M-116 door: the widened default retired reconstructable violations
    # faster than unreconstructable ones, so the residue this check keeps
    # visible is now a THIRD of the total rather than a quarter.
    check("the exact severe-violation population remains visible",
          severe == ATTRIBUTION["severe_violations"],
          f"{severe} / {r['violations']}; the remaining "
          f"{r['violations'] - r['violations_claimed'] - severe} are the "
          f"declared anchor cut, visible in the label")
    check("the partition is exhaustive over the judged pairs",
          sum(r["pair_kinds"].values()) == r["judged"],
          f"{sum(r['pair_kinds'].values())} == {r['judged']}")
    check("the full span-kind partition matches the measured oracle",
          [{"kinds": list(k), "n": v} for k, v in sorted(r["pair_kinds"].items())]
          == ATTRIBUTION["pair_kinds"])
    # Each row carries EVERY relation the violating pair stands in (the
    # N-relation model), so the oracle pins the relation SET as well.
    check("the exact violations retain their independent attribution witnesses",
          [{key: list(v[key]) if isinstance(v[key], tuple) else v[key]
            for key in ("sonnet", "lines", "endwords", "relations", "claim",
                        "kinds")}
           for v in r["violation_rows"]] == ATTRIBUTION["violation_rows"])
    check("ties match the measured oracle; 7 former ties are now refused",
          r["ties"] == ATTRIBUTION["current"]["ties"]
          and r["violation_ties"] == ATTRIBUTION["current"]["violation_ties"], str(r["ties"]))
    rec = audit_spans.sweep_record(LEX, DECL, verbose=False)
    check("the record sweep finds this project's own canonical bad report "
          "line and cannot reproduce it from the words it names",
          any(x["a"] == "go" and x["b"] == "receipt"
              and abs(x["total"] - 0.272) < 5e-4 for x in rec["disagrees"]),
          "recorded 0.579, measured 0.272 from `go` and `receipt`")
    # PINNED STRUCTURALLY, NOT BY COUNT. Sibling cells write markdown into
    # this repo while this file runs, so a pinned `refused == 5` fails on
    # somebody else's document rather than on a defect (doctrine 78: a
    # parallel round moves the corpus under every cell). What must hold is
    # the shape: refusals are named and never charged, and the three outcomes
    # partition the adjudicable rows with no remainder.
    check("and it REFUSES the rows whose number is a different quantity "
          "rather than calling them wrong (doctrine 79)",
          rec["refused"] and all("CHANNEL" in x["why"]
                                 for x in rec["refused"]),
          f"{len(rec['refused'])} refused, "
          f"{len(rec['reproduces'])} reproduce, "
          f"{len(rec['disagrees'])} disagree, of {rec['found']} adjudicable")
    check("the three outcomes partition the adjudicable rows",
          len(rec["refused"]) + len(rec["reproduces"])
          + len(rec["disagrees"]) == rec["found"])
    check("the sweep EXCLUDES its own report by name, and says so — an "
          "instrument that swept its own findings would report its output "
          "as fresh evidence and grow every time the prose was edited",
          all(r["file"] != audit_spans.SELF_REPORT
              for r in rec["reproduces"] + rec["refused"]
              + rec["disagrees"]),
          audit_spans.SELF_REPORT)


def _raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


#: The three Welsh refrain pointers quoted below are VERBATIM lines of
#: `corpus/song/cym_song_mynyddog.txt`, and the count beside them is what a
#: line-final scan of the staged Welsh returns. They are re-derived from the
#: file rather than trusted, because a witness that stops reproducing turns
#: every check under it into a pass over an empty population (doctrine 20).
_CYM_SONG = os.path.join(HERE, "..", "corpus", "song",
                         "cym_song_mynyddog.txt")
_CYM_WITNESSES = (MYNYDDOG_672,
                  MYNYDDOG_299,
                  MYNYDDOG_935)
_CYM_EXPECTED = 33


def _cym_line_final_stubs():
    """-> every line of the staged Welsh that ends in a declared pointer."""
    out = []
    with open(_CYM_SONG, encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            t = ln.strip()
            if not t or t[0] in "#[" or t.startswith("---"):
                continue
            if lh.is_chorus_stub(t, language="cym"):
                out.append(t)
    return out


def test_the_welsh_pointer_is_read_as_welsh():
    print("\n8b. BACKLOG 2.4 — Welsh prints `&c.`, and it is not English")
    # 1. THE WITNESS IS REAL. This is the check that refuses if the corpus
    #    moves out from under everything below it.
    found = _cym_line_final_stubs()
    check("the staged Welsh really carries line-final pointers, and the "
          "quoted witnesses are really in it",
          len(found) == _CYM_EXPECTED
          and all(w in found for w in _CYM_WITNESSES),
          "%d line-final pointers in cym_song_mynyddog.txt; missing "
          "witnesses: %s" % (len(found),
                             [w for w in _CYM_WITNESSES if w not in found]
                             or "none"))
    # 2. THE ENTRY'S OWN PREMISE, MEASURED AND FALSIFIED. BACKLOG 2.4 expected
    #    a Welsh WORD for `et cetera`. The corpus has none of the three, so the
    #    remaining work was never a fourth pattern.
    txt = open(_CYM_SONG, encoding="utf-8", errors="replace").read()
    absent = [w for w in ("ac ati", "ac yn y blaen", "a.y.y.b")
              if re.search(re.escape(w) + r"[\s.,;:\"\']*$",
                           txt, re.I | re.M)]
    check("the Welsh WORDS the entry expected occur ZERO times line-final — "
          "so the fix is a second attestation, not a fourth pattern",
          not absent, "found line-final: %s" % (absent or "none"))
    # 3. THE FIX. Named as Welsh, a Welsh pointer answers as Welsh.
    for w in _CYM_WITNESSES:
        check("cym: %r -> cym" % w[:34],
              lh.chorus_stub_match(w, language="cym")
              == ("cym", "&c. / etc. (et cetera)"),
              str(lh.chorus_stub_match(w, language="cym")))
    # 4. AND THE FAILURE IT REPLACES, stated as the thing that must NOT come
    #    back: a caller who knows the line is Welsh used to be told there is no
    #    pointer at all, which is how 33 pointers reach rhyme extraction as
    #    sung text.
    check("...and a declared Welsh line is never answered `not a stub`",
          all(lh.is_chorus_stub(w, language="cym") for w in _CYM_WITNESSES))
    # 5. THE UNDECLARED CALL REFUSES TO PICK. `&c.` is attested in two
    #    traditions, so the line alone cannot say which printed it.
    for w in _CYM_WITNESSES[:1] + (HANBY_30,):
        got = lh.chorus_stub_match(w)
        check("undeclared, a SHARED form answers `cannot tell` and still "
              "answers `stub`: %r" % w[:30],
              got is not None and got[0] is None
              and got[1] == "&c. / etc. (et cetera)", str(got))
    check("...while a form attested in ONE tradition still names it "
          "undeclared, so this is a refusal and not a blanket None",
          lh.chorus_stub_match(UUDEMPIA_187) == (
              "fin", "j. n. e. (ja niin edelleen)")
          and lh.chorus_stub_match("dan lain-lain d. s. b.") == (
              "msa", "d. s. b. (dan sebagainya)"))
    check("`chorus_stub_languages` reports the attestation set, and `()` for "
          "a line that carries no pointer",
          lh.chorus_stub_languages(MYNYDDOG_672) == ("eng", "cym")
          and lh.chorus_stub_languages(UUDEMPIA_187) == ("fin",)
          and lh.chorus_stub_languages(ADDISON_9)
          == ())
    # 6. THE OTHER DIRECTION, and it is the one the set was worth building
    #    for. These five lines end in `etc.` and are NOT refrain pointers —
    #    they are truncated source citations in editorial Finnish prose.
    fin_false = (
        LAULUKIRJA_2639,
        LAULUKIRJA_2832,
        LAULUKIRJA_2928,
        LAULUKIRJA_2984,
        LAULUKIRJA_3059)
    for line in fin_false:
        check("a Finnish citation truncation is NOT a Finnish pointer: %r"
              % line[:40],
              not lh.is_chorus_stub(line, language="fin"))
    check("...and they DO match undeclared, which is why the language has to "
          "be supplied rather than inferred",
          all(lh.is_chorus_stub(l) for l in fin_false))
    # 7. THE DISCRIMINATOR THAT DOES NOT WORK, kept because it was tried and
    #    refuted (doctrine 17). `... "quoted," &c.` looks like the shape that
    #    separates citation from pointer. It does not: three Welsh and two
    #    English lines with exactly that shape are genuine pointers. No
    #    punctuation rule was shipped, and this check exists so nobody ships
    #    one without re-refuting it.
    quoted = re.compile(r'[\"”][^\"”]*[\"”]\s*,?\s*(?:&c\.?|etc\.?)$', re.I)
    check("the `\"quoted,\" &c.` shape does NOT separate citations from "
          "pointers — 5 real pointers share it, so no heuristic replaces the "
          "coordinate",
          bool(quoted.search(MYNYDDOG_935))
          and lh.is_chorus_stub(MYNYDDOG_935, language="cym")
          and bool(quoted.search(GALL_189))
          and lh.is_chorus_stub(GALL_189, language="eng"),
          "cym_song_mynyddog.txt:935,947,960 and "
          "eng_british_richard_lovelace.txt:1273, "
          "eng_celtic_msm_richard_gall.txt:189")


def test_the_refrain_stub_is_not_english():
    print("\n8. BACKLOG 2.4 — the refrain pointer's LANGUAGE is a coordinate")
    eng = (HANBY_30,
           "Then come, weel speed my pleughman lad, &c",
           "Farewell to the shore, etc.")
    for line in eng:
        # ASKED WITH THE LANGUAGE. Until 2026-08-21 the undeclared call
        # answered `("eng", ...)` for every `&c.` in the corpus including the
        # 33 Welsh ones, and this assertion passed on the guess.
        check(f"eng still recognised: {line[:32]!r}",
              lh.chorus_stub_match(line, language="eng")
              == ("eng", "&c. / etc. (et cetera)"))
    # Every `j. n. e.` line in corpus/song/fin_*.txt, verbatim.
    fin = (KANTELETAR_7328,
           KANTELETAR_7956,
           KANTELETAR_8114,
           KANTELETAR_8123,
           KANTELETAR_8132,
           KANTELETAR_8141,
           KANTELETAR_26503,
           UUDEMPIA_187)
    for line in fin:
        got = lh.chorus_stub_match(line)
        check(f"fin: {line[:36]!r}",
              got is not None and got[0] == "fin", str(got))
    check("msa `d. s. b.` is recognised where it occurs",
          lh.chorus_stub_match("dan lain-lain d. s. b.") == (
              "msa", "d. s. b. (dan sebagainya)"),
          "MEASURED 2026-08-11: corpus/song/msa_skeat_pantun.txt contains "
          "ZERO instances; M-4 records 108 in the larger SOURCE population")
    check("Malay compact spelling is the same declared pointer",
          lh.chorus_stub_match("dan lain-lain d.s.b.", language="msa")
          == ("msa", "d. s. b. (dan sebagainya)"))
    for line in (HANBY_54,
                 "And I'll never see my darling any more,",
                 ADDISON_9,
                 "she said j. n. e. and then walked out",
                 "a fine etcetera of small complaints"):
        check(f"a real line is NOT a stub: {line[:32]!r}",
              not lh.is_chorus_stub(line))
    check("the language is a COORDINATE, not a guess (doctrine 45)",
          lh.chorus_stub_match(UUDEMPIA_187, language="eng")
          is None
          and lh.chorus_stub_match(UUDEMPIA_187,
                                   language="fin") is not None,
          "asking for English does not silently answer with Finnish")
    test_the_welsh_pointer_is_read_as_welsh()
    check("is_chorus_stub keeps its one-argument boolean contract",
          lh.is_chorus_stub(HANBY_30) is True
          and lh.is_chorus_stub(ADDISON_9) is False)
    check("CHORUS_STUB is still a compiled pattern matching any convention",
          bool(lh.CHORUS_STUB.search(HANBY_30))
          and bool(lh.CHORUS_STUB.search("Härkä ei juo vettä j. n. e.")))


def test_the_brief_does_not_print_one_finding_six_times():
    print("\n9. BACKLOG 1.5 — dedupe findings before printing")

    class F:
        def __init__(self, code, msg):
            self.code, self.msg = code, msg

        def __str__(self):
            return f"[NOTE] {self.code}: {self.msg}"

    # A slop-floor Finding carries one `locations` entry per PAIR it was found
    # on, and the brief fans it out once per entry -- so a line standing in six
    # shared-suffix pairs printed the identical paragraph six times. Measured
    # against HEAD's quality/revise.py on seven `-ing` rhymes: L1 6, L2 5,
    # L3 4, L4 3, L5 2, L6 1, all identical within a line.
    one = F("SHARED_SUFFIX", "21 pair(s) rhyme only on a shared ending")
    findings = [one] * 6 + [F("CLICHE_PAIR", "fire/desire")]
    out = lh.dedupe_findings(findings)
    check("six identical findings collapse to one", len(out) == 2,
          f"{len(findings)} in, {len(out)} out")
    check("the finding that was NOT repeated survives — it is the one a "
          "writer needs and it was being buried",
          [f.code for f in out] == ["SHARED_SUFFIX", "CLICHE_PAIR"],
          str([f.code for f in out]))
    # keyed on rendered text, not identity: two DIFFERENT findings of the same
    # code must both show, or the dedupe becomes its own information loss.
    two = [F("SHARED_SUFFIX", "-ing"), F("SHARED_SUFFIX", "-ly")]
    check("two different findings of the same code both survive",
          len(lh.dedupe_findings(two)) == 2)
    check("distinct objects with identical text still collapse",
          len(lh.dedupe_findings(
              [F("X", "same"), F("X", "same")])) == 1,
          "the fan-out reuses one object, but a rebuilt equal one is just as "
          "much a duplicate to a reader")
    check("order is preserved and an empty list is safe",
          lh.dedupe_findings([]) == []
          and [f.code for f in lh.dedupe_findings(
              [F("B", "1"), F("A", "2"), F("B", "1")])] == ["B", "A"])


# The complete pre-sharding runner inventory, in its original order.
_SECTIONS = (
    test_the_original_bad_report_line,
    test_every_syllable_knows_its_word,
    test_search_size_is_recorded,
    test_a_tie_at_the_maximum_is_reported,
    test_provenance_is_absent_rather_than_invented,
    test_the_consumers_print_it,
    test_the_oracle_does_not_move,
    test_the_spans_cannot_be_separated_from_the_number,
    test_the_report_line_checks_its_own_claim,
    test_a_hyphen_can_substitute_the_rhyme_word,
    test_the_sweep_runs_and_reports_three_counts,
    test_the_refrain_stub_is_not_english,
    test_the_brief_does_not_print_one_finding_six_times,
)


if __name__ == "__main__":
    from quality.shard import run_sections
    sys.exit(run_sections(_SECTIONS, "TEST_SPANS_SHARD", FAILURES,
                          footer='all span-provenance regressions pass'))
