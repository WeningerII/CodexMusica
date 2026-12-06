#!/usr/bin/env python3
"""theta_nucleus: what 0.600 costs, and why the SHAPE was the real question.

    python3 quality/test_nucleus.py

BACKLOG 1.3 asked for one of two things: a change with a held-out price, or a
written declaration that 0.600 is chosen and what it costs. This file is the
second, made mechanical — doctrine 48: a principle that lives only in prose
gets followed exactly as often as someone remembers it.

THE COIN FLIP, STILL FLIPPING
-----------------------------
A stressed AY against a stressed AH before one coda is typed RHYME at a nucleus
similarity of 0.603 against a hand-set threshold of 0.600. A stressed EH and a
stressed IY "agree" on the nucleus at 0.758. Those are not
anecdotes: the vowel space was 15 symbols and 105 unordered non-identical pairs (37 and
666 since the sound inventory, M-322), so `theta_nucleus = 0.60` has an
exhaustive reading — it is a LIST (40 pairs then, 260 now), printed below.

WHY IT IS NOT SIMPLY RAISED
---------------------------
The recorded reason was that tightening is a worse trade than the coda fix was.
Measured, the reason is sharper and it is a finding about the METRIC rather
than the threshold. `theta_coda` could be priced against Shakespeare because
what 0.60 -> 0.80 cost there is S~Z x8 (`glass`/`was`, `muse`/`use`) and D~RD
x2 — the voicing of a final obstruent, which English did not change between
1609 and General American.

AMENDED 2026-08-11: the D~RD contrast above is weaker than stated, and this
file's CONCLUSION survives unchanged. Cell BA's own measurement
(quality/RESULTS_CODA_SHAPE.md, and quality/redteam_band.py section 9) found
D~RD is n=4 not n=2, and it is not obstruent voicing at all — it is an R
present on one side and absent on the other (herd/beard, word/afford),
nucleus differing 4 of 4. Counting the same shape (RT~T, RTH~TH, 0~R, DZ~RDZ,
RTS~TS) the coda's mandated evidence is 17 RHOTIC observations against 9
obstruent-voicing ones, so the coda is NOT free of the dialect problem the
nucleus has -- half its own evidence is dialect too. The conclusion this file
draws (the nucleus still cannot be priced on this corpus) does not depend on
the coda being clean, only on the nucleus's OWN 28/6/1 partition below, which
this amendment does not touch.

The NUCLEUS is the channel four centuries of sound
change live in. Of the 31 mandated pairs a 0.60 -> 0.70 tightening would newly
refuse, the offending syllable pairs partition with NO remainder into:

    28  a stressed vowel difference  gone/alone, tongue/song, have/grave,
                                     blood/good — not rhymes in the declared
                                     dialect, and refusing them is CORRECT
     6  AH0 against IH0, unstressed  graces/faces, antiquity/iniquity,
                                     committed/fitted — CMUdict spelling ONE
                                     reduced vowel two ways: an INGESTION fact
     1  a stress mismatch            perpetual/thrall — `final_promotion`

Not one is a General American slant rhyme. So the sonnets cannot price this
threshold in either direction, and the 8.47% of mandated pairs the channel
ALREADY refuses at 0.60 (approve/love, die/memory, give/live, are/care) are the
same kind of object. Doctrine 13's shape one level up: a resource used to price
a coordinate must be independent of that coordinate, and a corpus 400 years
from the declared dialect is not independent of the dialect coordinate.

WHAT SHIPPED
------------
The SHAPE became a declared coordinate (`Declaration.nucleus_agreement`) with
`scalar` as the default, and the default is the INCUMBENT rather than the
winner. `identity` — the red team's reference line, promoted from a number in a
script to a reachable shape — and `licensed`, the two-tier rule, are both
reachable so the comparison stays measurable (doctrine 84). Held out, both
halves reported:

    shape                       FIT FPR   FIT refused   HELD FPR   HELD refused
    scalar 0.60 (SHIPPED)         3.47%        12.28%      3.67%          9.44%
    scalar 0.70                   2.07%        15.05%      2.13%         12.85%
    identity                      0.00%        20.00%      0.20%         20.08%
    licensed (identity + schwa)   0.07%        19.80%      0.33%         19.48%

`identity` is 18x cleaner on false positives and deletes near rhyme, which is
exactly what doctrine 94 says a band tuned to agree with identity would do. It
is reachable, not proposed.

AMENDED 2026-09-24: the default is now `licensed`, not ~~`scalar`~~ -- the
N-relation model (#375) moved it deliberately, because a pair now stands in
every relation it supports and a near vowel is judged by the registry schemas
that name it rather than rounded up to RHYME. The checks that price 0.600
below are claims about the `scalar` shape and now declare it; checks beside
them pin what the shipped `licensed` default does with the same pairs.
"""

