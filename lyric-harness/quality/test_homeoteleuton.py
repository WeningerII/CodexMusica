#!/usr/bin/env python3
"""Regressions for the two-tier rhyme ban and the declared admit set.

THE OWNER'S RULE (2026-08-18), after hAIR/chAIR, stOVE/wOVE/cOVE and
sOWN/grOWN each passed the old top-6 modal cliff at rank 7-11 of the very
ranking that computed the cliff: tier 1, HOMEOTELEUTON — a partner on the
SAME SPELLED ENDING is the laziest class there is, ranked beneath every
frequency judgment and banned outright; tier 2, ~~the top `modal_exclusion`
most-predictable of the DIFFERENTLY-SPELLED remainder~~ AT MOST
`modal_exclusion` of the DIFFERENTLY-SPELLED remainder, the most predictable
of those the song table has seen realised as the call's rhyme partner
(EVIDENCE-GATED since 2026-09-24, `MISSING.md` M-310; accepted by the owner
2026-09-25). And the
counterweight that keeps the ban from closing rhyme classes:
`Declaration.admit`, the declared widening of what satisfies a mandate,
backed by the repo's own count — 601 surveyed structures, ~116 canonical,
49 named by the engine, and a door that admitted 2.

Sections:
  1  spelled_rime — the declared orthographic-rime function, by table
  2  the two tiers compose — class banned wholesale, frequency over the
     remainder, offers exclude both (menu and verdict cannot disagree)
  3  the pair verdicts — HOMEOTELEUTON by spelling, MODAL_RHYME by tier 2,
     silence for a pair clean under both
  4  the pursuit is mandatory — HOMEOTELEUTON joins MODAL_RHYME
  5  the admit coordinate — default byte-identical, declared widening
     admits on the scalar, refusals at declaration time
  6  tier 2 is EVIDENCE-GATED (M-310) — no zero-evidence word in any head,
     every MODAL_RHYME names a realised count above zero, and an empty
     head says which cause emptied it

Run: python3 quality/test_homeoteleuton.py
"""

import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from lyric_harness import (ADMITTABLE_RELATIONS, Declaration,  # noqa: E402
                           check_scheme, Lexicon, spelled_rime)
from quality.loop import MANDATORY_PURSUE  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402
from quality import frequency as FREQ  # noqa: E402
from quality.revise import (RHYME_FINDINGS, ReviseDeclaration,  # noqa: E402
                            Reviser)

FAILURES = []

# THE OWNER'S RULE (2026-12-01): no typed song text in a test. Every line,
# word and pair below is drawn by seed from the song collection through
# `quality/corpus_lines.py`; a failing check prints the seed it drew with, so
# `LYRIC_DRAW_SEED=<n> python3 quality/test_homeoteleuton.py` replays it.
# Where a check needs the ENGINE's own judgement and not the dictionary's
# (a pair "that holds", a pair in a score band), several candidates are drawn
# and the first the engine accepts is taken, and the comment says so.

#: Sung lines for the pair tests: short, plain, every word readable.
LINE = CL.filter_from(words="3-10", max_chars=70, letters=True,
                      is_readable=True)


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if not cond:
        detail = f"{detail}  [LYRIC_DRAW_SEED={CL.seed()}]"
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def last_word(line):
    return CL.words_of(line)[-1]


def _one_syllable(w):
    return CL.syllables(w) == 1


def _last_group(w):
    """The declared bare rule, stated independently of the engine: the
    spelling from the last vowel-letter run to the end (y is a vowel letter,
    w is not)."""
    return re.search(r"[aeiouy]+[^aeiouy]*$", w).group()


