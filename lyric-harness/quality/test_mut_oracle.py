#!/usr/bin/env python3
"""Regressions written to KILL surviving mutations — structure, value,
ingestion, and the sonnet oracle's HEADLINE.

    python3 quality/test_mut_oracle.py

THE ORACLE HAD NO ASSERTION
---------------------------
`battery.py` is this project's oracle: 152 self-labelled sonnets, 1,064
mandated pairs, and the number every result in `CLAUDE.md` is quoted against.
Its `__main__` printed and returned, and **its exit status was 0 whatever it
observed.** So "run all 23 test files and battery.py" was 23 checks and one
report, and a mutation that moved the headline from 81 violations to 300 would
have been recorded as passing. Mutation M21 -- the battery's own denominator
reverted from JUDGED pairs to MANDATED pairs, which is doctrine 79's defect
planted in the one place doctrine 79 was written about -- is caught by nothing
else in the repo.

PAST TENSE SINCE `9396946` (2026-08-11), corrected here 2026-08-13: battery.py
now carries `assert_pinned` and exits 1 on drift, so the gap this file was
built to close is closed at the source too. This file is not thereby
redundant -- it pins the counts SEPARATELY, which is the doctrine-79 claim
that they are three counts and not one, where `EXPECTED` is a single dict
whose failure does not say which count moved. It also still covers M21, and
battery's own assert covers only the four sonnet counts: Whitman and the
limericks print unasserted at either end.

THE PINNED NUMBERS ONCE DISAGREED WITH CLAUDE.md, AND THE CODE WAS RIGHT
------------------------------------------------------------------------
`CLAUDE.md`'s "Current baselines" said **73/1014, 7.2%** while the shipped
harness said **81/1014, 8.0%**, and `quality/RESULTS_REDTEAM.md` predicted
exactly that: "Battery moves 73/1014 (7.2%) -> 81/1014 (8.0%), exactly as
predicted" when `theta_coda` was calibrated 0.60 -> 0.80. So 7.2% was the
PRE-CALIBRATION figure left standing in the doctrine file, and 73 and 81 are
the same measurement at two settings of one coordinate -- doctrine 58, a bare
n-of-N is a coordinate of a setting somebody did not write down. The setting
is named beside every number below.

RESOLVED, TWICE, and the second time is the instructive one. CLAUDE.md was
repinned to 81/8.0%, and then the shipped figure moved again -- cell BA's
coda-identity fix, 81 -> 82 -- and CLAUDE.md went stale a SECOND time, in the
same block, by the same mechanism, and stayed stale until an audit re-ran
`battery.py` on 2026-08-13 and found it printing 8.1% beside a file asserting
8.0% "MEASURED, and battery.py prints it". Repinned in `e06734d`. The lesson
this file was written to record is therefore not "someone forgot once": a
figure quoted alongside the command that prints it goes stale silently every
time the coordinate moves, because nothing re-runs the command. Nothing in
this repo's CI runs any Python. Live values come from `battery.EXPECTED`, not
from this docstring, which is why the checks below did not rot with it.
"""

import io
import os
import sys
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

import collections  # noqa: E402
import functools  # noqa: E402
import random  # noqa: E402
import re  # noqa: E402
import types  # noqa: E402

import battery  # noqa: E402
from lyric_harness import (Declaration, Lexicon, check_scheme,  # noqa: E402
                           line_readability, line_tokens, raw_final_token,
                           refusals_for_pairs, readability_records,
                           same_scheme_class, scheme_class, score, best_score,
                           line_anchors)

from lyric_harness import (CLICHE_PAIRS, SUFFIXES, _KNOWN_WORDS,  # noqa: E402
                           admits_decl)
from quality import corpus_lines as CL  # noqa: E402

FAILURES = []
LEX = Lexicon()
DECL = Declaration()