import itertools
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import lyric_harness as L  # noqa: E402
from lyric_harness import (Declaration, Lexicon, anchor,  # noqa: E402
                           channel_agreement, line_anchors, score, syllabify,
                           vowel_sim)
from quality import corpus_lines as CL  # noqa: E402

#: How many sonnets the corpus arm reads. The whole corpus takes ~0.9 s and
#: this file runs inside the mutation runner's baseline, so it is a slice with
#: the full-corpus numbers recorded beside it.
N_SONNETS = 60

FAILURES = []
LEX = Lexicon()
#: The pre-batch dictionary, byte for byte. Since M-322 the default reader
#: respells IH/IY before a coda R as NEAR (IA), so the licence below is
#: load-bearing only here.
V1 = Lexicon(reader_scheme="v1")
DECL = Declaration()
#: The scalar SHAPE, declared. It was the default until the N-relation model
#: (#375) moved `nucleus_agreement` to "licensed"; the checks that price the
#: 0.600 cut are claims about this shape and say so.
SCALAR = Declaration(nucleus_agreement="scalar")
REDUCED = {"AH", "IH"}


# ---------------------------------------------------------------------------
# THE WORDS ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed words)
# ---------------------------------------------------------------------------
# Every pair below is two line-ending words of the song collection, chosen by
# what CMUdict's own spelling says of their syllables (`cmu_raw_entries`, the
# dictionary before any respelling) and never by the comparator under test.
# Six thousand words are drawn; a pair is the first word in drawn order that
# fits its first description, with the first other word that fits the second.
# A word is used when the dictionary spells it one way; outside the pairs
# about a vowel before R it must also have one reading under the default
# reader, so the verdict is about the pair and not about which reading won.
# (Before R the default reader gives several readings on purpose, M-322.)
# IY before a coda R is rare in the dictionary's spelling (section 6 counts
# it), so few words can lead those pairs; that is the dictionary's fact.

def _drawn_words():
    out = []
    for d in CL.draw_words(6000, "nucleus/words"):
        entries = LEX.cmu_raw_entries.get(d["word"]) or ()
        if len(entries) == 1:
            out.append((d["word"], syllabify(entries[0]),
                        len(LEX.pronunciation_variants(d["word"])) == 1))
    return out


WORDS = _drawn_words()


def _mono(sy, nucleus):
    """One stressed syllable with this vowel."""
    return len(sy) == 1 and sy[0]["stress"] == 1 and sy[0]["nucleus"] == nucleus


def _two(sy):
    """Two syllables, the first stressed and the second not."""
    return len(sy) == 2 and sy[0]["stress"] == 1 and sy[1]["stress"] == 0


def _coda(sy):
    return tuple(sy[-1]["coda"])


def _before_r(sy):
    return _coda(sy)[:1] == ("R",)


def _pairs(what, first, second, n=1, one_reading=True):
    """-> n pairs (a, b) of different drawn words, no word used twice."""
    out, used = [], set()
    for a, sa, oa in WORDS:
        if a in used or (one_reading and not oa) or not first(sa):
            continue
        for b, sb, ob in WORDS:
            if (b in used or b == a or (one_reading and not ob)
                    or not second(sa, sb)):
                continue
            out.append((a, b))
            used |= {a, b}
            break
        if len(out) == n:
            return out
    raise SystemExit(f"draw seed {CL.seed()}: the drawn words hold "
                     f"{len(out)} of the {n} pair(s) wanted: {what}")