def test_spelled_rime():
    tag = "test_spelled_rime"
    print("\n1. spelled_rime — the declared orthographic rime, on drawn words")

    def drawn(sub, n, shape, syllables=1):
        return [d["word"] for d in CL.draw_words(
            n, f"{tag}/{sub}",
            where=lambda w: re.fullmatch(shape, w) is not None
            and CL.syllables(w) == syllables)]

    def wrong(words, expect):
        return [(w, expect(w), spelled_rime(w)) for w in words
                if spelled_rime(w) != expect(w)]

    # ~~a table of 19 typed words~~ REPLACED 2026-12-02: each row of that
    # table argued one rule, so each rule is now asked of words drawn by seed
    # that wear it, against the rule stated here independently.
    plain = drawn("plain", 8, r"[^aeiouy]*[aeiouy]+[^aeiouy]+")
    bad = wrong(plain, _last_group)
    check("the rime of a one-group word is its spelling from the vowel "
          "letters to the end — on eight words drawn by seed",
          not bad, bad or plain)
    silent_e = drawn("silent_e", 8, r"[^aeiouy]+[aeiou][^aeiouy]e")
    bad = wrong(silent_e, lambda w: w[-3:])
    check("a silent final e folds into the rime, never a group of its own "
          "(vowel, consonant, e) — on eight words drawn by seed",
          not bad, bad or silent_e)
    folded = drawn("silent_e_after_group", 8, r"[a-z]*[aeiouy]{2,}[^aeiouy]e",
                   syllables=1)
    bad = wrong(folded, lambda w: re.search(
        r"[aeiouy]+[^aeiouy]e$", w).group())
    check("...and the fold keeps a whole vowel-letter run before its "
          "consonant — on eight words drawn by seed",
          not bad, bad or folded)
    y_vowel = drawn("y_vowel", 8, r"[^aeiouy]+[aeiou]?y")
    bad = wrong(y_vowel, _last_group)
    check("y is a vowel letter: a word ending in y keeps it in the rime, "
          "and one whose only vowel is y has a rime — on eight words drawn "
          "by seed", not bad and all(spelled_rime(w).endswith("y")
                                     for w in y_vowel), bad or y_vowel)
    w_cons = drawn("w_consonant", 8, r"w[aeiou][^aeiouy]+")
    bad = wrong(w_cons, lambda w: w[1:])
    check("w is not a vowel letter: a word that opens on w has the w "
          "outside its rime — on eight words drawn by seed",
          not bad, bad or w_cons)
    suffixed = (drawn("suffix_ed", 4, r"[a-z]*[^aeiouy][aeiou][^aeiouy]ed")
                + drawn("suffix_ing", 4, r"[a-z]*[^aeiouy]ing", syllables=2))
    bad = wrong(suffixed, _last_group)
    check("an inflected word's rime is the suffix's own letters (-ed, -ing) "
          "— on four words of each drawn by seed", not bad, bad or suffixed)

    # ~~`spelled_rime("Chair,") == "air" and spelled_rime("'TWAS") == "as"`~~:
    # two typed words. The claim is that decoration never reaches the
    # letters, so it is asked of drawn words in four decorations.
    words = [d["word"] for d in CL.draw_words(
        12, f"{tag}/decorated", where=lambda w: re.fullmatch(r"[a-z]+", w)
        is not None)]
    off = []
    for w in words:
        for dressed in (w.capitalize() + ",", "'" + w.upper(),
                        '"' + w + '!"', "(" + w.title() + ")"):
            if spelled_rime(dressed) != spelled_rime(w) or not spelled_rime(w):
                off.append((dressed, spelled_rime(dressed), spelled_rime(w)))
    check("punctuation and case are stripped before the letters are read — "
          "twelve words drawn by seed, each in four decorations",
          not off, off or words)
    # Not song text: a token with no letter at all, and the empty string.
    check("a wordless token answers the empty string, never a crash",
          spelled_rime("123") == "" and spelled_rime("") == "")


def test_two_tiers_compose():
    print("\n2. the two tiers compose in the field (joint_field)")
    R = Reviser()
    k = R.rdecl.modal_exclusion
    # REPINNED 2026-11-22: every check in this section drew its call word by
    # hand (`hair`). The owner's rule is that a test's witnesses are drawn
    # by seed, so each check now draws its call words by seed from the song
    # table. What each check used to assert of `hair` is struck beside it.
    # REPINNED 2026-12-02: the shuffle (`Random(1)`) is now a draw of end
    # words from the song collection (`corpus_lines`), keyed by the run's
    # seed, kept where the engine's song table has the word as a call.
    table = set(FREQ.LAYER._song_tables(FREQ.LAYER.source_for("eng-song"))[1])
    calls = [d["word"] for d in CL.draw_words(
        600, "test_two_tiers_compose/calls", where=lambda w: w in table)]

    def same_class(call):
        """-> the call's field members on its own spelled ending: the coarse
        ones, and the pending ones `_member` admits."""
        # REPINNED 2026-12-02: ~~`R._spelled_rime(w) == R._spelled_rime(call)`~~
        # — tier 1 is `_same_spelled_ending` since 2026-11-23 (sections 6 and
        # 7 say so), which also reads a word's other stress readings. A
        # call word drawn by seed that is stressed two ways showed the old
        # predicate short of the ban's own.
        coarse, pending = R._field_split(call)
        low = call.lower()
        return ({w for w in coarse
                 if w != low and R._same_spelled_ending(w, call)}
                | {w for w in pending if w != low
                   and R._same_spelled_ending(w, call)
                   and R._member(call, w)})

    # TIER 1. ~~`{"chair", "stair", "despair", "affair"} <= fs` for
    # `hair`~~. Five call words whose spelled-ending class in the field has
    # more than one member; every member is forbidden, whatever its rank.
    t1, t1_wrong, fields = [], [], {}
    for call in calls:
        cls = same_class(call)
        if len(cls) <= 1:
            continue
        offered, forbidden = R.modal_field(call)
        fields[call] = (offered, forbidden, cls)
        t1.append(call)
        if not cls <= set(forbidden):
            t1_wrong.append((call, sorted(cls - set(forbidden))[:8]))
        if len(t1) == 5:
            break
    check("TIER 1: every same-spelled partner in the field is forbidden, "
          "whatever its rank — on five call words drawn by seed whose "
          "spelled-ending class has more than one member",
          len(t1) == 5 and not t1_wrong,
          t1_wrong or [(c, len(fields[c][2])) for c in t1])

    # TIER 2. ~~`"prayer" in fs` for `hair`~~ (owner's ruling 2026-11-22:
    # tier 2 bans at most the top 3 differently-spelled partners, ~~6~~ 3;
    # `prayer` is fifth for `hair` and now offered). Five call words whose
    # partner ranking runs past the cut; the differently-spelled words each
    # field forbids are exactly the first `modal_exclusion` of that ranking.
    whole = Reviser(lex=R.lex, rdecl=ReviseDeclaration(modal_exclusion=10 ** 6))
    t2, t2_wrong = [], []
    for call in calls:
        ranking = whole.modal_head_evidenced(call)
        if len(ranking) <= k:
            continue
        if call not in fields:
            offered, forbidden = R.modal_field(call)
            fields[call] = (offered, forbidden, same_class(call))
        forb = fields[call][1]
        tier2 = {w for w in forb if not R._same_spelled_ending(w, call)}
        t2.append(call)
        if tier2 != set(ranking[:k]):
            t2_wrong.append((call, sorted(tier2), ranking[:k]))
        if len(t2) == 5:
            break
    check("TIER 2 digs into the DIFFERENTLY-spelled remainder — on five call "
          f"words drawn by seed, the field forbids exactly the first {k} of "
          "each one's partner ranking", len(t2) == 5 and not t2_wrong,
          t2_wrong or t2)

    # THE TWO COMPOSE. ~~`len(fs) > 6` for `hair`, "the ban is deeper than
    # the old six"~~: the claim was that tier 1 has no cap. On the tier-1
    # draws, the banned list is the whole spelled-ending class plus the
    # tier-2 head and nothing else, and at least one of them bans more
    # than `modal_exclusion` words.
    comp_wrong, longest = [], 0
    for call in t1:
        _o, forb, cls = fields[call]
        head = set(R.modal_head_evidenced(call))
        if set(forb) != cls | head:
            comp_wrong.append((call, sorted(set(forb) ^ (cls | head))[:8]))
        longest = max(longest, len(forb))
    check(f"...and the ban is deeper than {k}: the class plus the tier-2 head "
          "and nothing else, so tier 1 has no cap",
          t1 and not comp_wrong and longest > k,
          comp_wrong or f"longest banned list {longest}")

    # THE OFFERS. ~~the same three conditions for `hair` alone~~. On every
    # word drawn above: something is offered, no offered word shares the
    # call's spelled ending, and nothing banned is offered.
    # FIXED 2026-09-24: the same-spelled test here used the BARE
    # `spelled_rime` (last vowel group), which `spelled_rime`'s own docstring
    # says over-reaches on a word not stressed on its last group. The ban and
    # the pair verdict both read `Reviser._spelled_rime`, anchored at the
    # rhyming (primary-stressed) syllable: `wheelchair` is -eelchair and
    # `alistair` -alistair there, NOT -air, so they are not homeoteleuton
    # with `hair` and the grade files nothing on them. The N-relation model
    # (#375) reshuffled the offer so these words now reach it, which exposed
    # the test's predicate differing from the verdict's. The check now asks
    # the verdict's predicate, so "the menu and the verdict cannot disagree"
    # is literally what it tests.
    off_wrong = []
    for call, (offered, forbidden, _cls) in fields.items():
        same = [w for w in offered if R._same_spelled_ending(w, call)]
        clash = sorted(set(offered) & set(forbidden))
        if not offered or same or clash:
            off_wrong.append((call, len(offered), same, clash))
    check("the OFFERS exclude both tiers — no same-spelled word, nothing "
          "forbidden: the menu and the verdict cannot disagree, on every "
          "word drawn above", fields and not off_wrong,
          off_wrong or f"{len(fields)} call words")