# ---------------------------------------------------------------------------
# THE LINES AND WORDS ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed
# lines)
# ---------------------------------------------------------------------------
# A word is the last word of a sung line drawn from the song collection and
# arrives with that line. It is chosen by CMUdict's own entries
# (`cmu_raw_entries`), and in section 4 by the scalar scorer's answer on each
# PAIR, which is that section's premise: its subject is the count of broken
# triangles. The two table facts of section 5 (a cliche pair, a shared
# ending) are read from the engine's own tables. The drawn material is
# printed once with the seed.
RAW = LEX.cmu_raw_entries
PLAIN = CL.filter_from("4-8", plain=True, is_readable=True)


@functools.lru_cache(maxsize=None)
def _last(line):
    ws = CL.words_of(line)
    w = ws[-1] if ws else ""
    return w if (bool(PLAIN(line)) and w.isascii() and w.isalpha()
                 and w.islower() and len(w) > 2) else None


@functools.lru_cache(maxsize=None)
def _mono(w):
    """-> (sounds before the vowel, the vowel, sounds after it) of a word
    with one dictionary entry, one reading in the lexicon and one stressed
    syllable closed by a consonant other than R; else None."""
    e = RAW.get(w, ())
    if len(e) != 1 or len(LEX.pronunciation_variants(w)) != 1:
        return None
    ph = tuple(e[0])
    v = [k for k, x in enumerate(ph) if x[-1].isdigit()]
    if len(v) != 1 or ph[v[0]][-1] != "1" or v[0] == len(ph) - 1 \
            or ph[v[0] + 1] == "R":
        return None
    return ph[:v[0]], ph[v[0]].rstrip("012"), ph[v[0] + 1:]


def _ending_on(tag, test, min_files=CL.MIN_FILES):
    """-> (line, its last word): a drawn line whose last word passes."""
    test = functools.lru_cache(maxsize=None)(test)
    d = CL.draw(1, "mut-oracle/" + tag,
                lambda l: _last(l) is not None and test(_last(l)),
                min_files=min_files)[0]
    return d["line"], d["last_word"]


NARROW = Declaration(admit=("RHYME", "RIME_RICHE"), nucleus_agreement="scalar")


@functools.lru_cache(maxsize=None)
def _admits(a, b, narrow):
    """True when the scalar scorer admits the two words, under the narrowed
    door (`NARROW`) or the default one."""
    decl = NARROW if narrow else DECL
    aa, _, _ = line_anchors(LEX, a, promote=decl.final_promotion)
    bb, _, _ = line_anchors(LEX, b, promote=decl.final_promotion)
    return admits_decl(best_score(aa, bb, decl, a, b), decl)