#: AY and AH, each stressed, before the same coda, the onsets different.
AY_AH = _pairs("AY against AH before one coda",
               lambda s: _mono(s, "AY") and _coda(s),
               lambda a, b: _mono(b, "AH") and _coda(b) == _coda(a)
               and a[0]["onset"] != b[0]["onset"])[0]
#: EH and IY, each stressed, before the same coda.
EH_IY = _pairs("EH against IY before one coda",
               lambda s: _mono(s, "EH") and _coda(s),
               lambda a, b: _mono(b, "IY") and _coda(b) == _coda(a))[0]
#: Two words alike from the stressed vowel on, but for an unstressed AH in
#: one where the other has an unstressed IH.
AH_IH = _pairs(
    "unstressed AH against unstressed IH and nothing else",
    lambda s: _two(s) and s[1]["nucleus"] == "AH",
    lambda a, b: _two(b) and b[1]["nucleus"] == "IH"
    and (b[0]["nucleus"], b[0]["coda"]) == (a[0]["nucleus"], a[0]["coda"])
    and (b[1]["onset"], b[1]["coda"]) == (a[1]["onset"], a[1]["coda"])
    and a[0]["onset"] != b[0]["onset"])[0]
#: Four pairs: stressed IY against stressed IH before the same coda, which
#: begins with R.
BEFORE_R = _pairs("IY against IH before one coda that begins with R",
                  lambda s: _mono(s, "IY") and _before_r(s),
                  lambda a, b: _mono(b, "IH") and _coda(b) == _coda(a),
                  n=4, one_reading=False)
#: IY before a bare coda R against IH before R and one more consonant.
R_AGAINST_R_MORE = _pairs(
    "IY before coda R against IH before R and another consonant",
    lambda s: _mono(s, "IY") and _coda(s) == ("R",),
    lambda a, b: _mono(b, "IH") and len(_coda(b)) == 2 and _before_r(b),
    one_reading=False)[0]
#: IY with no coda against IH with a coda that holds no R.
NO_R = _pairs("IY with no coda against IH with a coda and no R",
              lambda s: _mono(s, "IY") and not _coda(s),
              lambda a, b: _mono(b, "IH") and _coda(b)
              and "R" not in _coda(b))[0]
#: Two pairs: IY against IH before the same coda, which holds no R.
CODA_NOT_R = _pairs("IY against IH before one coda with no R",
                    lambda s: _mono(s, "IY") and _coda(s)
                    and "R" not in _coda(s),
                    lambda a, b: _mono(b, "IH") and _coda(b) == _coda(a),
                    n=2)
#: IY against EH before the same coda, which begins with R.
IY_EH_R = _pairs("IY against EH before one coda that begins with R",
                 lambda s: _mono(s, "IY") and _before_r(s),
                 lambda a, b: _mono(b, "EH") and _coda(b) == _coda(a),
                 one_reading=False)[0]
#: IY against IH in an open stressed syllable, the R beginning the next one.
ONSET_R = _pairs(
    "IY against IH before an R that begins the next syllable",
    lambda s: _two(s) and s[0]["nucleus"] == "IY" and not s[0]["coda"]
    and s[1]["onset"][:1] == ["R"],
    lambda a, b: _two(b) and b[0]["nucleus"] == "IH" and not b[0]["coda"]
    and (b[1]["onset"], b[1]["nucleus"], b[1]["coda"])
    == (a[1]["onset"], a[1]["nucleus"], a[1]["coda"]),
    one_reading=False)[0]
#: Two words that rhyme by the dictionary (`CL.draw_word_pairs`).
RHYMING = tuple(CL.draw_word_pairs(1, "nucleus/rhyme", "rhyme")[0])
print(f"words drawn at seed {CL.seed()} (set {CL.SEED_ENV} to draw others): "
      f"{AY_AH} {EH_IY} {AH_IH} {BEFORE_R} {R_AGAINST_R_MORE} {NO_R} "
      f"{CODA_NOT_R} {IY_EH_R} {ONSET_R} {RHYMING}")


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def anchor_of(word, lex=None):
    phones, oov = (lex or LEX).transcribe_word(word)
    if oov or not phones:
        return None
    return anchor(syllabify(phones))