def rhyme_material(R, tag, n):
    """-> (same, diff) from n drawn line pairs whose last words rhyme by the
    pronouncing dictionary: `same` maps (rhyme key, spelled rime) to
    {last word: line} over the pairs spelled alike, `diff` lists the pairs
    spelled differently. The spelling is the engine's own `_spelled_rime`
    and `_same_spelled_ending`, the predicates the ban reads."""
    same, diff = {}, []
    for a, b in CL.draw_pairs(n, tag, "rhyme", where=LINE):
        wa, wb = last_word(a), last_word(b)
        ra, rb = R._spelled_rime(wa), R._spelled_rime(wb)
        if ra == rb:
            bucket = same.setdefault((CL.end_key(a, "rhyme"), ra), {})
            bucket.setdefault(wa, a)
            bucket.setdefault(wb, b)
        elif not (R._same_spelled_ending(wa, wb)
                  or R._same_spelled_ending(wb, wa)):
            diff.append((a, b))
    return same, diff


def holds(found):
    """-> True when every mandated pair of an `inspect` result is satisfied."""
    return all(not v["why"] for v in found["grade"]["verdicts"])


def codes_filed(found):
    """-> {(line, line, ...): code} for the two codes this file is about."""
    out = {}
    for fs in found["per_line"].values():
        for f in fs:
            if f.code in ("HOMEOTELEUTON", "MODAL_RHYME"):
                out[tuple(f.locations)] = f.code
    return out