def _draw():
    D = types.SimpleNamespace()
    ends = sorted({_last(l) for kept in CL.pool(
        lambda l: _last(l) is not None).values() for l in kept})
    monos = [w for w in ends if _mono(w)]
    # SECTION 2: a rhyming pair of lines (1 and 3), a line whose last word
    # is changed for a string no dictionary reads (2), and another line (4).
    one, three = CL.draw_pairs(1, "mut-oracle/refusal", "rhyme",
                               where=PLAIN)[0]
    two, four = CL.lines(2, "mut-oracle/refusal/others",
                         where=lambda l: _last(l) is not None)
    D.unread = CL.nonword("mut-oracle/unread")
    D.unread_line = " ".join(two.split()[:-1] + [D.unread])
    D.refusal = [one, D.unread_line, three, four]
    # SECTION 3: four lines, for the count of mandated pairs alone.
    D.four = CL.lines(4, "mut-oracle/mandate", where=PLAIN)
    # SECTION 4, THE CHAIN: three one-syllable words closing alike, A, B, C,
    # where the scalar scorer under the narrowed door admits A with B and B
    # with C and not A with C, and under the default door admits all three
    # pairs. Each ends a drawn line.
    by_coda = collections.defaultdict(list)
    for w in monos:
        by_coda[_mono(w)[2]].append(w)

    def chained(a):
        for b in by_coda[_mono(a)[2]]:
            if b == a or not _admits(a, b, True):
                continue
            for c in by_coda[_mono(a)[2]]:
                if (c not in (a, b) and _admits(b, c, True)
                        and not _admits(a, c, True)
                        and all(_admits(x, y, False) for x, y in
                                ((a, b), (b, c), (a, c)))):
                    return b, c
        return None
    # Sixty lines ending on such words are drawn; the first whose word
    # leads a chain is used.
    for d in CL.draw(60, "mut-oracle/chain", lambda l: (
            _last(l) is not None and _mono(_last(l)) is not None
            and len(by_coda[_mono(_last(l))[2]]) >= 3)):
        if chained(d["last_word"]) is not None:
            la, a = d["line"], d["last_word"]
            break
    else:
        raise SystemExit(f"draw seed {CL.seed()}: none of 60 drawn words "
                         f"leads a chain")
    b, c = chained(a)
    lb, _ = _ending_on("chain_2", lambda w: w == b, min_files=1)
    lc, _ = _ending_on("chain_3", lambda w: w == c, min_files=1)
    D.chain, D.chain_words = [la, lb, lc], (a, b, c)
    # SECTION 4, THE WHOLE TRIANGLE: three lines ending on three words that
    # sound alike from the vowel on and begin on three different sounds.
    by_rime = collections.defaultdict(list)
    for w in monos:
        by_rime[_mono(w)[1:]].append(w)

    def tripled(w):
        seen = [w]
        for x in by_rime[_mono(w)[1:]]:
            if all(_mono(x)[0] != _mono(y)[0] for y in seen):
                seen.append(x)
        return seen[:3] if len(seen) >= 3 else None
    l1, t1 = _ending_on("triangle", lambda w: _mono(w) is not None
                        and tripled(w) is not None)
    _, t2, t3 = tripled(t1)
    l2, _ = _ending_on("triangle_2", lambda w: w == t2, min_files=1)
    l3, _ = _ending_on("triangle_3", lambda w: w == t3, min_files=1)
    D.triangle, D.rhyme = [l1, l2, l3], (t1, t2)
    # SECTION 5: two words of the very same sounds, spelled otherwise.
    by_sound = collections.defaultdict(list)
    for w in monos:
        by_sound[tuple(RAW[w][0])].append(w)
    _, h = _ending_on("same_sound", lambda w: _mono(w) is not None
                      and len(by_sound[tuple(RAW[w][0])]) > 1)
    D.same_sound = (h, next(x for x in by_sound[tuple(RAW[h][0])] if x != h))
    # A cliche pair, read from the engine's own table by seed.
    D.cliche = tuple(sorted(random.Random(f"{CL.seed()}/mut-oracle/cliche")
                            .choice(sorted(CLICHE_PAIRS, key=sorted))))
    # A rhyme whose two words end on -ing (the table's three-letter ending
    # fires on any stem), and a rhyme whose two words end on -er with stems
    # the known-word list does not hold (a short ending fires on real stems
    # only) and that share no longer ending of the table.
    D.ing = CL.draw_word_pairs(1, "mut-oracle/ing", "rhyme",
                               where=lambda w: w.endswith("ing")
                               and len(w) > 5)[0]

    def bare_er(w):
        return (w.endswith("er") and len(w) > 4
                and w[:-2] not in _KNOWN_WORDS
                and not any(w.endswith(s) for s in SUFFIXES if s != "er"))
    D.er = CL.draw_word_pairs(1, "mut-oracle/er", "rhyme", where=bare_er)[0]
    # SECTION 6: a line of letters ending on a word with U+2019 before its
    # final d (23 files print one; the pool is every file that has one); a
    # word the dictionary spells with an opening apostrophe, by seed, and
    # one more drawn word.
    D.curly = CL.lines(1, "mut-oracle/curly", min_files=1, where=lambda l: (
        re.fullmatch(r"[A-Za-z]+(?: [A-Za-z]+)* [A-Za-z]+\u2019d", l)
        is not None and 3 <= len(l.split()) <= 7))[0]
    elided = sorted(w for w in LEX.entries if w.startswith("'")
                    and w[1:].isalpha() and len(w) > 3)
    D.elided = random.Random(f"{CL.seed()}/mut-oracle/elided").choice(elided)
    # A line with no mark after its last word.
    D.plain = CL.lines(1, "mut-oracle/plain", where=lambda l: (
        bool(PLAIN(l)) and l.split()[-1].isalpha()))[0]
    return D