def rel(a, b, decl=None, lex=None):
    d = decl or DECL
    aa, bb = anchor_of(a, lex), anchor_of(b, lex)
    # EVERY coarse relation the pair stands in: a set, never one label.
    return score(aa, bb, d, a, b)["relations"]


def aligned(a, b):
    n = min(len(a), len(b))
    return list(zip(a[-n:], b[-n:]))


# ---------------------------------------------------------------------------
# 1. THE CUT IS A LIST — the whole space is enumerable, so print it
# ---------------------------------------------------------------------------

def test_the_threshold_is_a_list_not_an_intuition():
    print("\n1. `theta_nucleus = 0.60` enumerated (doctrine 22: a threshold is "
          "a RATE, and here it is also a LIST)")
    rows = sorted(((vowel_sim(a, b), a, b)
                   for a, b in itertools.combinations(sorted(L.VOWELS), 2)),
                  reverse=True)
    admitted = [r for r in rows if r[0] >= DECL.theta_nucleus]
    # 2026-10-30: 15 symbols / 105 pairs, 40 admitted, cut AH~AY 0.603 |
    # AA~UH 0.598 before the sound inventory (M-322) added 22 vowels. The
    # old cut still decides the AY/AH pair (section 2); the thinnest admitted
    # pair of the whole space now sits ON the line.
    check("the vowel space is 37 symbols and 666 unordered non-identical "
          "pairs",
          len(L.VOWELS) == 37 and len(rows) == 666,
          f"{len(L.VOWELS)} vowels, {len(rows)} pairs")
    check("0.60 admits 260 of them (39%) as AGREEING",
          len(admitted) == 260,
          "  ".join(f"{a}~{b}" for _, a, b in admitted))
    lo = min(admitted)
    hi = max(r for r in rows if r[0] < DECL.theta_nucleus)
    check("the cut lands between EE~IU at 0.600 and ER~II at 0.5975",
          lo[1:] == ("EE", "IU") and abs(lo[0] - 0.600) < 5e-4
          and hi[1:] == ("ER", "II") and abs(hi[0] - 0.5975) < 5e-4,
          f"thinnest ADMITTED {lo[1]}~{lo[2]} {lo[0]:.3f}; widest refused "
          f"{hi[1]}~{hi[2]} {hi[0]:.4f}. A 0.0025 gap (0.005 over the 15 "
          f"CMUdict vowels) decides them, and no "
          f"measurement ever put the cut there — it was hand-set at the first "
          f"commit and never moved.")


# ---------------------------------------------------------------------------
# 2. THE COIN FLIP, PINNED AS BEHAVIOUR
# ---------------------------------------------------------------------------

def test_the_priced_cost_of_leaving_it_at_060():
    print("\n2. what 0.600 costs, asserted rather than described")
    # UPDATED 2026-09-24 (the N-relation model, #375): these checks price the
    # SCALAR shape, and `scalar` is no longer the default --
    # `Declaration.nucleus_agreement` became "licensed" deliberately (see its
    # comment in lyric_harness.py). The cost of 0.600 is a property of the
    # scalar shape, so it is asserted under a DECLARED `scalar` rather than
    # under whatever the default happens to be; the two checks after them pin
    # what the shipped `licensed` default does with the same two pairs.
    n_fo = vowel_sim("AY", "AH")
    check("AY against AH before one coda is typed RHYME, at nucleus 0.603 "
          "against 0.600",
          "RHYME" in rel(*AY_AH, SCALAR) and abs(n_fo - 0.603) < 5e-4,
          f"{AY_AH}: vowel_sim(AY, AH) = {n_fo:.3f}. A margin of 0.003 is a coin flip "
          f"wearing a verdict, and this check exists so that it is VISIBLE "
          f"rather than hidden. It is the declared cost of the incumbent, not "
          f"a defect this file is asking someone to fix quietly.")
    n_bb = vowel_sim("EH", "IY")
    check("stressed EH and stressed IY AGREE on the nucleus at 0.758",
          all(channel_agreement(anchor_of(EH_IY[0]), anchor_of(EH_IY[1]),
                                SCALAR)[:1]) and abs(n_bb - 0.758) < 5e-4,
          f"{EH_IY}: vowel_sim(EH, IY) = {n_bb:.3f}, comfortably clear of the "
          f"cut. On the nucleus channel alone the harness says a short front "
          f"vowel and a long one agree.")
    raised = Declaration(theta_nucleus=0.70, nucleus_agreement="scalar")
    check("...and raising the threshold is REACHABLE, so the cost is "
          "demonstrable (doctrine 84)",
          "RHYME" not in rel(*AY_AH, raised),
          f"at 0.70 it is {rel(*AY_AH, raised)}")
    check("the SHIPPED `licensed` default does not type the AY/AH pair RHYME",
          "RHYME" not in rel(*AY_AH),
          f"{rel(*AY_AH)}. AY~AH is neither identical nor the licensed "
          f"unstressed AH~IH, so the coin flip above is no longer the "
          f"shipped verdict -- it is the scalar shape's, reachable by "
          f"declaring it.")
    check("...nor let the EH/IY pair agree on the nucleus",
          not channel_agreement(anchor_of(EH_IY[0]), anchor_of(EH_IY[1]),
                                DECL)[0])