def test_pair_verdicts():
    tag = "test_pair_verdicts"
    print("\n3. the pair verdicts — each tier catches its own class")
    R = Reviser()
    rng = random.Random(f"{CL.seed()}/{tag}")
    same, diff = rhyme_material(R, tag, 1500)
    triples = sorted(k for k, v in same.items() if len(v) >= 3)
    twos = sorted(k for k, v in same.items() if len(v) >= 2)
    rng.shuffle(triples)
    check("the draw holds material for the groups: same-spelled rhyme "
          "classes of three and of two, and differently-spelled pairs",
          triples and len(twos) >= 2 and len(diff) >= 12,
          (len(triples), len(twos), len(diff)))
    # THE GROUPS: lines 1-3 one same-spelled class,
    # lines 4-5 another, lines 6-7 a rhyme spelled differently (each group
    # was typed words until 2026-12-02). The lines are drawn; whether a drawn group
    # HOLDS is the engine's judgement, so candidates are drawn and the first
    # whose every mandated pair the engine finds satisfied is taken, which is
    # the premise of the check below (a pair that holds is never charged).
    found, draft, taken, tries = None, None, None, 0
    for kt in triples[:12]:
        tries += 1
        kb = rng.choice([k for k in twos if k != kt])
        c = rng.choice(diff)
        lines_a = [l for _w, l in rng.sample(sorted(same[kt].items()), 3)]
        lines_b = [l for _w, l in rng.sample(sorted(same[kb].items()), 2)]
        cand = lines_a + lines_b + list(c)
        got = R.inspect(cand, mandate=[[1, 2, 3], [4, 5], [6, 7]])
        if holds(got):
            found, draft, taken = got, cand, (lines_a, lines_b, c)
            break
    check("the engine accepts a drawn draft: three same-spelled rhymes, two "
          "more, and one differently spelled pair all hold",
          found is not None, f"{tries} candidates tried")
    codes = codes_filed(found) if found else {"no draft": "-"}
    # NO BAN ON A PAIR THAT PASSES (2026-10-27, D6 on #519). These three
    # groups all hold; until today inspect() filed HOMEOTELEUTON on
    # hair/chair and cove/wove and MODAL_RHYME on hair/prayer, telling the
    # writer to change a word its group had already satisfied.
    check("no pair that holds is charged a predictability or same-spelling "
          "note: inspect() files neither code on any of these groups",
          found is not None and not codes, (codes, draft))
    # ~~one typed differently-spelled pair files no MODAL_RHYME~~. Eight such pairs are drawn and inspected together; the ones the
    # engine finds satisfied are the ones the claim is about.
    pairs8 = diff[:8]
    flat = [l for pr in pairs8 for l in pr]
    got8 = R.inspect(flat, mandate=[[2 * i + 1, 2 * i + 2] for i in range(8)])
    held = {tuple(v["lines"]) for v in got8["grade"]["verdicts"]
            if not v["why"]}
    modal = [loc for loc, code in codes_filed(got8).items()
             if code == "MODAL_RHYME" and tuple(loc) in held]
    check("differently-spelled pairs that hold file no MODAL_RHYME either — "
          "on the pairs the engine finds satisfied among eight drawn",
          len(held) >= 3 and not modal,
          (len(held), modal) if modal or len(held) < 3 else
          f"{len(held)} of 8 pairs hold, none charged")
    check("a differently-spelled pair carries NEITHER code — its spelling "
          "differs and it is below the frequency tier: silence still means "
          "clean",
          found is not None and (6, 7) not in codes
          and R._spelled_rime(last_word(taken[2][0]))
          != R._spelled_rime(last_word(taken[2][1])), codes)
    check("HOMEOTELEUTON is a RHYME_FINDING, so a briefed line gets a "
          "candidate field to fix it with", "HOMEOTELEUTON" in RHYME_FINDINGS)
    # THE STRESS ANCHOR — found the day the ban shipped, by a fixture:
    # anchored at the LAST vowel group, silver/deliver shared '-er' and the
    # whole feminine -er rhyme space was one banned class — the "closing
    # rhyme classes" the owner ruled out. The approved definition anchors
    # at the RHYMING syllable (the comparator's own last-primary-stress
    # rule), where silver/deliver spell 'ilver'/'iver' and stay a real
    # rhyme, while singing/ringing still share 'inging' and stay banned.
    # The two typed word pairs are now words drawn by seed, each against a
    # spelling stated here from the letters.
    cons = "bcdfghjklmnprstvwxz"

    def stressed_first_er(w):
        ph = CL.cmudict().get(w)
        return (re.fullmatch(f"[{cons}]{{1,2}}[aeiou][{cons}]{{1,3}}er", w)
                is not None and CL.syllables(w) == 2 and ph is not None
                and [p[-1] for p in ph if p[-1].isdigit()] == ["1", "0"])

    def from_stress(w):
        return w[re.match(r"[^aeiouy]*", w).end():]

    er_pairs = [p for p in CL.draw_word_pairs(
        60, f"{tag}/stress_er", "none", where=stressed_first_er)
        if from_stress(p[0]) != from_stress(p[1])][:6]
    er_bad = [(a, b, R._spelled_rime(a), R._spelled_rime(b))
              for a, b in er_pairs
              if (R._spelled_rime(a), R._spelled_rime(b))
              != (from_stress(a), from_stress(b))
              or R._spelled_rime(a) == R._spelled_rime(b)
              or "er" in (R._spelled_rime(a), R._spelled_rime(b))]
    check("the rime anchors at the STRESSED syllable — pairs of -er words "
          "stressed on the first syllable and rhyming nowhere are DISTINCT "
          "(spelled from the stressed vowel), not one banned -er class",
          len(er_pairs) >= 3 and not er_bad, er_bad or er_pairs)

    def ing_word(w):
        ph = CL.cmudict().get(w)
        return (re.fullmatch(r"[a-z]*[^aeiouy]ing", w) is not None
                and CL.syllables(w) == 2 and CL.syllables(w[:-3]) == 1
                and ph is not None
                and [p[-1] for p in ph if p[-1].isdigit()] == ["1", "0"])

    ing_pairs = [p for p in CL.draw_word_pairs(
        120, f"{tag}/stress_ing", "rhyme", where=ing_word)
        if _last_group(p[0][:-3]) == _last_group(p[1][:-3])][:6]
    ing_bad = [(a, b, R._spelled_rime(a), R._spelled_rime(b))
               for a, b in ing_pairs
               if not (R._spelled_rime(a) == R._spelled_rime(b)
                       == _last_group(a[:-3]) + "ing")]
    check("...and the anchor does not weaken the ban where the stress IS "
          "the last group: -ing pairs spelled alike from the stressed vowel "
          "still share that whole ending, still banned",
          len(ing_pairs) >= 3 and not ing_bad, ing_bad or ing_pairs)
    # THE BAN STAYS AND ITS ADVICE IS GONE (#671 A13): the finding a writer
    # is quoted carries the code, the pair and the spelled rime, and no
    # adjective or "reach for" steer. The words are those of the
    # drawn two-line group above, a same-spelled rhyme (~~typed pair~~).
    wa, wb = (last_word(l) for l in taken[1]) if taken else ("", "")
    rime = R._spelled_rime(wa)
    ban = R.earned_pair_ban({"why": None, "relations": ["PERFECT"],
                             "lines": (1, 3), "endwords": (wa, wb),
                             "label": "A"})
    plain = lambda w: w.replace("'", "")  # noqa: E731
    check("a same-spelled rhyme is still HOMEOTELEUTON, and its message and "
          "evidence state the measurement only",
          ban is not None and ban.code == "HOMEOTELEUTON"
          and plain(wa).endswith(rime) and plain(wb).endswith(rime)
          and ban.evidence == f"spelled rime '{rime}' on both sides."
          and f"'{wa}'/'{wb}'" in ban.message
          and "laziest" not in ban.message and "reach for" not in ban.evidence,
          ban and (ban.message, ban.evidence, wa, wb, rime))