# The guarded exit sits above the draw, so a guarded run does no more work
# than it did when the words were typed.
if (__name__ == "__main__"
        and os.environ.get("LYRIC_MUTATE_ACTIVE") == "recursion-guard"):
    sys.exit(0)

D = _draw()
print(f"drawn at seed {CL.seed()} (set {CL.SEED_ENV} to draw others): "
      f"{vars(D)}")

#: The sonnet oracle at the SHIPPED declaration: CMUdict General American,
#: conjunctive_band=True, theta_rhyme 0.75, theta_coda 0.80, theta_nucleus
#: 0.60, scheme ABABCDCDEFEFGG over 152 sonnets. Every one of those is a
#: coordinate of the numbers below (doctrine 58).
SONNETS = 152
PAIRS_MANDATED = 1064          # 7 rhyme-mandated pairs x 152 sonnets
PAIRS_REFUSED = battery.EXPECTED["refused"]
PAIRS_JUDGED = battery.EXPECTED["judged"]
# 2026-09-08: refusal now also preserves pronunciation disagreement and an
# unresolved full-schema answer (production_relation_oracle.json). The old
# 50/1014 literals counted only the earlier lexical gaps. Keep this rendering
# check tied to the same causally documented oracle as the actual battery;
# unresolved evidence is not either a pass or a rhyme violation.
# Reads battery.EXPECTED rather than a second literal (doctrine 48) -- this
# file held its own copy once and went stale on it when cell BA's
# coda-identity fix moved the oracle 81 -> 82. History: 73 at theta_coda 0.60,
# 81 at scalar coda_agreement, 82 at the shipped identity predicate.
VIOLATIONS = battery.EXPECTED["violations"]


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def rel(a, b):
    aa, _, _ = line_anchors(LEX, a, promote=DECL.final_promotion)
    bb, _, _ = line_anchors(LEX, b, promote=DECL.final_promotion)
    return best_score(aa, bb, DECL, a, b)


# ---------------------------------------------------------------------------
# 1. THE ORACLE, WITH AN ASSERTION ON IT
# ---------------------------------------------------------------------------

def test_sonnet_oracle_headline():
    print("\n1. the sonnet oracle reports three counts and they are pinned")
    buf = io.StringIO()
    with redirect_stdout(buf):
        res = battery.sonnet_battery()
    out = buf.getvalue()

    # DICT, not the violation list, since 9396946 -- see the note in
    # quality/test_homograph.py section 9. `len()` on it is the key count.
    check(f"{SONNETS} sonnets parse", f"{SONNETS} sonnets parsed" in out,
          out.splitlines()[0] if out else "no output")
    check(f"violations == {VIOLATIONS}", res["violations"] == VIOLATIONS,
          f"got {res['violations']}. This is a coordinate of theta_coda: "
          f"73 at 0.60, "
          f"81 at the shipped 0.80 (RESULTS_REDTEAM.md predicted the move). "
          f"If it changes, say which coordinate moved and price it held out "
          f"(doctrine 5) -- do not retune this constant to match.")

    # The three counts, read out of the battery's OWN printed headline. This is
    # what catches a change to the battery's arithmetic rather than to the
    # harness: nothing else in the repo reads what it prints.
    for frag, why in [
        (f"mandated pairs {PAIRS_MANDATED}", "what the FORM requires"),
        (f"judged {PAIRS_JUDGED}", "the only legitimate denominator"),
        (f"refused {PAIRS_REFUSED}",
         "lexical gaps, pronunciation disagreements and unresolved schema evidence"),
        (f"violations {VIOLATIONS} ", "the numerator"),
        ("of JUDGED pairs", "the rate must name its denominator"),
    ]:
        check(f"the headline prints {frag!r}", frag in out, why)

    # Doctrine 79 in one line: the three are not interchangeable.
    check("refused + judged == mandated",
          PAIRS_REFUSED + PAIRS_JUDGED == PAIRS_MANDATED,
          f"{PAIRS_REFUSED} + {PAIRS_JUDGED} = {PAIRS_MANDATED}. Dividing by "
          f"the MANDATED pairs charges the comparator for the ingestion "
          f"layer's misses and reports Shakespeare as failing to rhyme "
          f"viewest/renewest. It is also not conservative in a predictable "
          f"direction: it SHRINKS the band's measured effect.")