# ---------------------------------------------------------------------------
# 3. THE SHAPE IS A COORDINATE, AND IT WAS NOT
# ---------------------------------------------------------------------------

def test_the_shape_is_declared():
    print("\n3. `nucleus_agreement` — the SHAPE of the question, not the cut "
          "(doctrine 1)")
    d = Declaration()
    # UPDATED 2026-09-24: the default moved `scalar` -> `licensed` with the
    # N-relation model (#375), deliberately -- a near vowel is now judged by
    # the registry schemas that name it rather than rounded up to RHYME.
    # Still two-sided: a default quietly reverting to `scalar` (the
    # `quality/mutate.py` mutant) fails here.
    check("it defaults to `licensed`, the N-relation model's shape (was "
          "~~`scalar`~~, #375)",
          d.nucleus_agreement == "licensed", repr(d.nucleus_agreement))
    check("the licence defaults to exactly one pair, AH~IH",
          tuple(map(tuple, d.nucleus_licence)) == (("AH", "IH"),),
          f"{d.nucleus_licence!r}. Not a judgement about English: see check 4.")
    check("...and it applies only where BOTH syllables are unstressed",
          d.nucleus_licence_unstressed_only is True)
    check("all three coordinates print in the declaration",
          all(k in d.show() for k in ("nucleus_agreement", "nucleus_licence",
                                      "nucleus_licence_unstressed_only")),
          "a coordinate that does not appear in the printed declaration is "
          "hidden, not declared")

    raised = False
    try:
        channel_agreement(anchor_of(RHYMING[0]), anchor_of(RHYMING[1]),
                          Declaration(nucleus_agreement="fuzzy"))
    except ValueError:
        raised = True
    check("an undeclared shape RAISES rather than falling through to one",
          raised,
          "silently behaving like `identity` would be a coordinate lying "
          "about its own range")

    ident = Declaration(nucleus_agreement="identity")
    lic = Declaration(nucleus_agreement="licensed")
    check("`identity` is reachable and refuses the AY/AH pair",
          "RHYME" not in rel(*AY_AH, ident),
          f"{rel(*AY_AH, ident)}. This is the red team's REFERENCE LINE "
          f"promoted from a number inside a script to a shape a caller can "
          f"select — which is what makes 'identity would delete slant rhyme' "
          f"a checkable claim instead of a sentence.")
    check("`identity` also refuses the EH/IY pair on the nucleus",
          not channel_agreement(anchor_of(EH_IY[0]), anchor_of(EH_IY[1]),
                                ident)[0])
    check("`identity` still admits a perfect rhyme, so it is a shape and not "
          "an off switch",
          "RHYME" in rel(*RHYMING, ident), f"{RHYMING}")
    check("`licensed` admits the unstressed AH/IH pair where `identity` "
          "refuses it",
          "RHYME" in rel(*AH_IH, lic)
          and "RHYME" not in rel(*AH_IH, ident),
          f"{AH_IH}: licensed={rel(*AH_IH, lic)}, "
          f"identity={rel(*AH_IH, ident)} — the two-tier rule, and "
          f"the tier it adds is one pair wide")
    check("the licence does NOT reach a stressed pair: the EH/IY pair stays "
          "refused under `licensed`",
          not channel_agreement(anchor_of(EH_IY[0]), anchor_of(EH_IY[1]),
                                lic)[0])
    # UPDATED 2026-09-24: this used to read the DEFAULT as the scalar shape.
    # Since #375 the default is `licensed`, so the scalar claim is asserted
    # under a declared `scalar`, and the opposite claim -- the licence IS
    # load-bearing on the shipped default -- is asserted beside it.
    check("the `scalar` shape is unaffected by the licence coordinates",
          rel(*AH_IH, SCALAR) == rel(
              *AH_IH,
              Declaration(nucleus_agreement="scalar", nucleus_licence=())),
          "at 0.60 the licensed pair already clears the scalar cut "
          "(AH~IH = 0.657), so under `scalar` the licence is a NO-OP and "
          "only becomes load-bearing under a tightening.")
    check("...but on the SHIPPED `licensed` default the licence IS "
          "load-bearing: emptying it refuses the unstressed AH/IH pair RHYME",
          "RHYME" in rel(*AH_IH)
          and "RHYME" not in rel(*AH_IH,
                                 Declaration(nucleus_licence=())),
          f"default={rel(*AH_IH)}, "
          f"licence=()={rel(*AH_IH, Declaration(nucleus_licence=()))}"
          f" -- a shipped behaviour, said out loud because the sentence "
          f"above used to say the opposite of the default.")