def test_pursuit_is_mandatory():
    print("\n4. ~~the pursuit is mandatory — the class ban cannot be waited "
          "out~~ ENDED 2026-10-04 (owner's ruling): the ban is reported, "
          "not pursued")
    # ~~HOMEOTELEUTON is in MANDATORY_PURSUE beside MODAL_RHYME —
    # additive-only, no declaration can remove it~~ — REPINNED 2026-10-04:
    # the owner emptied the pursue set; sections 1-3 still pin the ban itself.
    check("HOMEOTELEUTON holds no line open: MANDATORY_PURSUE is empty",
          "HOMEOTELEUTON" not in MANDATORY_PURSUE
          and MANDATORY_PURSUE == frozenset(),
          sorted(MANDATORY_PURSUE))


def test_the_admit_coordinate():
    tag = "test_the_admit_coordinate"
    print("\n5. the admit coordinate — ~~widening is BY DECLARATION, never "
          "by default~~ the default admits all four; NARROWING is the "
          "declared move (2026-08-22)")
    lex = Lexicon()
    near = ("RHYME", "RIME_RICHE", "ASSONANCE")
    cuts82 = {"ASSONANCE": 0.82, "CONSONANCE": 0.75}

    def refusals(draft, **kw):
        out = check_scheme(lex, draft, "AA", Declaration(**kw))
        return [x for x in out["violations"] if x[0] == 1 and x[1] == 2]

    # THE PAIRS ARE DRAWN, THE BAND IS THE ENGINE'S. A pair that stands only
    # in a near relation, at a scalar between the shipped ASSONANCE cut and
    # the superseded one, is what the checks below need, and which drawn
    # pair that is can only be told by scoring it. So assonance pairs are
    # drawn (dictionary vowels, not the judge) and scored in order; the first
    # pair the engine REFUSES under a declared 0.82 cut with the near
    # relation named, and the first the declared door admits where the
    # narrow door refuses, are taken (~~two typed pairs~~).
    mid = above = None
    scored = 0
    for pair in CL.draw_pairs(400, tag, "assonance", where=LINE):
        pair = list(pair)
        scored += 1
        wide_priced = refusals(pair, admit=near, theta_by_relation=cuts82)
        if mid is None and wide_priced:
            m = re.search(r"ASSONANCE (\d\.\d+) < 0\.82", wide_priced[0][3])
            if m and 0.75 <= float(m.group(1)) < 0.82:
                mid = (pair, m.group(1))
        elif (above is None and not wide_priced
              and refusals(pair, admit=("RHYME", "RIME_RICHE"))):
            above = pair
        if mid and above:
            break
    check("the draw holds a pair in the priced band and one above it",
          mid is not None and above is not None,
          f"{scored} pairs scored; band {mid}; above {above}")
    def band_checks(draft, score, above):
        # ~~Default: violation.~~ SUPERSEDED 2026-08-22 (doctrine 17 — the old
        # value stays visible). This check used to read "DEFAULT is
        # byte-identical to the old world: a pair typed ASSONANCE violates", and
        # it PASSED, which is how a default that charged a TYPED sonic
        # relation as a violation survived every suite: the pin asserted the
        # defect. The band names this pair ASSONANCE (doctrines 3/24 — the band
        # RELABELS rather than rejects) and the mandate layer then said that
        # name satisfied nothing. One repository, two opposite answers, one
        # pair. The door now admits every relation the vocabulary admits.
        strict = refusals(draft)
        check("DEFAULT now SATISFIES a pair the band typed ASSONANCE — and the "
              "door no longer contradicts the band "
              "(~~violates as ASSONANCE, refusal naming the declared door~~)",
              not strict, (strict, draft))
        wide = refusals(draft, admit=near)
        # ~~"DECLARED admit=ASSONANCE: the same pair SATISFIES on its scalar"~~
        # REPINNED 2026-09-02 (doctrine 17, and the superseded assertion stays
        # visible because it is the thing that moved). `MISSING.md` M-138's
        # pricing gave ASSONANCE its own cut at 0.82, and a pair in the band
        # between 0.75 and 0.82 — ~~a typed pair scored 0.772~~ — so the pair
        # that used to demonstrate the declared move now
        # demonstrates its PRICE. THE CLAIM IS NOT WEAKENED AND IS PROVEN BELOW
        # ON A PAIR ABOVE THE CUT: a near relation is still a first-class
        # declared move, and what changed is the SCALAR it is judged at.
        #
        # WHY THE PRICED CUT APPLIES TO A DECLARED DOOR AT ALL, since this is a
        # ruling and not an accident: `admit` and `theta_by_relation` are two
        # coordinates, and this caller declared the first. A caller wanting the
        # pre-pricing scalar declares the second — `theta_by_relation={}` — and
        # gets exactly the old behaviour by SAYING SO, which is the narrowing
        # direction this file keeps available on every door. The third check
        # below is that escape, asserted rather than promised.
        #
        # REPINNED AGAIN 2026-09-24 (doctrine 17): the N-relation model (#375)
        # RE-ADOPTED ASSONANCE at ~~0.82~~ 0.75 -- under the licensed nucleus a
        # pair stands in ASSONANCE only on an identical stressed vowel, and
        # `quality/near_relation_pricing.py --check` re-derives 0.75 as the
        # smallest cut under 2x the canon arm in all four cells. A pair in the
        # band clears the re-priced cut, so on the shipped declaration it
        # SATISFIES the declared door again. The PRICE is still demonstrated,
        # on the same pair, by declaring the superseded 0.82 cut: the refusal
        # still names the relation and the cut, which is what shows the door
        # reads `theta_by_relation` rather than skipping the calibration.
        check("DECLARED admit=ASSONANCE: a pair scored in the band between the "
              "re-priced ASSONANCE cut 0.75 and the old 0.82 SATISFIES "
              "(~~REFUSED at 0.82~~, #375 re-adoption 2026-09-23)",
              not wide, (wide, draft, score))
        vp = refusals(draft, admit=near, theta_by_relation=cuts82)
        check("...and under a DECLARED 0.82 ASSONANCE cut the same pair is "
              "REFUSED and the refusal names it — the declared door is not a "
              "licence to skip the calibration (M-138)",
              len(vp) == 1 and f"ASSONANCE {score} < 0.82" in vp[0][3],
              (vp, draft))
        # THE CLAIM ITSELF, ON A PAIR THE CUT ADMITS. Without this the section
        # would assert only what the pricing REFUSES and would pass on a tree
        # where declaring a near relation had stopped working altogether.
        v2 = refusals(above, admit=near)
        check("DECLARED admit=ASSONANCE: a pair above the 0.82 cut and the 0.75 "
              "one SATISFIES — the near relation is STILL a first-class "
              "declared move (the narrow door refuses the same pair)",
              not v2 and refusals(above, admit=("RHYME", "RIME_RICHE")),
              (v2, above))
        # AND THE ESCAPE HATCH IS REACHABLE: the same refused pair, same
        # declared door, with the pricing declared away.
        v3 = refusals(draft, admit=near, theta_by_relation={})
        check("theta_by_relation={} restores the pre-pricing scalar exactly — "
              "the band pair satisfies again, so the cut is a DECLARED "
              "coordinate and not a new law",
              not v3, (v3, draft))

    if mid is not None and above is not None:
        band_checks(mid[0], mid[1], above)
    for kwargs, why in ((dict(admit=("RHYME", "PROEST")),
                         "an unknown relation refuses AT DECLARATION time"),
                        (dict(admit=("ASSONANCE",)),
                         "near-only refuses — that is not a rhyme mandate")):
        try:
            Declaration(**kwargs)
            check(why, False, "no refusal raised")
        except ValueError as e:
            check(why, "admit" in str(e), str(e)[:60])
    # PROMOTED_RHYME joined 2026-09-22 (the N-relation model): rhyme on a
    # PROMOTED final syllable is its own relation, not RHYME.
    check("the admittable vocabulary is the taxonomy's named pair set, "
          "REPEAT deliberately absent (identity has its own licence)",
          ADMITTABLE_RELATIONS == {"RHYME", "RIME_RICHE", "PROMOTED_RHYME",
                                   "ASSONANCE", "CONSONANCE"}
          and "REPEAT" not in ADMITTABLE_RELATIONS)




