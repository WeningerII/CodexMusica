# Results — Rhyme capacity: what the lexicon sustains, derived (density stage 1)

Instrument: `quality/capacity.py`; `--check` re-derives tier 1 in full
and re-grades every sample witness (nightly CI lane). Artifact:
`data/rhyme_capacity_eng.tsv`, 12,381 data rows + header as of 2026-10-30
(historically 12,387 rows + header). Originally derived 2026-08-19. NOT a corpus measurement: no songs were read, no nulls
resampled — the inputs are the pronunciation lexicon, the frequency
population, and the previously-calibrated two-tier ban, and the
derivation is math over them. The same move that derived the planner's
meter space from the cycle grammar, made here because a census of
what's been done would band the middle of the distribution and rate
the ten-line marvel verse out-of-band (the owner's move-37 rule; the
owner's own ruling on this sitting: "solve, don't census").

**Run 1 is VOID and the voiding is the sitting's first finding.** Its
family key mirrored `_spelled_rime`'s primary-first anchor; the
comparator anchors at the LAST PROMINENT vowel (secondary included),
and test_capacity §1's control pair convicted the conflation before
anything was committed: gasoline/tambourine grade as a satisfied rhyme
(the judge hears the final -ine) while the primary-first key filed
them apart. The two anchors are BOTH the grader's — one for hearing,
one for tier 1's spelling — and capacity now uses each exactly where
the judge does. The correction also consolidated the space (17,423
families under the wrong key, 12,387 under the right one) and TRIPLED
the certifiable tier, which forced the second declared bound below.

## The objects

A FAMILY is a perfect-rhyme class under the comparator's anchor. A
SPELLING CLASS within it is `_spelled_rime`'s value — tier 1: same
class = HOMEOTELEUTON, banned outright. A family's earned-chain
CEILING (`chain_hi`) is therefore its spelling-class count: a scheme
group of k mutually-earned lines needs k distinct spellings of one
sound, because every pair in a mandated group is judged. The certified
FLOOR (`chain_lo`) is built THROUGH THE GRADER: a witness (one word
per class, most frequent first, attempts capped at
`CERTIFY_ATTEMPT_CAP` = 40) is graded as a real mandated group by
`Reviser.inspect`, repaired until clean, and stored with its words —
chain_lo is what the judge accepted, by construction, and the crown
test re-grades the sample on every push.

Two declared computational bounds, both of `EXACT_ENUM_MAX`'s species
(honesty bounds on construction, never on the ceiling): the 40-class
attempt cap (the uncapped attempt on a 99-class family re-graded
~4,900 pairs per repair round and ran past 30 CPU-minutes), and the
certification floor of 20 classes (raised from 8 when the corrected
anchor tripled the certifiable set from 98 to 272 families, pricing
floor-8 certification at ~4 hours; below 20 classes a family cannot
hold a 20-line single-sound chain in principle, so tier-1 arithmetic
answers alone, and `certify()` remains callable on any family).

## The numbers (`ADOPTED`, re-derived exactly by `--check`)

**Now, re-measured 2026-11-27 (bug hunt finding 17, the letter line-up
improved):** 39,969 words in 12,381 first-reading construction families,
both unchanged. The tier 1 counts are **2,425** pools with at least 2
spelling classes, **268** with at least 5, **18** with at least 12 and **6**
with at least 20 (previously 2,445 / 281 / 23 / 6). A spelling class is the
word's letters from the vowel its rhyme is heard on, primary or secondary
stress. `quality/letter_sound.py` finds that letter, and it now says which
vowel sounds a vowel letter spells and reads a word that lines up no other
way as its letters named aloud. The words that do not line up fell from 835
to **95** of the 117,493 all-letter dictionary words; they keep the earlier
counted cut (`quality/test_letter_sound.py` section 4 holds the count at 95
or fewer). 263 of the population's words change class: 97 said as letter
names, 138 by the vowel tables (`build` was cut at `uild` and is cut at
`ild`, `buy` at `uy` and now `y`), 28 others (11 that newly line up, 3
names in `Mc`, and 14 words the reader reads that are not dictionary
entries, such as `ceos`). An earlier draft of this paragraph said ~~249,
with 14 others~~: that count read dictionary entries only. Among the
population's 741,436 rhyming pairs, 2,656 become same-class pairs and none
stops being one (counted on first-reading keys). A word said as letter names
had the earlier counted cut, which for a word with no vowel letter is the
whole word: `tv`, `mtv` and `cctv` were three classes, and so were `cd`,
`dvd` and `phd`. Each set is one class now, its last letter. 82 families
change class count, every one down. The same six families are certified
and all six were constructed again: `IY-Z` **25** words (37 before), `EY`
**22** (30), `IY` **21** (40), `OW` **21** (24), `UW-Z` **21** (unchanged),
`UW` **20** (26).
The deepest verified chain is **25**, held by **ONE** family, `IY-Z`,
superseding ~~**40**, held by **ONE** family, `IY`~~. 25 is that family's
own class count, so no figure is bounded by the construction cap any
longer. The 40 was reachable only with `tv`, `cctv` and `mtv` in one group
and seven words ending in the letter d named aloud in the same group. The
largest witnessed group is a lower bound, not a proven maximum. `--check`
re-grades the six witnesses whole (1,351 pairs). NO PLAN MOVES: the planner
reads none of this (see the last section), so what changes is this record
and what the `capacity` verb prints.

**Was:** The 2026-11-22 headline (bug hunt finding 17, the spelling class
corrected), retained for its history. 39,969 words in 12,381 first-reading construction families,
both unchanged. The tier 1 counts are 2,445 pools with at least 2 spelling
classes, 281 with at least 5, 23 with at least 12, and 6 with at least 20
(previously 2,813 / 591 / 163 / 82). A spelling class is now the word's
letters from the vowel its rhyme is heard on, primary or secondary stress.
A word whose letters do not line up with its sounds (835 of the 117,493
all-letter dictionary words, 0.71%, mostly initialisms) keeps the earlier
counted cut (`quality/test_letter_sound.py` section 4 holds the share under 1%).
The earlier key cut each word at its last PRIMARY stress and counted vowel
letter groups from the end, so words that rhyme on a secondary stress were
filed apart: `related`, `celebrated` and `eliminated` were three classes
and are one. 1,217 families change class count, 1,144 of them down. Every
one of the 82 published witnesses carried pairs the corrected ban stops, so
all were set aside, and the six families still at the 20-class floor were
constructed afresh under explicit class:RHYME and the two-tier ban.
The deepest verified chain is **40**, held by **ONE** family, `IY`,
superseding ~~**39**, held by **ONE** family, `EA-R`~~ (that family holds 12
classes now and sits below the floor). 40 is the construction cap: the
family has 65 classes, so its figure is bounded by the attempt and not by
the family. The largest witnessed group is a lower bound, not a proven
maximum. Measured apart, the anchor alone takes the 20-class tier from 82
families to 11, and the letter line-up alone from 82 to 80.

**Was:** Re-derived 2026-11-27 under the 3-partner ban, earlier the same day and before the letter line-up was improved. Since 2026-11-27 the
second tier bans a rhyme word's 3 most predictable differently spelled
partners; it was 6. Tier 1 does not read that number: the 39,969 words, the
12,381 families and the four counts above are unchanged. The six witnesses
were constructed again and three sizes moved: `IY-Z` ~~36~~ **37**, `UW`
~~27~~ **26**, `UW-Z` ~~20~~ **21**. `IY` (40), `EY` (30) and `OW` (24) keep
their size and change some words. MEASURED on this tree: declaring 6
partners rebuilds the 2026-11-22 table word for word and the default 3
gives this one, so the partner count is the only cause. All six 2026-11-22
witnesses still pass whole under the 3-partner ban, the 27-word `UW` group
among them. `UW` reads 26 because the construction is a bounded greedy
repair that took another path under the looser ban, not because a group
was lost: each figure is a lower bound. `--check` re-grades the six new
witnesses whole (2,692 pairs) under the full two-tier ban.

**Was:** The 2026-10-30 headline (M-322), retained for its history. 39,969 words in 12,381 first-reading
construction families (previously 12,387). The tier 1 counts are 2,813 pools
with at least 2 spelling classes, 591 with at least 5, 163 with at least 12,
and 82 with at least 20 (previously 2,817 / 593 / 162 / 81). These are
upper bounds, not proof of earned chains. The original 81 required families were
reconstructed and actually reverified under explicit class:RHYME, including
pronunciation uncertainty and the unchanged ban. Their witnesses still certify;
the newly merged IA-R family adds a certified 19-word witness, for 82 total.
The deepest verified chain is **39**, held by **ONE** family, `EA-R`
(renamed from `EH-R` on 2026-10-30). REPINNED 2026-09-24 with the
N-relation model's re-certified artifact, superseding ~~**22**, held by
**TWO** families, `IY` and `IY-Z`~~, which was REPINNED 2026-09-16
with E-5, superseding a 23 that IY-Z witnessed alone; the entry names the
three families whose committed witnesses the new ban turned dirty.
The construction cap remains 40;
the largest witnessed group is a lower bound, not a proven maximum.
See [the complete re-adoption](RESULTS_CAPACITY_PRODUCTION_2026-09-08.md).

**Was:** The superseded 2026-08-19/28 headline, retained for its causal history. 39,969 words — the declared population: the frequency lexicon,
alphabetic, two letters up, readable — collapse into **12,387 rhyme
families**. Ceilings: 2,817 families sustain even a 2-chain, 593 a
5-chain, 162 a 12-chain, **81 a 20-chain**. All 81 of the >=20-class
tier are certified; the deepest verified chain is **40, at the
construction cap** — every class the cap admitted survived the modal
tier. That 40 is held by ~~NINE~~ **TWELVE** families, not one
(REPINNED 2026-08-28: the re-derivation under the M-47/M-152 judge —
the §below block's own discipline, third rebuild — moved 15 of 81
certified chains, every one UP, and `AY-Z-D`, `EY-Z` and `OW-N` joined
the cap tie; `MISSING.md` M-41's close holds the full delta); ~~40 (EY:
day/weigh/bouquet…)~~ named the first of a sorted tie, and the section
below names the original nine and says what the cap does and does not
measure.

## RE-DERIVED 2026-08-28 against the M-47/M-152 judge, and AGAIN not one
ADOPTED constant moved — but 15 certified chains did, every one UP

The block below is the precedent and this is its third occurrence: the
bracket-apparatus reader (M-47/M-27) and the bracketed-verse convention
(M-152) each rebuilt the two modal tables on 2026-08-28, the judge
fingerprint moved twice, and `--check` reported THE JUDGE MOVED into the
nightly lane until M-41's sitting re-derived (the alarm worked; the
looking failed — recorded as an M-47 addendum). The full re-derivation,
resumed once across a container restart on its own checkpoints:
**population 39,969, families 12,387, the whole `chain_hi` ladder,
certified 81, max_chain_lo 40 — every ADOPTED constant reproduces
exactly.** What moved is the certified floor's DETAIL: **15 of 81
`chain_lo` values, every one UP** (`UW-M` 14 → 27 the largest, `AY-Z-D`
24 → 40; also `AA-R` 35→37, `AA-R-D` 21→24, `AO-R` 30→32, `AO-R-D`
29→33, `EH-R` 31→37, `EY-Z` 39→40, `IH-K` 25→26, `IH-N` 23→26, `IH-P`
36→37, `IY-L-D` 20→21, `IY-Z` 33→36, `OW-N` 37→40, `OW-Z` 34→38), 8
more witnesses re-worded at an unchanged depth, and the 40-cap tie
grew NINE → TWELVE. The uniform direction is a fact about the rebuilt
modal tables — under the corrected reader the call-conditional ban
falls differently across these families' top members and the repair
search finds deeper surviving cliques — and it spans BOTH judge moves
at once, since the superseded witnesses dated from the 2026-08-20
tables. The relation column (M-41) rode in on the same emit, so this
is also the first artifact whose every row names its relation.