# ---------------------------------------------------------------------------
# 4. THE LICENCE IS AN INGESTION FACT — asked of CMUdict, with no poem
# ---------------------------------------------------------------------------

def test_the_licence_is_a_fact_about_the_dictionary():
    print("\n4. AH0~IH0 is CMUdict spelling one reduced vowel two ways")
    both = same = 0
    # CMUdict's own readings: since M-322 `entries` also holds the derived
    # accent readings, and this is a fact about the dictionary.
    for prons in LEX.cmu_raw_entries.values():
        raw = {tuple(p) for p in prons}
        if len(raw) < 2:
            continue
        both += 1
        red = {tuple("AH" if q in ("AH0", "IH0") else q for q in p)
               for p in prons}
        if len(red) < len(raw):
            same += 1
    check("the dictionary contradicts itself on the distinction, in 12.4% of "
          "the words where it lists more than one pronunciation",
          both > 8000 and 0.11 < same / both < 0.14,
          f"{same:,} of {both:,} ({same/both:.1%}) CMUdict words with two or "
          f"more listed pronunciations collapse to ONE the moment AH0 and IH0 "
          f"are read as the same symbol. No poem is involved in that "
          f"measurement, which is the point: the licence is an INGESTION fact "
          f"and charging the comparator for it is the triage error doctrine "
          f"79 names, one layer down.")
    check("the stress condition is what keeps it an ingestion fact",
          Declaration().nucleus_licence_unstressed_only,
          "in mandated sonnet positions AH~IH is doubly-UNSTRESSED in 6 of 6; "
          "in a random background it is 394 of 545 (72%). Licensing it "
          "everywhere is reachable "
          "(`nucleus_licence_unstressed_only=False`) and doubles the shape's "
          "held-out false-positive rate, 0.33% -> 0.67%.")


# ---------------------------------------------------------------------------
# 5. THE METRIC, NOT THE THRESHOLD — the finding this round produced
# ---------------------------------------------------------------------------