def test_the_default_admits_everything_admittable():
    """THE DEFAULT IS PINNED, because prose did not hold it (doctrine 48).

    `Declaration.admit` sat at `("RHYME", "RIME_RICHE")` for four days after
    the migration that justified it was over, and this repository defended
    that default more than once while ALSO holding doctrines 3 and 24, which
    exist so the band RELABELS rather than rejects. `sun`/`much` is
    ASSONANCE -- a real sonic event with a name -- and the mandate layer was
    telling the writer it satisfied nothing.

    A preference that lives in a comment is followed exactly as often as
    someone remembers it. This is the check that remembers.
    """
    print("\n   the DEFAULT admit set")
    import lyric_harness as _LH
    check("the default admits EVERY admittable relation — a near relation "
          "the band has already TYPED is a sonic event this project exists "
          "to represent, and a default that charged it as a violation was "
          "one repository giving two opposite answers about one pair",
          set(_LH.Declaration().admit) == set(_LH.ADMITTABLE_RELATIONS),
          str(_LH.Declaration().admit))
    check("...and it DERIVES from `ADMITTABLE_RELATIONS` rather than "
          "restating it, so the default and the validator cannot drift "
          "(doctrine 1) — they were 2,000 lines apart and hand-typed until "
          "2026-08-22",
          tuple(sorted(_LH.ADMITTABLE_RELATIONS)) == _LH.Declaration().admit)
    check("NARROWING is still available and is the useful direction — a "
          "cell that genuinely wants perfect rhyme only declares it and "
          "gets exactly the old behaviour BY SAYING SO",
          _LH.Declaration(admit=("RHYME", "RIME_RICHE")).admit
          == ("RHYME", "RIME_RICHE"))
    try:
        _LH.Declaration(admit=("REPEAT",))
        check("REPEAT is still refused", False, "it was accepted")
    except ValueError:
        check("REPEAT is still REFUSED — identity has its own licence "
              "machinery and admitting it here would let a copied word "
              "satisfy a rhyme", True)


