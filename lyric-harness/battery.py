#!/usr/bin/env python3
"""Test battery for the Lyric Harness.
Oracle: forms are self-labeled (sonnet=ABABCDCDEFEFGG, limerick=AABBA).
Every violation is triaged to a layer: ingestion / projection / anchor /
comparator / band / structure. The disagreement log is the fitting corpus."""

import os
import re
import sys
from collections import Counter
from lyric_harness import (Lexicon, Declaration, check_scheme, infer_chains,
                           anchor, syllabify, score)

CORPUS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus")


def corpus_path(name):
    """Corpora live in corpus/. (The fall-back to the script directory "so an
    older layout still runs" was removed 2026-09-26: `corpus/sonnets.txt` and
    `corpus/whitman.txt` are tracked and no root copy exists, so the branch
    could only turn a missing corpus into a bare relative path.)"""
    return os.path.join(CORPUS, name)

lex = Lexicon()
decl = Declaration()

# ---------------------------------------------------------------- sonnets
def parse_sonnets(path):
    with open(path, encoding="utf-8") as source:
        text = source.read()
    # body between the first sonnet number and Gutenberg end matter
    lines = text.splitlines()
    sonnets, current = [], []
    in_body = False
    for ln in lines:
        s = ln.strip()
        if re.fullmatch(r"[IVXLC]+", s) or re.fullmatch(r"\d+", s):
            if len(current) == 14:
                sonnets.append(current)
            current = []
            in_body = True
            continue
        if in_body and s and not s.startswith("***"):
            current.append(s)
        if s.startswith("*** END"):
            break
    if len(current) == 14:
        sonnets.append(current)
    return sonnets


def sonnet_battery():
    sonnets = parse_sonnets(corpus_path("sonnets.txt"))
    print(f"SONNET ORACLE: {len(sonnets)} sonnets parsed, "
          f"scheme ABABCDCDEFEFGG, declaration = General American")
    total_pairs = 0
    viol = []
    refused = []
    oov_all = Counter()
    for idx, sn in enumerate(sonnets, 1):
        res = check_scheme(lex, sn, "ABABCDCDEFEFGG", decl)
        for v in res["violations"]:
            i, j, sc, why = v
            viol.append((idx, res["endwords"][i - 1],
                         res["endwords"][j - 1], sc))
        for r in res.get("refusals", []):
            refused.append((idx, r))
        total_pairs += 7  # rhyme-mandated pairs per sonnet
        for line in sn:
            _, _, oov = lex.transcribe(line)
            oov_all.update(w.lower() for w in oov)
    # THE DENOMINATOR IS THE JUDGED PAIRS, NOT THE MANDATED ONES.
    # 50 of the 123 pairs this used to call violations were REFUSALS -- the end
    # word is absent from CMUdict, so the harness could not read the line and
    # said so. Counting a refusal as a rhyme failure reported Shakespeare as
    # failing to rhyme viewest/renewest, gazeth/amazeth, receivest/deceivest.
    # 123/1064 = 11.6% was never a violation rate; 73/1014 = 7.2% is.
    judged = total_pairs - len(refused)
    rate = len(viol) / judged if judged else 0.0
    print(f"  mandated pairs {total_pairs}, judged {judged}, "
          f"refused {len(refused)} (unreadable endpoint or unresolved relation)")
    print(f"  violations {len(viol)} ({rate:.1%} of JUDGED pairs)")
    pair_counts = Counter((a.lower(), b.lower()) for _, a, b, _ in viol)
    print("  most frequent failing pairs:")
    for (a, b), n in pair_counts.most_common(12):
        print(f"    {n:>2}x  {a} / {b}")
    print("  top OOV (projection-layer ingestion):")
    print("    " + ", ".join(f"{w}({n})" for w, n
                             in oov_all.most_common(10)))
    return {"mandated": total_pairs, "judged": judged,
            "refused": len(refused), "violations": len(viol),
            "rate": rate, "viol": viol}


# --------------------------------------------------------------- limericks
_LEAR = "library/gutenberg-next-ten/13646/eng_edward_lear_ff81aba9.txt"


