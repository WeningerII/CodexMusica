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
8. (deleted 2026-12-07 with the owner's ruling that no check reads one
   artist's or one work's text: it pinned one work's oracle)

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
   naming a string the harness never read: a compound anchored on its read
   piece. Found by the G2P cell over the song corpus, folded in here because
   it is `go/receipt` one level down. Its compounds and lines are BUILT from
   drawn words and lines (7 Dec 2026).
13. the sweep itself: `quality/audit_spans.py`, adversary 7's instrument, on
   this project's own records (its sweep of one work's battery was deleted
   on 7 Dec 2026 with the owner's ruling).

and, separately (BACKLOG 2.4), that the refrain pointer's language is a
declared coordinate (its Welsh, Finnish and Malay checks were deleted on
7 Dec 2026 by the owner's ruling that the non-English tests go).
"""

import re
import os
import dataclasses
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import lyric_harness as lh  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402

#: DRAWN, NOT CHOSEN (the owner's rulings of 7 Dec 2026). The lines the tie,
#: pointer, mosaic (§6) and hyphen (§12) checks read are drawn by seed from
#: the staged English collection (`quality/corpus_lines.py`); a printed
#: pointer (`&c.`, `etc.`), a mosaic line and a hyphen compound are BUILT
#: from drawn lines and words by this file's own rules. The checks of the
#: Welsh, Finnish and Malay pointers were deleted the same day, by the
#: owner's ruling that the non-English tests go, and so were the checks that
#: read one artist's text, by his ruling that no check does. Other typed
#: text in this file is not yet converted. The run prints its seed.
_PLAIN = re.compile(r"[A-Za-z][A-Za-z ,.;:!?']*")
_POINTER_END = re.compile(r"(?:&c\.?|\betc\.?)\W*$", re.I)


def _plain(line):
    """A drawn line a pointer can be built from: plain letters, no pointer
    of its own, four to twelve words."""
    return (bool(_PLAIN.fullmatch(line)) and not _POINTER_END.search(line)
            and 4 <= len(line.split()) <= 12)


def _words(line):
    return re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)*", line)


#: Five plain English lines, drawn.
PLAIN_LINES = CL.lines(5, "test_spans/plain", where=_plain)
#: Four plain lines every word of which the dictionary reads: what §6
#: builds its mosaic lines from (`MOSAIC_PAIR`, below `LEX`, is the pair of
#: words it builds them on).
MOSAIC_LINES = CL.lines(4, "test_spans/mosaic-lines",
                        where=lambda l: _plain(l) and CL.readable(l))


#: §12's words: two line-end words the dictionary reads, then two drawn
#: non-words.
HYPHEN_WORDS = tuple(d["word"] for d in CL.draw_words(
    2, "test_spans/hyphen-words",
    where=lambda w: w.isalpha() and w.islower() and len(w) > 2
    and w in CL.cmudict())) + (CL.nonword("test_spans/hyphen-piece"),
                               CL.nonword("test_spans/hyphen-inner"))


def _hyphen_lines():
    """-> §12's two lines, BUILT from two drawn lines every word of which
    the dictionary reads: the first with its second word written as the
    inner non-word and its last word as `read-unread`; the second with its
    last word written as `unread-read`."""
    read, _read2, unread, inner = HYPHEN_WORDS
    la, lb = CL.lines(2, "test_spans/hyphen-lines",
                      where=lambda l: _plain(l) and CL.readable(l))
    wa, wb = _words(la), _words(lb)
    wa[1], wa[-1] = inner, f"{read}-{unread}"
    wb[-1] = f"{unread}-{read}"
    return " ".join(wa), " ".join(wb)


HYPHEN_LINES = _hyphen_lines()


def _mosaic_line(line, word):
    """-> the first four words of `line`, then `word`, then `it`."""
    return " ".join(_words(line)[:4] + [word, "it"])


print(f"seed {CL.seed()} ({CL.SEED_ENV} to draw others)")

LEX = lh.Lexicon()
DECL = lh.Declaration()


def _stressed_last(word):
    """True when every reading of `word` has two syllables or more and its
    last syllable carries the primary stress: a word that is never read as
    an unstressed function word, so the two words before a shared `it` can
    carry the line's end."""
    readings = LEX.pronunciation_variants(word) if word.isalpha() else []
    for phones in readings:
        vowels = [p for p in phones if p[-1].isdigit()]
        if len(vowels) < 2 or not vowels[-1].endswith("1"):
            return False
    return bool(readings)


#: Two line-end words of the collection that rhyme by the dictionary, each
#: `_stressed_last`.
MOSAIC_PAIR = CL.draw_word_pairs(1, "test_spans/mosaic-pair",
                                 relation="rhyme", where=_stressed_last)[0]
FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def anchors(text, promote=False):
    return lh.line_anchors(LEX, text, promote=promote)[0]


def drawn_line_ending(word):
    """A drawn line that ends on `word`: the first three words of a drawn
    line every word of which the dictionary reads, then `word`."""
    return " ".join(_words(MOSAIC_LINES[0])[:3] + [word])


# ---------------------------------------------------------------------------

def test_the_original_bad_report_line():
    # STUCK (Don Norman, #1085): this section reads the typed report pair
    # "I don't get to go" / "how they read the address like a receipt".
    # Its checks pin the comparator's own output (the total, the search size,
    # the printed label), so a drawn pair cannot state an expected answer
    # without the code under test. Kept as written until the owner rules.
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
    for ancs in (anchors(MOSAIC_LINES[0]), anchors(MOSAIC_LINES[1]),
                 anchors(MOSAIC_LINES[2])):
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
    # DRAWN (#1085): a two-syllable word the collection ends lines on. The
    # expected count is the dictionary's (`CL.syllables`), not the anchor's.
    two = CL.draw_words(1, "test_spans/two-syllables",
                        where=lambda w: w.isalpha() and CL.syllables(w) == 2
                        )[0]["word"]
    a = anchors(drawn_line_ending(two))[0]
    tagged = [s for s in a if s["word"] == two]
    check("a word's own syllable count is recorded, not the span's",
          bool(tagged) and all(s["word_syllables"] == CL.syllables(two)
                               for s in tagged),
          f"{two}: {[(s['word'], s['syl_in_word'], s['word_syllables']) for s in a]}")
    # the promoted variant is a COPY of the last syllable and must keep its tag
    prom = anchors(MOSAIC_LINES[0], promote=True)
    check("the metrically-promoted variant keeps its word tag",
          all("widx" in s for a in prom for s in a),
          f"{len(prom)} candidates with promotion on")


def test_search_size_is_recorded():
    # STUCK (Don Norman, #1085): this section reads the typed report pair
    # "I don't get to go" / "how they read the address like a receipt".
    # Its checks pin the comparator's own output (the total, the search size,
    # the printed label), so a drawn pair cannot state an expected answer
    # without the code under test. Kept as written until the owner rules.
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
    # DELETED 2026-12-07, with the owner's ruling that no check reads one
    # artist's or one work's text: the check that read the crossover of one
    # work's bucket in `search_null`, a key that tool no longer keeps.


def _recount(aa, bb, wa, wb):
    """-> (search size, how many span pairs reach the maximum): this file's
    own count over every pair of the two lines' anchors, scored one pair at
    a time, so `best_score`'s bookkeeping is checked against a count it did
    not make."""
    totals = [lh.score(x, y, DECL, wa, wb)["total"]
              for x in (aa or [[]]) for y in (bb or [[]])]
    return len(totals), totals.count(max(totals))


def _tie_pairs():
    """-> (a pair the recount finds tied, a pair it finds won by one span):
    neighbouring drawn lines, passed over in their drawn order until one of
    each is found. Chosen by the recount, never by `best_score`."""
    tied = single = None
    for run in CL.runs(40, 2, "test_spans/tie", where=lambda r: all(
            _plain(l) and CL.readable(l) for l in r)):
        a, b = run["lines"]
        k, n = _recount(anchors(a), anchors(b), _words(a)[-1].lower(),
                        _words(b)[-1].lower())
        if n > 1 and tied is None:
            tied = (a, b)
        elif n == 1 and single is None:
            single = (a, b)
        if tied and single:
            return tied, single
    raise AssertionError("no tied pair among 40 drawn neighbouring pairs")


def test_a_tie_at_the_maximum_is_reported():
    print("\n4. a tie means the named span is ONE of several")
    # A DRAWN tie, found by this file's own recount over every span pair.
    # `best_score` keeps the FIRST maximum, and a report that named it
    # without saying it had a twin would be doctrine 45's defect one level
    # down.
    (a, b), (c, d) = _tie_pairs()
    wa, wb = _words(a)[-1].lower(), _words(b)[-1].lower()
    aa, bb = anchors(a), anchors(b)
    k, n = _recount(aa, bb, wa, wb)
    s = lh.best_score(aa, bb, DECL, wa, wb)
    sp = s["spans"]
    check("a drawn pair with two or more spans at the maximum reports the "
          "tie the recount finds",
          sp["search_k"] == k and sp["tied_at_max"] == n and n > 1,
          f"{sp['tied_at_max']} tied of k={sp['search_k']}; recount {n} of {k}")
    check("and the printed note says so",
          "tied at the max" in lh.spans_note(s), lh.spans_note(s))
    # a clean win must NOT claim a tie
    wc, wd = _words(c)[-1].lower(), _words(d)[-1].lower()
    s2 = lh.best_score(anchors(c), anchors(d), DECL, wc, wd)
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
    # DRAWN (#1085): any word the dictionary reads; the claim does not depend
    # on which word, only that no tag is invented.
    untagged = CL.draw_words(1, "test_spans/untagged",
                             where=lambda w: w.isalpha()
                             and w in CL.cmudict())[0]["word"]
    raw = lh.anchor(lh.syllabify(LEX.transcribe(untagged)[0]))
    s = lh.best_score([raw], [raw], DECL, untagged, untagged)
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
    # BUILT SINCE 2026-12-07 from drawn lines (the owner's rulings that day:
    # no typed line, and no check built on one artist's text). L2 and L4
    # each take a drawn line's first four words, then one word of a drawn
    # rhyming pair (`CL.draw_word_pairs`, each word stressed on its last
    # syllable in every reading), then `it`. So the two end words
    # are the same pronoun, a REPEAT, and the span that scores is the two
    # words before it: a mosaic rhyme carrying a verdict about a pronoun,
    # the shape that was reported for the life of the project as `it/it
    # REPEAT`. L1 and L3 are drawn lines as they stand.
    w1, w2 = MOSAIC_PAIR
    lines = [MOSAIC_LINES[0], _mosaic_line(MOSAIC_LINES[1], w1),
             MOSAIC_LINES[2], _mosaic_line(MOSAIC_LINES[3], w2)]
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
          and p24["spans"]["a"]["words"] == [w1, "it"]
          and p24["spans"]["b"]["words"] == [w2, "it"],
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
    # A CHAIN, BUILT THE SAME WAY (2026-12-07). The witness here was a
    # chain in one artist's poem, re-measured each time the comparator
    # moved; it went with the owner's ruling. The two built lines now stand
    # next to each other after a drawn line, so they chain, and the chain's
    # mean rests on a multi-word span on both sides behind end words that
    # are one pronoun.
    chained = [MOSAIC_LINES[0], _mosaic_line(MOSAIC_LINES[1], w1),
               _mosaic_line(MOSAIC_LINES[3], w2)]
    got = [m for c in lh.infer_chains(LEX, chained, DECL)
           for m in c["mosaic_pairs"]]
    check("...and on a real chain it names the mosaic pairs behind the mean",
          any(f"{w1} it" in m["note"] and f"{w2} it" in m["note"]
              and "MOSAIC (both sides)" in m["note"]
              for m in got),
          str([m["note"] for m in got][:1]))


# §7 (`test_the_oracle_does_not_move`) was DELETED 2026-12-07 by the
# owner's ruling that no check reads one artist's or one work's text: it
# pinned the counts, coordinates and mosaic share of one work's battery.


def test_the_spans_cannot_be_separated_from_the_number():
    # STUCK (Don Norman, #1085): this section reads the typed report pair
    # "I don't get to go" / "how they read the address like a receipt".
    # Its checks pin the comparator's own output (the total, the search size,
    # the printed label), so a drawn pair cannot state an expected answer
    # without the code under test. Kept as written until the owner rules.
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
    # STUCK (Don Norman, #1085): this section reads the typed report pair
    # "I don't get to go" / "how they read the address like a receipt".
    # Its checks pin the comparator's own output (the total, the search size,
    # the printed label), so a drawn pair cannot state an expected answer
    # without the code under test. Kept as written until the owner rules.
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
    #
    # BUILT SINCE 2026-12-07 (the owner's rulings that day: no typed line,
    # and no check built on one artist's text). Each compound joins, with a
    # hyphen, a line-end word of the collection that the dictionary reads
    # (`CL.draw_words`) and a drawn non-word (`CL.nonword`). Each line is a
    # drawn line whose every word reads, with its last word replaced by a
    # compound and, where the check needs an unread word inside the line,
    # its second word replaced by a second non-word.
    read, read2, unread, inner = HYPHEN_WORDS
    line_a, line_b = HYPHEN_LINES
    got = lh.token_pieces(LEX, f"{read}-{unread}")
    check("token_pieces splits the compound and says which half read",
          got == ([read], [unread]), f"{got}")
    #
    # THE ANCHOR HALF IS A REFUSAL AS OF 2026-08-11 (cell AG), and this test
    # used to end with `line_readability` still saying READABLE. It was
    # written that way on purpose — cell AB's brief forbade moving a verdict —
    # and the decision was left open with its price attached. It is taken
    # here: the honest output when the harness cannot read the rhyme word is a
    # refusal, not a score against a different word (doctrine 79). The price
    # is in `quality/RESULTS_HYPHEN_REFUSAL.md`, measured on both populations.
    check("`unread_final_piece` is TRUE on a read piece then an unread one: "
          "the last piece is unread and an earlier one read",
          lh.unread_final_piece(LEX, f"{read}-{unread}") == ([read], [unread]),
          str(lh.unread_final_piece(LEX, f"{read}-{unread}")))
    check("and FALSE on two read pieces, where the last piece IS the rhyme "
          "word — the report half, which is not refused",
          lh.unread_final_piece(LEX, f"{read}-{read2}") == (None, None),
          str(lh.token_pieces(LEX, f"{read}-{read2}")))
    a = anchors(line_a)
    check("`line_anchors` now returns NO anchor for the line — the refusal is "
          "on the SHIPPED path, not only in the record, so `score` returns "
          "NO_ANCHOR to every caller and the two cannot drift apart",
          a == [], f"{len(a)} anchors on {line_a!r}")
    rec = lh.line_readability(LEX, line_a)
    check("`line_readability` says NOT readable, and names the cause `piece`",
          not rec["readable"] and rec["final_unreadable"]
          and rec["final_unreadable_cause"] == "piece",
          f"{rec['readable']} / {rec['final_unreadable_cause']}")
    check("the reason names the pieces both ways round and charges the "
          "LEXICON rather than the poet (doctrine 79)",
          unread in rec["reason"] and read in rec["reason"]
          and "not the poet" in rec["reason"], rec["reason"])
    check("the unread piece is NOT filed as an INTERIOR unreadable — it is "
          "part of the END word, and the two mean opposite things downstream "
          "(doctrine 28; the misfiling was 328 of 328 cases)",
          unread not in rec["interior_unreadable"]
          and rec["final_unread_pieces"] == [unread]
          and rec["interior_unreadable"] == [inner],
          f"interior {rec['interior_unreadable']}, "
          f"final pieces {rec['final_unread_pieces']} — and the inner "
          f"non-word IS interior and stays there, which is the separation "
          f"working rather than the category being emptied")
    #
    # AND THE `substituted` SPAN KIND IS STILL REACHABLE, which is the point
    # of checking it here: a doctrine whose demonstration has been optimised
    # away is a sentence nobody can check (doctrine 84). The REPORT half is
    # untouched by the refusal — the last piece IS the rhyme word — so the
    # label that names what was read still fires.
    check("an unread piece then a read one still reads on its LAST piece and "
          "is still typed SUBSTITUTED — the report defect survives the "
          "anchor fix",
          lh.token_pieces(LEX, f"{unread}-{read}") == ([read], [unread])
          and lh.unread_final_piece(LEX, f"{unread}-{read}") == (None, None),
          str(lh.token_pieces(LEX, f"{unread}-{read}")))
    t = lh.line_readability(LEX, line_b)
    check("and that line stays READABLE, with the overstating label recorded "
          "separately from any refusal",
          t["readable"] and t["final_unread_pieces"] == [unread]
          and t["final_unreadable_cause"] is None,
          f"{t['readable']} / {t['final_unread_pieces']}")
    lab = lh.span_label(lh.span_provenance(anchors(line_b)[0]))
    check("the label names the piece that was read and the piece that was not",
          f"read as {read}" in lab and f"{unread} not in the lexicon" in lab,
          lab)
    # DELETED 2026-12-07 by the owner's ruling that no check reads one
    # artist's or one work's text: three checks that counted the tokens of
    # that one file carrying an unread hyphen piece, and the pairs of them
    # its letter scheme mandated.


def test_the_sweep_runs_and_reports_three_counts():
    print("\n13. adversary 7's instrument: quality/audit_spans.py")
    # The sweep of one work's battery and its nine checks were DELETED
    # 2026-12-07 by the owner's ruling that no check reads one artist's or
    # one work's text. The record sweep stays: it reads this project's own
    # reports, not a work.
    import audit_spans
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


def _pointer(line, mark):
    """-> a printed pointer: a drawn line's first three words, then `mark`."""
    return " ".join(_words(line)[:3]) + mark


GLOSS = "&c. / etc. (et cetera)"


def test_the_refrain_stub_is_not_english():
    print("\n8. BACKLOG 2.4 — the refrain pointer's LANGUAGE is a coordinate")
    # Each pointer is BUILT from a drawn line: its first words, then the
    # printing's mark, with and without its full stop, and as `etc.`; and
    # twice with what an editor may print after it, which is still a
    # pointer: a footnote mark, and a drawn word in brackets.
    gloss = _words(PLAIN_LINES[3])[-1]
    eng = (_pointer(PLAIN_LINES[0], ", &c."),
           _pointer(PLAIN_LINES[1], ", &c"),
           _pointer(PLAIN_LINES[2], ", etc."),
           _pointer(PLAIN_LINES[1], ", &c. [41]"),
           _pointer(PLAIN_LINES[2], f", etc. ({gloss})"))
    for i, line in enumerate(eng, 1):
        # ASKED WITH THE LANGUAGE. Until 2026-08-21 the undeclared call
        # answered `("eng", ...)` for every `&c.` in the corpus including the
        # 33 Welsh ones, and this assertion passed on the guess.
        check(f"eng still recognised: built pointer {i} of {len(eng)}",
              lh.chorus_stub_match(line, language="eng") == ("eng", GLOSS),
              line)
    # THE UNDECLARED CALL REFUSES TO PICK. `&c.` is attested in more than
    # one printing, so the line alone cannot say which printed it.
    got = lh.chorus_stub_match(eng[0])
    check("undeclared, a SHARED form answers `cannot tell` and still answers "
          "`stub`", got is not None and got[0] is None and got[1] == GLOSS,
          str(got))
    check("`chorus_stub_languages` reports the attestation set, and `()` for "
          "a line that carries no pointer",
          lh.chorus_stub_languages(eng[0]) == ("eng", "cym")
          and lh.chorus_stub_languages(PLAIN_LINES[3]) == ())
    # A drawn line with no pointer of its own; the same line with `&c.`
    # standing inside it rather than at its end; and the line with a word
    # that only begins with the letters of `etc` at its end.
    ws = PLAIN_LINES[4].split()
    for label, line in (("a drawn line", PLAIN_LINES[3]),
                        ("a drawn line with &c. inside it",
                         " ".join(ws[:2] + ["&c."] + ws[2:])),
                        ("a drawn line ending on a longer etc- word",
                         PLAIN_LINES[4].rstrip(".,;:!?") + " etcetera")):
        check(f"not a stub: {label}", not lh.is_chorus_stub(line), line)
    check("the language is a COORDINATE, not a guess (doctrine 45)",
          lh.chorus_stub_match(eng[0], language="fin") is None
          and lh.chorus_stub_match(eng[0], language="eng") is not None,
          "asking for another printing does not answer with English")
    # THE DISCRIMINATOR THAT DOES NOT WORK, kept because it was tried and
    # refuted (doctrine 17). `... "quoted," &c.` looks like the shape that
    # separates a citation from a pointer. It does not: real pointers have
    # it. Built from a drawn line: its first word, then its next two words
    # in quotes, then the pointer.
    w = _words(PLAIN_LINES[0])
    quoted_line = f'{w[0]} "{w[1]} {w[2]}," &c.'
    quoted = re.compile(r'[\"”][^\"”]*[\"”]\s*,?\s*(?:&c\.?|etc\.?)$', re.I)
    check("the `\"quoted,\" &c.` shape does NOT separate citations from "
          "pointers: a pointer has it too, so no heuristic replaces the "
          "coordinate",
          bool(quoted.search(quoted_line))
          and lh.is_chorus_stub(quoted_line, language="eng"), quoted_line)
    check("is_chorus_stub keeps its one-argument boolean contract",
          lh.is_chorus_stub(eng[0]) is True
          and lh.is_chorus_stub(PLAIN_LINES[3]) is False)
    check("CHORUS_STUB is still a compiled pattern matching the convention",
          bool(lh.CHORUS_STUB.search(eng[0])))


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
    # DRAWN (#1085): the label is any rhyme pair the collection holds.
    fire = CL.draw_word_pairs(1, "test_spans/brief-pair", relation="rhyme")[0]
    findings = [one] * 6 + [F("CLICHE_PAIR", f"{fire[0]}/{fire[1]}")]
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