def table_classes(tag, n):
    """-> {"rich": [...], "thin": [...], "empty": [...]}: n words drawn by
    seed (last words of sung lines) sorted by how many partners the engine's
    song table holds for each as a call: rich (30 or more), thin (one to
    five), empty (none). The class is the engine's, the words the song
    collection's."""
    out = {"rich": [], "thin": [], "empty": []}
    for d in CL.draw_words(n, tag):
        w = d["word"]
        size = len(FREQ.LAYER.conditional("eng-song", w, scoring=FREQ.UNSEEN))
        if size >= 30:
            out["rich"].append(w)
        elif size == 0:
            out["empty"].append(w)
        elif size <= 5:
            out["thin"].append(w)
    return out


def test_tier_two_is_evidence_gated():
    """§6 — the gate as a MECHANISM, not a sentence (doctrine 48).

    THE DEFECT (`MISSING.md` M-310, found by `test_revise.py` §22 on PR
    #380). Tier 2 sorted the differently-spelled remainder on (song-corpus
    conditional count, global frequency rank) and took the first
    `modal_exclusion` members. Where the song table knew fewer partners
    than that, the global rank filled the rest, and the top of a global
    rank is function words: a thin call's head was a plaything, an
    everything and the commonest words of the language, with a real
    partner OFFERED, and MODAL_RHYME told a writer that one of them was
    among the six most-predictable answers to the call on zero
    observations. The gate (`Reviser._rank_field_compute`) admits a
    word to the head only when its conditional count is above zero.

    WHAT THIS PINS, each check on the grader's own objects, over calls
    drawn by seed from the song collection and sorted by the engine's own
    table (REPINNED 2026-12-02: ~~five typed call words~~):
      - no word in a tier-2 head has a zero conditional, over calls whose
        tables are rich, thin and empty, and no head is longer than
        `modal_exclusion`;
      - tier 1 is untouched: an empty table still bans the same-spelled
        class;
      - a satisfied pair whose partner the table never saw answer the call
        files NO MODAL_RHYME (it did at `f58ecf59`), and every MODAL_RHYME a
        pair does file names a realised count above zero;
      - a real brief carries no word lists.
    `quality/mutate.py`'s QR8 deletes the gate condition; this section and
    `test_revise.py` §22 are its detectors."""
    tag = "test_tier_two_is_evidence_gated"
    import re as _re
    print("\n6. tier 2 is EVIDENCE-GATED (M-310) — the head holds only "
          "partners the song table has seen answer the call")
    R = Reviser()
    k = R.rdecl.modal_exclusion
    classes = table_classes(f"{tag}/calls", 500)
    calls = classes["rich"][:2] + classes["thin"][:2] + classes["empty"][:2]
    check("the draw holds calls with rich, thin and empty tables",
          len(classes["rich"]) >= 2 and len(classes["thin"]) >= 2
          and len(classes["empty"]) >= 2,
          {c: len(v) for c, v in classes.items()})
    rows, zero, over = [], [], []
    for call in calls:
        cond = FREQ.LAYER.conditional("eng-song", call, scoring=FREQ.UNSEEN)
        head = R.modal_head(call)
        # REPINNED 2026-11-23: ~~`R._spelled_rime(w) != rc`~~ — tier 1 is
        # now `_same_spelled_ending`, which also reads a word's other stress
        # readings, so the split here asks the ban's own question.
        t2 = [w for w in head if not R._same_spelled_ending(w, call)]
        rows.append(f"tier2 {[(w, cond.get(w, 0)) for w in t2]}, "
                    f"tier1 {len(head) - len(t2)}")
        zero.extend((call, w) for w in t2 if cond.get(w, 0) <= 0)
        if len(t2) > k:
            over.append((call, len(t2)))
    check("no tier-2 head holds a word the song table has never seen "
          "answer its call, and none is longer than `modal_exclusion`",
          not zero and not over, "; ".join(rows)
          + (f". ZERO-EVIDENCE IN HEAD: {zero}" if zero else "")
          + (f". OVER k={k}: {over}" if over else ""))
    # ~~a typed call's head no longer bans four typed function words~~: the commonest words
    # the global-frequency backoff used to put in a head. Asked of each drawn
    # call with a thin or empty table: the four commonest words of its field
    # that the table never saw answer it (and that are not its own
    # same-spelled class) are in no head.
    backoff, leaked = {}, []
    for call in classes["thin"][:3] + classes["empty"][:3]:
        cond = FREQ.LAYER.conditional("eng-song", call, scoring=FREQ.UNSEEN)
        coarse, pending = R._field_split(call)
        field = [w for w in list(coarse) + list(pending)
                 if cond.get(w, 0) <= 0 and w in R.lex.freq_rank
                 and not R._same_spelled_ending(w, call)]
        top = sorted(field, key=lambda w: R.lex.freq_rank[w])[:4]
        backoff[call] = top
        leaked.extend((call, w) for w in top if w in set(R.modal_head(call)))
    check("a thin call's head no longer bans the commonest words of its "
          "field — the function words the global-frequency backoff put "
          "there — on thin and empty calls drawn by seed",
          sum(len(t) == 4 for t in backoff.values()) >= 3 and not leaked,
          leaked or backoff)
    # ~~a typed call with no realised partner keeps its same-spelled class
    # banned outright~~: empty-table calls with a class.
    classed = [(c, R.modal_head(c)) for c in classes["empty"][:6]]
    classed = [(c, h) for c, h in classed if h]
    check("TIER 1 IS UNTOUCHED: a call with no realised partner at all "
          "still has its same-spelled class banned outright — on empty-table "
          "calls drawn by seed",
          classed and all(not FREQ.LAYER.conditional(
              "eng-song", c, scoring=FREQ.UNSEEN)
              and all(R._same_spelled_ending(w, c) for w in h)
              for c, h in classed),
          [(c, len(h), h[:4]) for c, h in classed])

    def modal_counts(found):
        out = []
        for fs in found["per_line"].values():
            for f in fs:
                if f.code == "MODAL_RHYME":
                    out.append((f.message, [int(n) for n in _re.findall(
                        r"realised as its rhyme partner (\d+) time",
                        f.evidence)]))
        return out
    # ~~a typed SATISFIED pair~~: a pair the engine finds satisfied
    # whose partner the table never saw answer the call word. Drawn
    # assonance pairs are taken in order while their second word has no
    # count under the first (the table's, not the judge's).
    cand = []
    for a, b in CL.draw_pairs(120, f"{tag}/unseen_partner", "assonance",
                              where=LINE):
        seen = FREQ.LAYER.conditional("eng-song", last_word(a),
                                      scoring=FREQ.UNSEEN)
        if seen.get(last_word(b), 0) <= 0:
            cand.append((a, b))
        if len(cand) == 8:
            break
    flat = [l for pr in cand for l in pr]
    it = R.inspect(flat, mandate=[[2 * i + 1, 2 * i + 2]
                                  for i in range(len(cand))])
    it_ok = {tuple(v["lines"]) for v in it["grade"]["verdicts"]
             if not v["why"]}
    on_ok = [loc for loc, code in codes_filed(it).items()
             if code == "MODAL_RHYME" and tuple(loc) in it_ok]
    check("a SATISFIED pair whose partner the table never saw answer its "
          "call files no MODAL_RHYME — at f58ecf59 one read \"one of the 6 "
          "most-predictable answers\" on zero observations — on the "
          "satisfied pairs among eight drawn",
          len(it_ok) >= 3 and not on_ok
          and all(n > 0 for _m, ns in modal_counts(it) for n in ns),
          f"{len(it_ok)} of {len(cand)} satisfied; MODAL_RHYME "
          f"{modal_counts(it)} on {on_ok}")
    # NO SYSTEM WORD LIST IN A BRIEF (2026-10-27, D6 on #519): until today
    # this brief carried a ranked offer and a FORBIDDEN head. The two lines
    # are drawn (~~two typed lines~~).
    # A brief exists only for a line whose pair does not hold, so the two
    # lines are drawn at random (not as a rhyming pair) and the first pairs
    # the engine files a brief for are taken.
    wrong, briefed = [], 0
    drawn_lines = CL.lines(24, f"{tag}/brief", where=LINE)
    for a, b in zip(drawn_lines[::2], drawn_lines[1::2]):
        b2 = [x for x in R.brief([a, b], [[1, 2]]) if x.line_no == 2]
        if not b2:
            continue
        b2 = b2[0]
        briefed += 1
        if (b2.field_computed or b2.candidates or b2.forbidden_modal
                or b2.forbidden_incumbent):
            wrong.append((a, b, b2.forbidden_modal, len(b2.candidates)))
        if briefed == 3:
            break
    check("a brief carries no word lists: no field computed, no offer, no "
          "FORBIDDEN head, no incumbent rule — on three briefed pairs of "
          "drawn lines", briefed == 3 and not wrong, wrong or briefed)