def _limerick(rows):
    """-> the five lines of one limerick, READ from four cited rows of the
    staged Lear file. That printing sets a limerick in four rows: its two
    short lines (3 and 4) share the third row, parted by the row's one
    comma-and-space, so that row is cut there and nowhere else. Nothing of
    the verse is typed here: a row that moves or changes fails by name
    (`corpus_lines.CitationMoved`) instead of grading other words."""
    from quality.corpus_lines import cite
    one, two, three, five = (cite(_LEAR, row, digest) for row, digest in rows)
    cut = three.index(", ") + 1
    return [one, two, three[:cut], three[cut + 1:], five]


# Lear, Book of Nonsense (1846). Known answer: L5 repeats L1 endword. The
# rows are named here and READ only when the limerick section runs, so the
# twenty-odd files that import this one for its sonnet reader do not read
# the Lear file, and a moved row fails this section by name, not them.
LIMERICK_ROWS = (
    ((1105, "403f026314"), (1106, "a3588f5711"),
     (1107, "b596a8d7eb"), (1108, "48d10417b7")),
    ((115, "674dcbf4dd"), (116, "96bff4679c"),
     (117, "b7e5999ec6"), (118, "15d07b3497")),
)


def limericks():
    """-> the two limericks, five lines each, read from their cited rows."""
    return [_limerick(rows) for rows in LIMERICK_ROWS]


def limerick_battery():
    print("\nLIMERICK KNOWN-ANSWER: Lear AABBA, expecting REPEAT "
          "violations on the L1/L5 identical endword")
    for lm in limericks():
        res = check_scheme(lex, lm, "AABBA", decl)
        flags = ["L%d-L%d %s (%s)" % (v[0], v[1], v[3], v[2])
                 for v in res["violations"]]
        print(f"  {res['endwords']}: "
              + ("; ".join(flags) if flags else "CLEAN (unexpected)"))


# ----------------------------------------------------- negative control
def whitman_verse(path=None):
    """The negative control's declared population: 150 free-verse lines
    from the Song of Myself opening region — the same slice every recorded
    Whitman figure is measured on. Extracted (2026-08-18) so the structure
    census reads the IDENTICAL population instead of respelling the slice
    (doctrine 1); the arithmetic is untouched."""
    text = open(path or corpus_path("whitman.txt"), encoding="utf-8").read()
    lines = [l.strip() for l in text.splitlines()]
    # grab Song of Myself opening region: contiguous verse lines. The slice
    # starts on ONE staged row, named by number and digest and never by its
    # words (`audit_band_control.WHITMAN_START`, the one statement of it):
    # `cite` raises `CitationMoved` when that row is no longer the row it
    # was, and the slice starts where the file read here carries it.
    from quality.audit_band_control import WHITMAN_START
    from quality.corpus_lines import cite
    start = lines.index(cite(*WHITMAN_START))
    return [l for l in lines[start:start + 220] if l and len(l) > 15][:150]


def whitman_battery():
    verse = whitman_verse()
    chains = infer_chains(lex, verse, decl, theta_chain=0.82)  # literary discovery declaration
    chained = sum(c["length"] for c in chains if c["length"] >= 2)
    n_chains = sum(1 for c in chains if c["length"] >= 2)
    print(f"\nWHITMAN NEGATIVE CONTROL: {len(verse)} free-verse lines")
    print(f"  lines captured in chains: {chained} "
          f"({chained/len(verse):.1%}) across {n_chains} chains")
    print(f"  false chains (should be near zero):")
    for c in chains:
        if c["length"] >= 3:
            print(f"    L{c['lines'][0]}-L{c['lines'][-1]} "
                  f"({c['length']}): {' / '.join(c['endwords'])} "
                  f"coherence {c['mean_coherence']}")