def test_the_sonnets_cannot_price_this_channel():
    print(f"\n5. what a 0.60 -> 0.70 tightening would refuse, over "
          f"{N_SONNETS} sonnets, partitioned with no remainder")
    try:
        sys.path.insert(0, os.path.join(HERE, ".."))
        import battery
        sonnets = battery.parse_sonnets(
            battery.corpus_path("sonnets.txt"))[:N_SONNETS]
    except Exception as exc:                                  # pragma: no cover
        check("corpus/sonnets.txt is readable", False, str(exc))
        return

    schwa, stressed, promoted, other = [], [], [], []
    for sn in sonnets:
        ends = [line_anchors(LEX, ln, promote=DECL.final_promotion)[1]
                for ln in sn]
        for i, j in ((0, 2), (1, 3), (4, 6), (5, 7), (8, 10), (9, 11),
                     (12, 13)):
            aa = anchor_of(ends[i]) if ends[i] else None
            bb = anchor_of(ends[j]) if ends[j] else None
            if not aa or not bb:
                continue
            z = aligned(aa, bb)
            m = min(vowel_sim(x["nucleus"], y["nucleus"]) for x, y in z)
            if not (DECL.theta_nucleus <= m < 0.70):
                continue
            for x, y in z:
                if vowel_sim(x["nucleus"], y["nucleus"]) >= 0.70:
                    continue
                nm = f"{ends[i].lower()}/{ends[j].lower()}"
                if (x["stress"] == 0 and y["stress"] == 0
                        and x["nucleus"] in REDUCED and y["nucleus"] in REDUCED):
                    schwa.append(nm)
                elif x["stress"] > 0 and y["stress"] > 0:
                    stressed.append(nm)
                elif (x["stress"] > 0) != (y["stress"] > 0):
                    promoted.append(nm)
                else:
                    other.append((nm, x["nucleus"], y["nucleus"]))

    tot = len(schwa) + len(stressed) + len(promoted) + len(other)
    check("the tightening does cost something on this slice, or the check is "
          "vacuous",
          tot >= 10, f"{tot} offending syllable pairs")
    check("EVERY one is a stressed vowel difference, a reduced-vowel "
          "artifact, or a promotion — there is no fourth category",
          not other,
          f"stressed {len(stressed)}, reduced {len(schwa)}, promoted "
          f"{len(promoted)}, OTHER {len(other)}: {other[:5]}. Over all 152 "
          f"sonnets it is 28 / 6 / 1 / 0. A category that is entirely "
          f"dialect, dictionary and metre is not a true-positive cost: it "
          f"prices the `dialect` coordinate, not `theta_nucleus`.")
    check("the reduced-vowel cases are the ones the licence exists for",
          all("RHYME" not in rel(*nm.split("/"),
                  Declaration(theta_nucleus=0.70,
                              nucleus_agreement="scalar"))
              for nm in sorted(set(schwa))[:3]),
          f"{sorted(set(schwa))[:6]} — refused by a bare tightening. In each "
          f"the offending SYLLABLE is AH0 against IH0 in an unstressed "
          f"position, where the dictionary disagrees with itself; "
          f"the drawn pair {AH_IH} differs in nothing else at all. That is "
          f"what makes "
          f"a tightening priced on this corpus look more expensive than it "
          f"is, on top of it pricing the wrong coordinate.")
    check("and the stressed cases are the ones the DECLARED dialect is "
          "supposed to refuse",
          len(stressed) > len(schwa),
          f"{sorted(set(stressed))[:8]} — gone/alone, tongue/song, "
          f"have/grave, blood/good. This project already accepts exactly this "
          f"sentence for love/prove, which it types CONSONANCE and calls "
          f"correct. A threshold cannot be calibrated on a corpus whose "
          f"dialect differs from the declared one, on the channel the "
          f"difference lives in.")


# ---------------------------------------------------------------------------
# 6. THE BEFORE-R LICENCE — the NEAR vowel CMUdict writes two ways (PR #527)
# ---------------------------------------------------------------------------