# ---------------------------------------------------------------------------
# 2. REFUSALS ARE NOT VIOLATIONS
# ---------------------------------------------------------------------------

def test_refusal_is_recorded_not_counted():
    print("\n2. an unreadable end word is a RECORDED REFUSAL (doctrine 79)")
    lines = list(D.refusal)
    res = check_scheme(LEX, lines, "ABAB", DECL)
    check("the pair containing the unreadable word is REFUSED",
          res["pairs_refused"] == 1 and res["refusals"][0]["lines"] == (2, 4),
          f"refused={res['pairs_refused']} {[(r['lines'], r['unreadable']) for r in res['refusals']]}")
    check("...and does NOT appear among the violations",
          all(v[:2] != (2, 4) for v in res["violations"]),
          f"violations {res['violations']}")
    check("the counts are reported separately",
          (res["pairs_mandated"], res["pairs_judged"], res["pairs_refused"])
          == (2, 1, 1),
          f"mandated {res['pairs_mandated']}, judged {res['pairs_judged']}, "
          f"refused {res['pairs_refused']}")

    rec = line_readability(LEX, D.unread_line)
    check("the record says the END WORD is what could not be read",
          rec["final_unreadable"] and not rec["readable"]
          and rec["final_token"] == D.unread,
          str({k: rec[k] for k in ("final_token", "readable",
                                   "final_unreadable")}))
    check("and it names the instrument, not the poet",
          rec["reason"] and "CMUdict" in rec["reason"],
          rec["reason"])
    recs = readability_records(LEX, lines)
    check("refusals_for_pairs finds it from the records alone",
          len(refusals_for_pairs(recs, [(1, 3)])) == 1)


# ---------------------------------------------------------------------------
# 3. THE SCHEME IS A PARTITION, AND X IS A SINGLETON
# ---------------------------------------------------------------------------

def test_scheme_mandate():
    print("\n3. the mandate is built from EQUAL, non-free classes "
          "(mutations M17, M18)")
    check("X is not a rhyme class", scheme_class("X") is None)
    check(". is not a rhyme class", scheme_class(".") is None)
    check("A is", scheme_class("a") == "A")
    for a, b, want, why in [("A", "A", True, "same class"),
                            ("A", "B", False, "different classes"),
                            ("a", "A", True, "case is not a coordinate"),
                            ("X", "X", False,
                             "two free lines are two SINGLETONS, not a pair"),
                            (".", ".", False, "same"),
                            ("A", "X", False, "one of them is free")]:
        check(f"same_scheme_class({a!r}, {b!r}) is {want}",
              same_scheme_class(a, b) is want, why)

    lines = list(D.four)
    for scheme, want in (("AXXA", 1), ("ABCA", 1), ("AABB", 2),
                         ("AAAA", 6), ("XXXX", 0)):
        got = check_scheme(LEX, lines, scheme, DECL)["pairs_mandated"]
        check(f"scheme {scheme} mandates {want} pair(s)", got == want,
              f"got {got}. `quality/schemes.py` has always treated an "
              f"unrhymed line as a singleton BLOCK, so ABXB and ABCB are the "
              f"same partition; the spine disagreed with it silently until "
              f"2026-08-10, and declaring 24 lines of a 41-line lyric free "
              f"then mandated all 276 of their pairs and demanded that "
              f"'does' rhyme with 'heat'. The sonnet oracle cannot see this: "
              f"ABABCDCDEFEFGG contains no X.")