# --------------------------------------------------------------- the oracle
# THE PINNED STATE. Doctrine 58: the setting is written next to the number.
#
# Measured against the shipped cmudict.dict, the declared General American
# dialect, the conjunctive band with theta_coda calibrated to 0.80 on
# 2026-08-11, and the 152-sonnet ABABCDCDEFEFGG oracle. Three counts, never
# one (doctrine 79): 50 of the 1,064 mandated pairs are REFUSALS -- the end
# word is absent from CMUdict -- and charging them to the comparator reported
# Shakespeare as failing to rhyme viewest/renewest.
#
# ---------------------------------------------------------------------------
# REPINNED 2026-08-11, violations 81 -> 82. THE PRICE, STATED (cell BA).
# ---------------------------------------------------------------------------
# A repin without a stated price is the defect this repo has caught most
# often, so this is the whole argument and not a pointer to one.
#
# WHAT MOVED, AND WHICH LAYER. Two changes ship together and they were
# measured SEPARATELY, by running this oracle at three settings that differ in
# exactly one thing each:
#   A  ingestion OLD + coda scalar    ->  1064 / 1014 / 50 / 81   (the old pin)
#   B  ingestion NEW + coda scalar    ->  1064 / 1014 / 50 / 81   (+0, -0)
#   C  ingestion NEW + coda identity  ->  1064 / 1014 / 50 / 82   (+1, -0)
# So the INGESTION change (`plural_s_tail`, the OOV -s fallback that used to
# append a hard-coded Z) moves this oracle by exactly nothing, and the whole
# delta is the COMPARATOR: `Declaration.coda_agreement` "scalar" -> "identity".
#
# THE ONE NEWLY-FAILING PAIR is sonnet 91 L10/L12, `costs`/`boast`, which
# becomes ASSONANCE at 0.765. Its codas are S T S against S T and its nuclei
# are AO against OW; in the declared General American dialect it is not a
# rhyme, which is the same sentence this file already accepts for love/prove
# and words/affords. It had been passing on a coda margin of EXACTLY ZERO --
# `cluster_sim(['S','T','S'], ['S','T'])` is 0.800 against a `theta_coda` of
# 0.800 -- so the pair the change costs is a pair the old rule admitted by
# rounding. NOTHING newly passes.
#
# WHY IT IS WORTH ONE PAIR. `cons_sim('R','L')` is 0.9875 and is the ARGMAX of
# the entire 276-pair consonant matrix, so `wall`/`floor`, `call`/`more` and
# `ear`/`will` scored 0.996 RHYME with coda 0.988 and NO VALUE OF theta_coda
# reached them -- the only cuts that refuse a lateral against a rhotic refuse
# every non-identical pair in English. It was never one defect: at 0.80 the
# scalar admits 36 of 276 unordered pairs as agreeing codas, including S~TH
# (miss/myth), P~T (cap/cat), B~D (rob/rod) and K~T (back/bat).
#
# THE IMPROVEMENT IS NOT BOUGHT BY REFUSING MORE, and here is the arithmetic
# rather than the assurance. `refused` is unchanged at 50, `judged` at 1014 and
# `mandated` at 1064 -- the change cannot touch them, because a refusal is an
# ingestion verdict reached before any comparison happens. Against that, on
# 4,000 random CMUdict pairs (`quality/redteam_band.py`, seed 20260810) the
# band's false-positive rate against its strict-identity reference falls
# 3.60% -> 2.10%, and the coda channel's own contribution to it falls to
# EXACTLY ZERO: the `identity says ASSONANCE, harness says RHYME` cell goes
# 4 -> 0 and `identity says NO_RELATION, harness says RHYME` goes 56 -> 0. All
# 84 survivors are the CONSONANCE row -- identical codas, an over-reaching
# nucleus -- which is `theta_nucleus`, declared uncalibrated and not this
# change's to move. 60 false positives removed for 1 true positive: a rate of
# 60:1, priced held-out before it was shipped at +0.20pp true-positive cost in
# the fit half and 0.00pp in the held-out half (doctrine 5; the table is in
# `Declaration.coda_agreement` and `quality/redteam_band.py` section 9).
#
# THE WHITMAN LINE ALSO MOVES, 17.3% -> 10.7% chained, and it is NOT offered
# as evidence for anything. CLAUDE.md withdrew that control on the prior
# ground that the text carries the property under test as epistrophe -- half
# its detected links are REPEAT on an identical token, which is why `now`
# still closes four consecutive lines below. A number printed by a withdrawn
# control is a number, not a warrant.
# ---------------------------------------------------------------------------
# REPINNED 2026-08-22, violations 82 -> 35. THE PRICE, STATED.
# ---------------------------------------------------------------------------
# WHICH LAYER MOVED: the DOOR, and nothing else. `Declaration.admit` went from
# ("RHYME", "RIME_RICHE") to all four of `ADMITTABLE_RELATIONS` on the owner's
# ruling (`MISSING.md` M-59). Ingestion, projection, anchor, comparator and
# band are untouched, and the three counts that measure them are unchanged:
# `mandated 1064, judged 1014, refused 50`. A refusal is an ingestion verdict
# reached before any comparison, so the door cannot touch it.
#
# THE MOVEMENT IS ONE-DIRECTIONAL AND WAS MEASURED AS SUCH, because a widened
# door that ADDED a violation would mean the change did something other than
# what it says. Re-running the oracle under both declarations and diffing per
# (sonnet, line_i, line_j):
#     STOPPED violating  47      NEWLY violating  0
# and every one of the 47 is a relation the band had already TYPED:
#     CONSONANCE  38        ASSONANCE  9
# Not one is NO_RELATION and not one is REPEAT — the door still refuses both,
# which is why 35 is not zero.
#
# 35 IS ALSO, MEASURED AND NOT ARGUED, THE PRE-BAND FIGURE this file has
# carried since 2026-08-11 (`35/1014 = 3.5% pre-band`). The mechanism is
# visible in the 47: the conjunctive band's entire contribution to the SONNET
# VIOLATION COUNT was pairs it demoted from RHYME to a near relation, and the
# two-name door then converted that demotion into a charge. The band's work
# survives — every one of those 47 pairs is still TYPED, and `types` still
# names it — what stops is the charge. That is doctrines 3 and 24 read
# straight: a rule that would delete a category must RELABEL instead, and a
# label the mandate layer treats as satisfying nothing is a deletion wearing
# a name.
#
# WHY IT IS WORTH 47 PAIRS. Across the whole battery, 355 of 726 flagged
# mandated pairs (48.9%) were typed ASSONANCE or CONSONANCE — nearly half of
# every violation this harness reported against canonical verse was the
# harness contradicting its own band. love/prove and its class are CONSONANCE
# in the declared General American dialect; that is correct, it is now named,
# and it is no longer charged.
#
# ~~"The rise is the typed residue"~~ (2026-08-13, when this pin went 81 -> 82
# and the residue was still being charged) — the residue is now the point, not
# the price. Superseded text kept visible, doctrine 17.
#
# REPINNED 2026-08-25, violations 35 -> 12. THE PRICE, STATED.
# ---------------------------------------------------------------------------
# WHICH LAYER MOVED: the DEFAULT, and nothing else. On the owner's ruling
# ("put all 77 in the default now", `MISSING.md` M-116, the second half of
# the instruction whose first half widened the admit set above), a mandated
# pair that declares no relation is satisfied when ~~its two lines~~ its two
# END WORDS (AMENDED 2026-10-02, `MISSING.md` M-317) stand in
# ANY schema the vocabulary names — judged by ONE shared function,
# `relations.whole_vocabulary_pairs`, consulted by `check_scheme` and
# `quality.revise.grade` alike so the two readers cannot drift. Ingestion,
# projection, anchor, comparator and band are untouched:
# `mandated 1064, judged 1014, refused 50` are unchanged.
#
# THE MOVEMENT IS ONE-DIRECTIONAL BY CONSTRUCTION — the default fan can only
# SATISFY a charged pair, never charge a satisfied one — and was measured per
# (sonnet, line_i, line_j):
#     STOPPED violating  23      NEWLY violating  0
# with every rescue attributed to the schemas that answered (a pair can
# stand in several):
#     chain rhyme (rap) 16   internal rhyme 11   consonance 10
#     assonance 3   multisyllabic rhyme 2   anaphora 2
#     additive rhyme 1   subtractive rhyme 1
# REPEAT is still excluded (identity has its own licence machinery,
# doctrine 3), which is part of why 12 is not zero: the survivors are pairs
# standing in NO named relation anywhere between their lines.
#
# LAZINESS AT THESE RELATIONS IS UNCALIBRATED and each satisfied pair is
# carried in `pairs_schema_satisfied` with its schema names, never summed
# into `violations` (doctrine 79) — a pass under an uncalibrated relation
# stays tellable from a scalar pass.
# REPINNED 2026-09-02, violations 12 -> 14. THE PRICE, STATED.
# ---------------------------------------------------------------------------
# WHICH LAYER MOVED: the BAND, and only on the near relations. This is the
# first repin in this file's history that made the oracle WORSE on purpose,
# and it is the first that was PREREGISTERED before its own number existed
# (`quality/NEAR_RELATION_PRICING_PREREGISTRATION.md`, falsifier E1;
# `quality/RESULTS_NEAR_RELATION_PRICING.md` for what fired and what did not).
#
# WHAT IT PAYS FOR. The 82 -> 35 repin above widened `Declaration.admit` to
# the near relations on the owner's M-59 ruling and measured ONLY the benefit
# — 47 pairs stopped violating, 0 newly violated, and no cost figure at all.
# After it, `theta_rhyme` 0.75 was the sole numeric gate on ASSONANCE and
# CONSONANCE and had been calibrated on neither. Measured over
# `chance_rate.GRID` (4 cells, seed 20260810, n=4,000), the door admitted
# 189..233 random CMUdict pairs AS ASSONANCE — **3.99x..4.92x** the canon
# arm's own 12/1014, in a repository that recalibrated `theta_coda` over
# **1.5x** (`RESULTS_REDTEAM.md:75-76`).
#
# `Declaration.theta_by_relation` now cuts ASSONANCE at **0.82** — the
# smallest value on the preregistered sweep grid under 2x the canon arm in
# ALL FOUR sampler cells (73..86 = 1.54x..1.82x). CONSONANCE was MEASURED and
# LEFT at 0.75: it already read 1.18x..1.48x, under target everywhere.
#
# THE MOVEMENT IS ONE-DIRECTIONAL AND WAS MEASURED AS SUCH, because a
# TIGHTENED cut that REMOVED a violation would mean the change did something
# other than what it says. Re-derived per (sonnet, line_i, line_j):
#     NEWLY violating  2      STOPPED violating  0
# and both are pairs the band typed ASSONANCE, admitted at 0.75 and refused
# at 0.82:
#     sonnet 49  L5~L7    pass/was      0.772
#     sonnet 91  L10~L12  costs/boast   0.765
# The second is the pair cell BA already named in the 81 -> 82 repin above —
# `costs` against `boast`, RHYME -> ASSONANCE, passing then on a coda margin
# of EXACTLY ZERO and passing ever since on an assonance cut nobody had
# priced. It stops passing on a cut somebody did.
#
# THE CEILING WAS FIXED BEFORE THE RUN AND 14 IS INSIDE IT. The exact
# Clopper–Pearson 95% interval on the previous pin, 12 of 1,014, is
# [0.006130, 0.020581] — counts [6, 20]. E1 fires above 20; 14 is inside.
# `python3 quality/near_relation_pricing.py --interval` re-derives that
# ceiling from THIS dict rather than from a literal.
#
# `mandated 1064, judged 1014, refused 50` are UNCHANGED, and cannot move:
# a refusal is an ingestion verdict reached before any comparison, so a band
# cut cannot touch it (doctrine 79).
#
# ~~violations 12~~ is kept visible rather than overwritten (doctrine 17),
# and it is what `chance_rate.CANON_VIOLATIONS` and every ratio derived from
# it read until the same day.
# REPINNED 2026-09-08 after REL-01/05 and H-05/07, not a band change.
# The exact same 1,064 obligations now have 97 refusals: 50 existing lexical
# refusals, 28 endpoint-pronunciation disagreements, and 19 scalar failures
# whose applicable full-schema answer is unresolved. Ten former violations
# and nine formerly "rescued" pairs belong in those 19, not in either pass
# or failure. Four identical-word REPEAT violations remain. This decrease is
# reduced certified coverage, not improved rhyme quality. Full causal rows:
# quality/production_relation_oracle.json. Thresholds and corpus unchanged.
# REPINNED 2026-09-22 for report C-1/P9: the ordinary pronunciation
# dictionary does not supply a slang expansion. Three pairs whose only
# unresolved schema was rhyming slang now violate instead of refusing.
# No accepted pair, pronunciation, threshold or corpus input changed. Both
# graders agree; before/after rows are in quality/report_slang_oracle.json.
# REPINNED 2026-09-22, THE N-RELATION MODEL (layer: comparator + structure).
# Every mandated pair is now judged against EVERY relation it stands in — the
# coarse relations as a SET (a perfect rhyme is also assonance and consonance)
# and every registry schema, asked of every pair rather than as a rescue for
# failures. ~~judged 970, refused 94~~ -> judged 958, refused 106: twelve more
# pairs refuse because their permitted endpoint readings disagree on the
# relation SET or a schema stays undecided at the pair; a refusal is not a
# violation (doctrine 79). The 7 violations are unchanged. The exact partition
# is in quality/report_slang_oracle.json (`audit_spans.py --write-oracle`).
# SAME DAY, LAST COMPARATOR CHANGE OF THE BATCH: `nucleus_agreement` defaults
# to "licensed" (identity + the unstressed AH~IH licence), so a near vowel is
# no longer RHYME or ASSONANCE and near rhymes are judged by the schemas.
# ~~958/106/7~~ -> judged 936, refused 128, violations 9: 22 more refusals
# (readings/schemas undecided) and two new violations, both argument/spent
# (sonnets 76 and 104): scalar 0.901 but the pair now stands in NO coarse
# relation and NO schema, so it is charged. Measured by `python3 battery.py`.
# MOVED 2026-09-26, NOT REPINNED: the numbers are unchanged. The dict itself
# now lives in `quality/battery_pin.py` and this name IS that object, because
# the production image ships `quality/` and not this file, and
# `quality/chance_rate.py` reads the pin on every grade (the crash that moved
# it is in `quality/battery_pin.py`'s docstring). ~~EXPECTED = {"mandated":
# 1064, "judged": 936, "refused": 128, "violations": 9}~~ stood here. A repin
# edits `quality/battery_pin.py` and still argues itself in THIS history.
# REPINNED 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5,
# owner: "shouldn't it be that the checker is going to look for whether or
# not a pronunciation works not which pronunciation works?"). Layer: band —
# what a mandated pair's several dictionary readings MEAN. ~~judged 936,
# refused 128, violations 9~~ -> judged 1007, refused 57, violations 15. The
# 71 pairs that refused only because their end words' readings disagreed are
# now judged: 65 hold under at least one whole reading and pass, 6 hold under
# none and violate — glass/was (5), deserts/parts (17), temperate/date (18),
# pass/was (49), costs/boast (91), perpetual/thrall (152). Measured per
# (sonnet, line_i, line_j) against main: all 9 former violations stand, all
# 57 remaining refusals are former refusals (unreadable words, or a schema
# open for a reason that is not a reading), none newly refuses. temperate/
# date is the dictionary's limit, not a judgement: CMUdict gives
# `temperate` no -ate reading. The exact partition is in
# quality/production_relation_oracle.json (`audit_spans.py --write-oracle`).
# REPINNED 2026-10-02, THE BOUND WORDS (`MISSING.md` M-317, owner: "go with
# your recommendation on the bound words"). Layer: band -- WHERE a schema
# must hold for a mandated pair: at the two words the group binds (a letter
# scheme binds each line's last word), not anywhere in the two lines.
# ~~judged 1007, refused 57, violations 15~~ -> judged 1012, refused 52,
# violations 40. 25 pairs newly violate and NONE leaves the violated set:
# 20 held only through other words of their lines (age/pilgrimage through
# `Resembling`, die/dignity through `to`/`The` read as one reading, were/bear
# through `When`, ...), and 5 refused only because an undecided word
# elsewhere on the line held them open (herd/beard 12, forth/worth 72 and
# 102, accidents/intents 114, ornaments/rents 140) and are now judged. In
# General American none of the 25 end-word pairs stands in any relation:
# they are the period's rhymes (-age, -ity, word/afford) and the declared
# dialect does not hear them. Measured per (sonnet, line_i, line_j) against
# the same tree with the binding dropped.
# REPINNED 2026-10-27, END-OF-DAY PLAN (#519 6448819660, grader workstream):
# identical words that satisfy a registry type (`repetition`, `epistrophe /
# radif`) are not charged as REPEAT. Layer: band -- what a mandated pair of
# identical end words is. ~~violations 40~~ -> violations 36: sonnet 9
# (it/it, lines 10/12), 26 (it/it, 6/8), 42 (her/her, 6/8) and 150
# (thee/thee, 5/7) leave the violated set; none joins it, and judged and
# refused do not move. Measured by `audit_spans.py --check`; the partition is
# rewritten by `--write-oracle`.
# REPINNED 2026-10-30, THE ENGLISH SOUND INVENTORY (`MISSING.md` M-322).
# Layer: lexicon -- every word gains the readings the accent rules derive
# from CMUdict, and a pair holds if one whole reading in one accent holds
# (standing rule 5). ~~violations 36~~ -> violations 24; judged 1012 and
# refused 52 do not move, and the refused set is unchanged. 12 pairs leave
# the violated set and none joins it. Ten hold as consonance in one
# non-rhotic reading: herd/beard 12, deserts/parts 17, worth/forth 38, 72
# and 102, desert/part 49, desert/impart 72, word/afford 79, words/affords
# 85 and 104. Two pass the registry `consonance` on two empty codas,
# were/bear 13 and were/near 138: two empty codas agree, which E-5 keeps
# (MISSING.md E-5, "Empty/empty coda AGREEMENT is unchanged").
# Measured by `audit_spans.py --check`; the partition is rewritten by
# `--write-oracle`.
# REPINNED AGAIN 2026-10-30, the same entry (M-322). Layer: the any-reading
# search -- it varies first the words whose readings differ on what a schema
# reads, then every word. ~~judged 1012, refused 52, violations 24~~ ->
# judged 1013, refused 51, violations 25: sonnet 1 ornament/content (9/11),
# refused while every word on the two lines was varied and the combinations
# passed the cap, is judged and violates. Nothing else moves.
from quality.battery_pin import EXPECTED  # noqa: E402