def test_evidenced_head_is_the_same_head():
    """`Reviser.modal_head_evidenced` answers the pair ban from the song
    table's own partners instead of from the whole field (2026-09-30: the
    full field made a 104-line grade take 14 minutes, past the connector's
    600 s deadline). It is only allowed to be FASTER: for every call it must
    name exactly the words `modal_head` names past tier 1, in the same
    order — rich tables, thin ones, empty ones, and the partners a real
    104-line draft binds. The calls are drawn by seed (REPINNED 2026-12-02,
    ~~fourteen typed words~~), sorted by the engine's own table."""
    tag = "test_evidenced_head_is_the_same_head"
    print("\n7. the evidenced head IS modal_head's tier 2, word for word")
    R = Reviser()
    classes = table_classes(f"{tag}/calls", 500)
    calls = (classes["rich"][:5] + classes["thin"][:5] + classes["empty"][:4])
    diff = []
    for call in calls:
        # REPINNED 2026-11-23: ~~`R._spelled_rime(w) != rc`~~ — the same
        # change as section 6.
        want = [w for w in R.modal_head(call)
                if not R._same_spelled_ending(w, call)]
        got = R.modal_head_evidenced(call)
        if got != want:
            diff.append((call, got, want))
    check("`modal_head_evidenced` == `modal_head` minus tier 1, in order, "
          f"over {len(calls)} calls (rich, thin and empty tables)",
          len(calls) == 14 and not diff, diff or f"{len(calls)} calls agree")


if __name__ == "__main__":
    for fn in (test_spelled_rime, test_two_tiers_compose,
               test_pair_verdicts, test_pursuit_is_mandatory,
               test_the_admit_coordinate,
               test_the_default_admits_everything_admittable,
               test_tier_two_is_evidence_gated,
               test_evidenced_head_is_the_same_head):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("no pair that holds is charged a ban; the taxonomy is the palette")