def test_the_near_licence_before_a_coda_r():
    print("\n6. `nucleus_licence_before_r` — IY~IH agree before a CODA R, "
          "nowhere else (owner's ruling, PR #527: 'go with A, coda first')")
    d = Declaration()
    check("it defaults to exactly one pair, IH~IY",
          tuple(map(tuple, d.nucleus_licence_before_r)) == (("IH", "IY"),),
          repr(d.nucleus_licence_before_r))
    check("...and it prints in the declaration",
          "nucleus_licence_before_r" in d.show())
    # The ingestion fact, asked of the dictionary with no poem: ONE vowel, two
    # spellings, and the everyday words sit on both sides of the split.
    coda = {"IY": 0, "IH": 0}
    for prs in LEX.cmu_raw_entries.values():
        for p in prs:
            for s in syllabify(p):
                if s["nucleus"] in coda and s["stress"] == 1 \
                        and s["coda"][:1] == ["R"]:
                    coda[s["nucleus"]] += 1
    spelled = {w: LEX.cmu_raw_entries[w][0] for pair in BEFORE_R[:2]
               for w in pair}
    check("CMUdict writes the stressed vowel before a coda R both ways",
          coda["IY"] > 0 and coda["IH"] > coda["IY"]
          and all("IY1" in spelled[a] and "IH1" in spelled[b]
                  for a, b in BEFORE_R[:2]),
          f"stressed syllables with a coda R: IY {coda['IY']}, IH "
          f"{coda['IH']}; {spelled}. The same General American vowel, so "
          f"charging the comparator for the symbol is an ingestion error.")
    for k, (a, b) in enumerate(BEFORE_R, 1):
        check(f"IY/IH pair {k} before a coda R stands in RHYME under the "
              f"shipped default",
              "RHYME" in rel(a, b), f"{(a, b)}: {rel(a, b)}")
    check("IY before R against IH before R and another consonant agrees on "
          "the vowel only: ASSONANCE, not RHYME",
          "ASSONANCE" in rel(*R_AGAINST_R_MORE)
          and "RHYME" not in rel(*R_AGAINST_R_MORE),
          f"{R_AGAINST_R_MORE}: {rel(*R_AGAINST_R_MORE)}")
    for name, (a, b), why in (
            ("the open IY against IH pair", NO_R, "no R at all"),
            ("IY/IH pair 1 before another coda", CODA_NOT_R[0],
             "a coda, but not R"),
            ("IY/IH pair 2 before another coda", CODA_NOT_R[1],
             "a coda, but not R"),
            ("the IY/EH pair before a coda R", IY_EH_R,
             "IY~EH is not licensed")):
        check(f"{name} is NOT moved into RHYME ({why})",
              "RHYME" not in rel(a, b), f"{(a, b)}: {rel(a, b)}")
    check("an R that BEGINS the next syllable is not licensed: the IY/IH "
          "pair before an onset R keeps a disagreeing nucleus",
          not channel_agreement(anchor_of(ONSET_R[0]), anchor_of(ONSET_R[1]),
                                d)[0],
          "coda first: merging before an onset R varies by dialect "
          "(mirror/nearer) and is a separate ruling")
    # Under v1 (CMUdict's spelling, here IY1 / fear IH1) the licence is what
    # decides the pair. Since M-322 the default reader writes both IA1, so
    # the respelling subsumes it; these two ask v1 (2026-10-30, were asked
    # of the default reader).
    off = Declaration(nucleus_licence_before_r=())
    check("emptying the licence restores the identity answer (v1 readings)",
          "RHYME" not in rel(*BEFORE_R[0], off, V1),
          f"{BEFORE_R[0]}: {rel(*BEFORE_R[0], off, V1)}")
    check("`identity` is unaffected by the licence (v1 readings)",
          "RHYME" not in rel(*BEFORE_R[0],
                             Declaration(nucleus_agreement="identity"), V1))
    check("...and under the default reader the first IY/IH pair before a "
          "coda R shares one vowel, so it rhymes with the licence emptied",
          "RHYME" in rel(*BEFORE_R[0], off),
          f"{BEFORE_R[0]}: {rel(*BEFORE_R[0], off)}")
    check("`scalar` is unaffected by the licence (IH~IY already clears 0.60)",
          rel(*BEFORE_R[0], SCALAR) == rel(
              *BEFORE_R[0], Declaration(nucleus_agreement="scalar",
                                        nucleus_licence_before_r=())))


if __name__ == "__main__":
    for fn in (test_the_threshold_is_a_list_not_an_intuition,
               test_the_priced_cost_of_leaving_it_at_060,
               test_the_shape_is_declared,
               test_the_licence_is_a_fact_about_the_dictionary,
               test_the_sonnets_cannot_price_this_channel,
               test_the_near_licence_before_a_coda_r):
        fn()
    print("=" * 70)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all nucleus-channel shape and threshold regressions pass")