def assert_pinned(got, expected=EXPECTED):
    """-> list of (key, expected, got) that disagree. THE POINT OF THIS
    FUNCTION IS THAT IT MAKES THE PROCESS EXIT NON-ZERO.

    Until 2026-08-11 this file printed its numbers and returned, so its exit
    status was 0 whatever the sonnet oracle said. `quality/mutate.py` measured
    the consequence: battery.py caught 0 of 33 mutations. Every figure quoted
    in CLAUDE.md, METHOD.md and RESULTS_BAND.md is quoted against this oracle,
    and the oracle had never been an assertion -- a reader could only tell it
    still held by reading four numbers off the terminal by eye, which is not a
    check, and a caller in a pipeline could not tell at all.
    """
    return [(k, expected[k], got[k]) for k in expected if got[k] != expected[k]]


if __name__ == "__main__":
    import sys
    v = sonnet_battery()
    limerick_battery()
    whitman_battery()
    drift = assert_pinned(v)
    if drift:
        print("\nBATTERY DRIFT -- the sonnet oracle no longer reproduces:")
        for k, want, got in drift:
            print(f"  {k:<12} pinned {want:>6}   measured {got:>6}")
        print("  A moved number here is not automatically a defect; it is a "
              "REPIN that has to be argued. Say which layer moved -- "
              "ingestion / projection / anchor / comparator / band / "
              "structure / value -- and repin EXPECTED "
              "(quality/battery_pin.py) with the reason written here.")
        sys.exit(1)
    print(f"\nSONNET ORACLE PINNED: mandated {v['mandated']}, "
          f"judged {v['judged']}, refused {v['refused']}, "
          f"violations {v['violations']} ({v['rate']:.1%} of judged)")