## RE-DERIVED 2026-08-21 against the rebuilt modal tables, and NOT ONE
ADOPTED CONSTANT MOVED

`66eb44e` rebuilt `data/song_endword_en.tsv` and `song_rhymepair_en.tsv` over
the loaded corpus — 46,881 → 131,394 and 39,122 → 97,129 rows. `chain_lo` is
certified THROUGH the grader, whose tier-2 (MODAL) ban reads exactly those two
files, so every committed witness had been certified against a ranking that no
longer exists. `test_capacity` §3 went red with six families carrying banned
pairs and **0 drift** — the family key was fine, the judge had moved. All 81
families were re-certified from scratch.

**THE HEADLINE IS THAT THE HEADLINE HELD.** Every `ADOPTED` constant
re-derives exactly: population 39,969, families 12,387, the six
`chain_hi_at_least` counts, certified 81, `max_chain_lo` 40. A rebuild that
tripled both tables moved no committed number.

**Because the ceiling is a property of ENGLISH and the floor is a property of
the CORPUS THAT JUDGES IT.** `chain_hi` is spelling-class arithmetic over the
pronunciation lexicon; the lexicon did not change, so it could not. `chain_lo`
is what a grader accepted, and the grader is corpus-derived. That distinction
was implicit in the design and is now measured.