def test_transitivity_defect():
    print("\n4. the graph's self-consistency check (mutation M19)")
    # A ~ B ~ C, and A !~ C: a CHAINED SLANT, the structure
    # doctrine 2 says has no letter representation. Declaring all three one
    # class is therefore a defect the letter scheme cannot express, which is
    # the only thing this counter exists to say. Drawn (THE CHAIN above).
    lines = list(D.chain)
    res = check_scheme(LEX, lines, "AAA", DECL)
    edges = {p["endwords"]: ("+".join(p["relations"]), p["score"])
             for p in res["pair_scores"]}
    # THE ADMIT SET IS WHAT DECIDES, and that is the content of this
    # section since 2026-08-22 (doctrine 17). It read
    # `res["transitivity_defect_triangles"] == 1` under `DECL` — the DEFAULT
    # — with a detail explaining that the outer pair "clears the .75 scalar and
    # fails on the RELATION". That was true while the default admitted only
    # the two rhyme relations. The default now admits every relation the
    # taxonomy names, CONSONANCE among them, so the same three lines are a
    # COMPLETE triangle and 0 is the right answer.
    #
    # The claim worth pinning did not go away, it moved: one fixture, two
    # declarations, and the difference is entirely the declared door.
    # Asserting only the narrowed arm would hide that the default changed;
    # asserting only the default would drop the `admits` second-clause
    # exercise the section was built for. Both are here.
    check("under the DEFAULT door the triangle is COMPLETE — CONSONANCE is "
          "admitted, so the outer pair is a real edge and there is no defect",
          res["transitivity_defect_triangles"] == 0,
          f"{edges}; admit={Declaration().admit}")
    # SINCE 2026-09-22 THE SHIPPED NUCLEUS IS A LICENSED IDENTITY, under which
    # RHYME is (near-)transitive and none of these three pairs stands in it,
    # so the broken class is demonstrated under the SCALAR nucleus declared
    # beside the narrowed door: A~B and B~C are admitted there and A~C is
    # not.
    narrow = check_scheme(LEX, lines, "AAA", NARROW)
    check("...and NARROWING the door to the two rhyme relations (scalar "
          "nucleus declared) makes the same three lines a broken class "
          "again — the outer pair clears the .75 scalar and fails on the "
          "RELATION, which is `admits`'s second clause and the only thing "
          "this counter exists to say",
          narrow["transitivity_defect_triangles"] == 1,
          f"{ {p['endwords']: ('+'.join(p['relations']), round(p['score'], 3)) for p in narrow['pair_scores']} }"
          f"; admit=('RHYME', 'RIME_RICHE'). A counter that fired on "
          f"COMPLETE triangles instead would report a broken class as clean.")
    res2 = check_scheme(LEX, list(D.triangle), "AAA", DECL)
    check("a complete triangle is NOT a defect",
          res2["transitivity_defect_triangles"] == 0,
          str({p["endwords"]: "+".join(p["relations"])
               for p in res2["pair_scores"]}))


# ---------------------------------------------------------------------------
# 5. THE VALUE LAYER
# ---------------------------------------------------------------------------