| | |
|---|---|
| certified families | 81 |
| moved | 23 |
| unchanged | **58** |
| total chain links lost | 33 |
| deltas observed | −1, 1, 2, 3 |

**IT IS NOT UNIFORMLY STRICTER — `UW-M` GAINED A LINK, 13 → 14.** A pair that
was modal under the old ranking need not be under the new one, so the rebuild
is a different judge rather than a harsher one. One family out of 81 is not a
trend, and it is recorded because a table of losses would imply a direction the
data does not have.

**THE COST CONCENTRATES BY DEPTH, which is what a per-PAIR ban predicts.**
Families with ≥60 spelling classes moved 9 of 17 (53%); those below 60 moved 14
of 64 (22%). A deeper family has more pairs for the ban to land on. The three
families this document quotes by name all moved: `AY-ER` (fire's) 28 → **27**,
`IY` 37 → **34**, `EH-R` 33 → **31**.

**Now, 2026-11-27 (bug hunt finding 17, the letter line-up improved):**
`max_chain_lo_family` is `IY-Z`; the 25-word bound is held by `IY-Z` alone,
and it is that family's whole class count. Superseded (doctrine 17):
~~2026-11-22: `max_chain_lo_family` is `IY`; the 40-word bound is held by
`IY` alone, constructed under the corrected spelling class~~. Superseded
(doctrine 17): ~~2026-10-30 (M-322):
`max_chain_lo_family` is `EA-R`; the 39-word bound is held by `EA-R`
alone~~. The 2026-09-24 N-relation
model certified that 39 under the former name `EH-R`. Superseded (doctrine 17):
~~2026-09-16 (E-5): `max_chain_lo_family` is `IY`, superseding IY-Z; the
22-word bound is held jointly by IY and IY-Z~~. It is the largest
actual witness from bounded construction, not an upper bound on the language.
AND THE NAME IS NOW A TIE-BREAK RATHER THAN A MARGIN: `summarize` takes the
first maximal row in table order, so re-sorting the artifact would move this
string with no measurement having changed. `validate_rows` re-derives both the
depth and the name from the table on every check, which is what keeps the tie
honest instead of remembered. The old 40-word groups
below were not valid under the artifact's explicitly declared class:RHYME.

**Was:** Historical tie before the corrected relation/reading audit. **AND `max_chain_lo_family` NAMES ONE OF ~~NINE~~ TWELVE.** 40 is held by
`AE-K`, `AE-N`, `AO-L`, `AY-Z-D`, `EH-L`, `EY`, `EY-T-AH-D`, `EY-T-ER`,
`EY-T-IH-NG`, `EY-Z`, `IH-Z-AH-M` and `OW-N` — every one of them at
`CERTIFY_ATTEMPT_CAP` (the last three joined at the 2026-08-28
re-derivation under the M-47/M-152 judge; the original nine all held).
Saying "the deepest verified chain
is 40 (EY)" reads as though EY were special; it is first-by-depth in a
tie. What 40 actually measures is THE CONSTRUCTION BOUND, not the
language: those twelve
families are bounded BELOW at 40 and their true ceilings are unmeasured. The
constant is kept because it is honest about what was attempted, and this
paragraph exists so the singular is never read as a discovery.

**The artifact now records its judge.** `emit_table` writes a `#judge` header
with the md5 of each table the modal tier reads, and `check()` compares it
before re-grading anything — so the next rebuild names the moved file in one
line instead of presenting six mysterious family failures. Establishing the
cause this time took re-grading the witnesses under both tables.

---

## The findings

1. **~~English is narrow, and the marvel verse is forced switching.~~
   ENGLISH IS NARROW *UNDER PERFECT RHYME*, and that qualifier is the whole
   sentence.** A sustained single-sound earned run of 12+ lines exists in 162
   families out of 12,387 (1.3%); 20+ in 81 (0.65%). Under perfect rhyme the
   ten-plus-line dense verse changes sound families because the lexicon leaves
   no other road — a derived fact, not a stylistic observation.

   > **SCOPED 2026-08-22, and the qualifier is not a hedge — it is two orders
   > of magnitude.** §"The objects" declares a FAMILY to be a perfect-rhyme
   > class, so the METHOD was never wrong; this FINDING dropped the coordinate
   > and rendered the number as a fact about English (doctrine 58: a count is
   > a coordinate of its rendering). Re-measured over the identical population
   > (39,969 words; the shipped 12,387 reproduces exactly, which is the
   > control):
   >
   > | equivalence key | families | singletons | max | mean | median |
   > |---|---:|---:|---:|---:|---:|
   > | **perfect rhyme** (shipped) | 12,387 | 8,131 | 399 | 3.2 | 1 |
   > | assonance (anchor nucleus) | **15** | **0** | 5,269 | 2,664.6 | **2,382** |
   > | consonance (anchor-to-end consonants) | 3,527 | 1,905 | 2,002 | 11.3 | 1 |
   > | rime riche (whole word, onset in) | 37,462 | 35,471 | 7 | 1.1 | 1 |
   >
   > Under perfect rhyme the median family holds ONE word and 8,131 of 12,387
   > are singletons. Under assonance there are **fifteen families, none of
   > them a singleton, and the median holds 2,382 words** — fifteen being
   > about the stressed vowel inventory of English, which is the sanity check
   > that the key is the right one. "The lexicon leaves no other road" is
   > true of one road.
   >
   > **WHAT THIS DOES NOT OVERTURN.** The certified figures — `chain_lo`, the
   > witness words, the modal-tier cost in finding 3 — are earned through the
   > GRADER and are untouched: a family of 2,382 words is not 2,382 usable
   > partners, because the homeoteleuton ban, the modal tier and the judge all
   > still cut it, and none of that was re-run here. What moves is the OBJECT
   > the narrowness sentence is about. And the four keys above are the obvious
   > phonological rendering of each relation, mine and not the repo's judge —
   > `classify_pair` may cut any of them finer. That caveat does not touch the
   > finding, which is that the count is a function of a relation this
   > sentence did not name.
   >
   > **BUILT 2026-08-28 (`MISSING.md` M-41's ladder step 5, the cheap
   > half).** The relation is a DECLARED coordinate of the layer now:
   > `capacity.families(reviser, relation=...)` keys by
   > `RELATION_KEYS` (the four keys above, verbatim, promoted from this
   > block's one-off script to the implementation — and the vocabulary
   > is checked against `ADMITTABLE_RELATIONS` at import, so a capacity
   > can only be partitioned under a relation a mandate can admit); the
   > artifact's rows LEAD with a `relation` column and `read_table`
   > refuses a table without it; the verb prints the coordinate; and
   > this block's table re-derives as `python3 quality/capacity.py
   > --families=RELATION` — every cell above reproduced exactly on the
   > build day (`test_capacity` §7 pins all four rows). The EXPENSIVE
   > half — a certified `chain_lo` under a non-RHYME relation, priced
   > at hours of grading per relation — is deliberately not built: which
   > relations are worth paying for is the owner's ruling, parked in
   > `BACKLOG.md` RULINGS WANTED.
2. **Secondary-stress clusters are no longer deep water (corrected
   2026-11-22, bug hunt finding 17).** The spelled rime starts at the vowel
   the rhyme is heard on, so the words that rhyme on a secondary stress
   share the class their rhyme has (`dictate` and `rotate` are both -ate),
   and tier 1 binds there as it does everywhere else (EY-T: 7 classes;
   IY: 21 classes; REPINNED 2026-11-27 ~~65~~, words said as their letters'
   names now sharing a class by their last letter).

   **Added 2026-11-23: a word stressed two ways.** A class is the FIRST
   reading's ending. `combat` is COM-bat first, so its class is -ombat, and
   cat/combat, which rhymes on com-BAT, was never asked. The ban now also
   stops two words that share a rhyming reading spelled the same from its
   vowel (`Reviser._same_spelled_ending`), unless the two also rhyme on a
   reading spelled differently (defect/effect: a word passes if any way of
   singing it works). MEASURED: 902 dictionary words gain an ending this
   way, 113 of them song end words; 50,375 pairs are newly stopped, 1,224
   of them with both words in the song end-word list; 19 are left alone by
   the any-way clause. THIS TABLE DOES NOT MOVE. A family here is the words
   that share the first reading's sound, and two of them filed in different
   classes rhyme on that reading with different spellings, so the added
   rule leaves them alone: all 10,203 such pairs that include a word read
   two ways were asked, and none is stopped. The 6 stored witnesses were
   asked pair by pair as well (2,662 pairs): none is stopped.

**Was:** **Secondary-stress clusters are the deep water.** Under the judge's
   own rules the -ate/-ee/-ine families are tier-1 deep (EY-T: 192
   classes; IY: 228 classes), because the spelled rime anchors at the
   PRIMARY and digs a distinct string per word (dictate -ictate, rotate
   -otate). Tier 1 barely binds there; the modal tier is what pinches.
3. **Re-measured 2026-11-27 (bug hunt finding 17, the letter line-up
   improved):** AY-ER (fire's family): 12 classes, below the 20-class floor,
   so the table carries no witness for it. IY: attempts 21, certified **21**
   (every class it has was tried; before, it stopped at the attempt cap).
   EA-R (there/care/hair): 12 classes, below the floor as well. EY
   (they/okay): 22 classes, certified **22**. Five of the six certified
   families are witnessed at their full class count; UW holds 21 classes
   and is witnessed at 20. The gap between a family's classes and its
   witness is the modal tier and refused readings; tier 1 is already inside
   the class count, and no family reaches the attempt cap.

**Was:** **Re-measured 2026-11-22 (bug hunt finding 17):** AY-ER (fire's family): 13 classes,
   below the 20-class floor, so the table carries no witness for it.
   IY: attempts 40, certified **40**. EA-R (there/care/hair): 12 classes,
   below the floor as well. EY (they/okay): 30 classes, certified **30**.
   The gap between a family's classes and its witness is the modal tier,
   refused readings and the attempt cap; tier 1 is already inside the
   class count.

**Was:** **Current re-adoption, 2026-09-08:** AY-ER (fire's family): 34 classes,
   certified **16**. IY: attempts 40, certified **35**. EA-R
   (there/care/hair): 48 classes, certified **39**. (Updated 2026-10-30:
   formerly EH-R with 47 classes; the certified depth is unchanged. REPINNED
   2026-09-24 with the N-relation model; superseded ~~IY 22, EH-R 20~~.) The gap now includes
   exact declared-relation and pronunciation refusals as well as the two-tier
   ban; it must not all be attributed to the modal tier.

**Was:** **The modal tier costs real chain length.** AY-ER (fire's family):
   34 classes, certified ~~28~~ **27**. IY: attempts 40, certified ~~37~~
   **34**. EH-R (there/care/hair): 47 classes, certified ~~33~~ ~~31~~
   **37** (the 2026-08-28 judge moved it back UP — the rebuilt modal
   tables ban a different set of its top pairs; AY-ER and IY are
   unmoved by that re-derivation).
   (Re-derived 2026-08-21 against the rebuilt modal tables and again
   2026-08-28 — see the sections above.) The chain_hi/chain_lo gap is
   the ban system working, family by family.
4. **The witness cliques are usable objects, not just numbers.** Each
   certified row carries the actually accepted words. `capacity key` prints
   the **21**-word clique, constructed 2026-11-27. The family `fire` belongs
   to is below the floor now, so that word's answer names its class and
   prints no clique. The current-runtime receipt must verify all 6 witnesses
   before production can claim that acceptance.

**Was:** **The witness cliques are usable objects, not just numbers.** Each
   certified row carried the actually accepted words; the clique for `key`
   had 40 words, constructed 2026-11-22, among them three words ending in
   the letter v named aloud and seven ending in d.

**Was:** **The witness cliques are usable objects, not just numbers.** Each
   current row carries the actually accepted words. `capacity fire` prints
   the **16**-word clique, re-adopted 2026-09-08. The current-runtime receipt
   must verify all 82 witnesses before production can claim that acceptance
   (81 before the 2026-10-30 IA-R addition).

**Was:** **The witness cliques are usable objects, not just numbers.** Each
   certified row carries the words the grader accepted — `capacity
   fire` prints the ~~28~~ **27**-word clique a writer could actually
   walk (re-derived 2026-08-21; the witness is re-read from the
   artifact, so the number above is the only place it is retyped).

## What this does NOT license

Nothing grades a draft against these numbers: stage 2 (the
earned-event counter over the grid, notes only) and stage 3 (the
declared density coordinate) are DELIBERATELY UNBUILT pending the
owner's ruling on these results. A capacity is a ceiling, not a score;
the planner samples none of it; the `capacity` verb is a reader over
the committed artifact, disclosure only.