def test_value_layer():
    print("\n5. identity is not rhyme, and the value flags are findings "
          "(mutations M26-M29)")
    # A pair stands in EVERY relation its sound supports: identity is also
    # rhyme, rime riche is also rhyme. What must hold is that each of
    # REPEAT and RIME_RICHE is IN the set exactly where identity says so.
    cat, sea, night = (rel(D.rhyme[0], D.rhyme[0]), rel(*D.same_sound),
                       rel(*D.rhyme))
    check("an identical word stands in REPEAT (and in RHYME beside it)",
          "REPEAT" in cat["relations"] and "RHYME" in cat["relations"],
          f"{sorted(cat['relations'])}. doctrine 3: REPEAT inverts by "
          "context -- a violation inside a verse, the requirement across "
          "chorus instances, licensed as radif. Without the check a "
          "self-rhyme stands in RHYME alone, scores 1.0 and wins.")
    check("same sound, different word stands in RIME_RICHE and RHYME, not "
          "REPEAT",
          "RIME_RICHE" in sea["relations"] and "RHYME" in sea["relations"]
          and "REPEAT" not in sea["relations"],
          f"{sorted(sea['relations'])}. the taxonomy has to be able to SAY "
          "it (doctrine 24)")
    check("a genuine rhyme stands in RHYME and in neither identity relation",
          "RHYME" in night["relations"]
          and not night["relations"] & {"REPEAT", "RIME_RICHE"},
          f"{sorted(night['relations'])}")
    check("the cliche pair is flagged",
          "cliche_pair" in rel(*D.cliche)["flags"],
          "doctrine 9: passing the band by reaching for a pair of the "
          "cliche table is the slop direction, and revise.py's modal "
          "exclusion is built on it")
    check("the shared-suffix stem check fires",
          any(f.startswith("shared_suffix") for f in
              rel(*D.ing)["flags"]),
          "grammatical rather than phonetic rhyme")
    check("...and does NOT fire where the stem is not a word",
          not any(f.startswith("shared_suffix") for f in
                  rel(*D.er)["flags"]),
          "-er/-ed/-es/-s only count on real stems: what is left of these "
          "two words without -er is not in the known-word list, so this is "
          "a phonetic rhyme and not a grammatical one. (A pair whose stems "
          "both appear in that list DOES fire -- which is the rule working, "
          "not failing.)")


# ---------------------------------------------------------------------------
# 6. INGESTION
# ---------------------------------------------------------------------------

def test_ingestion():
    print("\n6. reading a line into words (mutations M22, M24)")
    # Drawn: a line of letters whose last word has U+2019 before its d.
    curly = [w.replace("\u2019", "'") for w in D.curly.split()]
    check("U+2019 is normalised wherever a word is extracted",
          line_tokens(D.curly) == curly,
          f"got {line_tokens(D.curly)}. Doctrine 26: the "
          f"matrix fitter's endword() did not, such a word split, the "
          f"bare letter 'd' became an end word 75 times, 9.2% of the "
          f"training pairs were corrupted and two of eight registered "
          f"predictions flipped verdict.")
    # A word the dictionary spells with an opening apostrophe, written here
    # with U+2018 in its place, and one more drawn word after it.
    opened = f"\u2018{D.elided[1:]} {D.rhyme[0]}"
    check("U+2018 too", line_tokens(opened) == [D.elided, D.rhyme[0]],
          str(line_tokens(opened)))
    check("the end word is the line's LAST token",
          raw_final_token(D.curly) == curly[-1])
    check("...even when the dictionary cannot read it",
          raw_final_token(D.unread_line) == D.unread,
          "a path that takes the last word the DICTIONARY could read reports "
          "the rhyme word as the word before it. Measured at 5.14% of song "
          "lines before it was fixed.")
    check("parentheticals are not words",
          raw_final_token(f"{D.plain} ({D.rhyme[1]})") == D.plain.split()[-1])


if __name__ == "__main__":
    # THE QUICK SECTIONS FIRST, AND A FAILURE THERE ENDS THE RUN (2026-10-02).
    # The headline runs the whole 152-sonnet battery, and under M18 (every
    # UNRELATED pair mandated) that is ~12,800 mandated pairs, each failing
    # pair searched over its readings: past the mutation sweep's 600 s bound,
    # so the mutant read as a timeout and escalated to the whole tree.
    # Section 3 names M18 and answers in a second; the battery's counts
    # presuppose the mandate those sections pin, so it is not run over a
    # mandate they have already refused.
    for fn in (test_refusal_is_recorded_not_counted,
               test_scheme_mandate,
               test_transitivity_defect,
               test_value_layer,
               test_ingestion):
        fn()
    if FAILURES:
        print("=" * 70)
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        print("section 1 (the sonnet oracle's headline) was NOT run: the "
              "sections above refuse the structure its counts rest on")
        sys.exit(1)
    test_sonnet_oracle_headline()
    print("=" * 70)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all mutation-derived structure/value/ingestion regressions pass")
