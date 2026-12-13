# Deliberate breaks: the typed-words "wherever possible" pass (branch r2/wherever-possible)

Each converted check was turned red once by a deliberate break: a monkeypatch prelude loaded before the test, never an edit to the test or the program. Every check named went red by a failed assertion, not by an error. One line per converted check, grouped by the commit that converted it. The preludes were scratch files of the session that ran them and are not in the repository.

## 1967ea47f test_relations.py
- P0 (5 checks, 72,078 line-final perfect pairs): defect token dropped for the last word, so all 5 went red.
- P1 (3 checks, 248,190 one-syllable pairs): verdict flipped on one pair, so 3 went red. With the soft read's value changed and the verdict kept, check 3 went red.
- P4 (2,841 w ~ w+ing pairs): verdict flipped on one pair, so it went red.
- P5 (9,918 lines): verdict flipped on the last line, so 3 went red.
- P6b (154,540 pairs closed by one consonant): verdict flipped, so it went red.
- P6c (2,336 pairs, one per heard vowel and coda pair): verdict flipped, so it went red.
- P7, first check (760 apostrophe lines): grapheme read forced, so it went red.
- P7b (1,380 lines): `tokenise` keeps marks on the last line, so it went red.
- P14a (248,190 pairs): the refusal replaced by an answer, so it went red.
- P14b / P14c (2,032 / 48,406 pairs, one per class): verdict flipped, so both went red.
- R2 (7 checks, 4,681 pairs): `provides`, `capability_report` and the merge broken on the last pair, so 7 went red.
- R3 (3 checks, 3,430 line pairs): `line_pairs_for` broken, so 3 went red.
- Unreadable nucleus (14,511 words): `C.build` misreads the last word, so it went red.
- P10 (2 checks, 10,862 lines): `search_stub_resolution` and `provides` broken, so 2 went red.
- P11 production (7,746 homographs): the fixture adds a syllable, so it went red. With the lexicon dropping one word's readings, it went red.
- P11 end to end (2 checks, 9,127 pairs): the knowledge-set fixture forgets one homograph's readings, so 2 went red.
- F1 refuses (5,885 + 115,566 words): eng guesses one unlisted word and refuses one readable word, so it went red.
- F1 `rhymes()` (1,700,647 pairs): `rhymes` answers the last pair, so it went red.
- X7 eye (76,034 line-final pairs): verdict flipped, so it went red.
- X7 like-spelled (67,143 pairs): verdict flipped, so it went red.
- X11 analysed rhyme (670 quartets): scheme forced to {(1,2)}, so it went red.
- X11 homophones (8,114 pairs): pararhyme forced, so it went red.
- Epanalepsis one-word (2 checks, 100,929 words): the fix undone on one chunk, so 2 went red.

## 038b04ddb test_plan / test_reader_quotes / test_corpus_audit
- test_plan overhang population (49,721 pairs): an empty filter makes the kept count 0, so it went red. One judged pair in 500 refused gives 99 rejections, so it went red. The 1-0 rule reversed turns the population and T4 red.
- test_plan prominence (117,493 words): a prominence of 2 went red. `Readings({1, 2})` went red.
- test_plan 's tokenizer (117,493 words): 's split off q-words gives 410 red.
- test_reader_quotes opening marks: a doubled U+2018 keeps a mark on q-words, so it went red.
- test_reader_quotes typographic mark: a bare-letters reader went red. A possessive read by its own entry went red.
- test_reader_quotes rhyme judge partners (479): the same two breaks, so it went red.
- test_reader_quotes no-edge-mark controls: z-words' readings reversed, so it went red.
- test_reader_quotes saved spelling (9 cases + 58 controls): `validate_choices` refuses every row, so it went red.
- test_reader_quotes pieces when split (122): a split word ends on its first piece, so it went red.
- test_reader_quotes ACheckCounts controls (117,493): readings reversed on zo-words, so it went red.
- test_reader_quotes ACheckCounts collision (1,290): bare-key readings went red.
- test_reader_quotes AWordWithNoStress controls (12,648): any -ing word lifted, so it went red.
- test_reader_quotes klass (10): `_promotable_final` forced True went red. Forced False went red.
- test_reader_quotes quoted word is the word (564 lines): the rule turned off, so it went red.
- test_reader_quotes SourceSpans (564 lines): endpoint broken, so it went red.
- test_reader_quotes unchanged pools (69,386 lines): U+2019 added to the opening set, so it went red.
- test_corpus_audit no-stressed-vowel end key (937 lines, 9 words): unstressed words keyed gives 4 red. "the" planted in the index gives 2 red.

## b30c9d15b test_audit_regressions 'lighter'
- 'lighter' population (1,726 kept of 2,171): `_spelled_rime_compute` cut at the last main stress only (the rule before 2026-11-22), with readings set to (), so 1,726 of 1,726 went red. Readings set to () alone stays green, because every kept pair is decided by the spelled key.

## d83fc0732 test_reader_quotes raw answer
- Own-entry check (10 rebuilt): own entry dropped went red. Readings reversed went red. Possessive rule lost stays green, because this check has no possessives.
- U+2019 check (41 rebuilt): own entry dropped went red. Readings reversed went red. Possessive rule lost went red.

## c42c32f2b test_audit_regressions
- Removes the leftover assertion on the drawn 'lighter' pairs. No new check.

## 83d960ae8 test_relations P7 and X7 FEM premises
- P7 PREMISE and population (758 kept lines): `R._project` always returns None, so "still projects" and the population check went red. `CL.lines` returning an excluded line made the PREMISE and "still projects" go red.
- X7 FEM PREMISE (3,988 words): `CL.spelled_end` stops skipping a silent e, so the PREMISE went red (132 words apart). The feminine draw forced onto committee/levee made the `stress_from_end` check go red. `declare_orthography` ignoring the caller's rime rule made `stress_from_end` go red.

## af4c85158 test_plan run-on chains premise
- Run-on chains (52 line-final chains, 44 kept): with `_promoted_final_shape` off, the out-of-order grade passed ee/equally/equal and piece/peacefully/peaceful, so it went red. With `_promoted_final_shape` always True, the PREMISE went red (0 kept). With the reviser's grade returning no violations, the converted check went red.

## 5e8d528bb test_relations typed items converted
- QUATRAIN, drawn AABB: with perfect rhyme reporting one fewer instance, "perfect rhyme finds the two drawn couplets' end rhymes, and nothing else" went red. With consonance finding nothing, "a drawn AABB quatrain yields findings for every schema its two end rhymes entail by declaration" went red. With the last word of every drawn line removed, both went red. Drawing polysyllabic end words instead made "50 of 79 run" go red (52/27).
- ROOTS (1,057 WordNet irregular pairs): with the root resource ignoring the declared root, "every irregular form ~ its lemma agrees on the declared root" went red.
- sing ~ love (2,840 adjacent stem pairs): with the root resource giving every word one root, "two different stems, each its own declared root, do NOT agree" went red.
- wind pin dropped. With the fixture reading two-reading words as no syllables, the P11 population check went red.
- sain lafarog (511 generated triples): with the zero-onset link never holding, "cynghanedd sain lafarog JUDGES ... on every generated triple" went red.
- cold key (685 raised-GOAT pairs): with homoioteleuton's coda AGREE always False, "including a forbidden or deprecated one" went red. With consonance's coda AGREE always False, "every raised-GOAT pair stands in several schemas at once" went red.
- X12 token-figure lines, generated: with searched token figures dropping their last tuple, "the search returns the exhaustive answer" and "with one word unreadable: its tuples survive undecided" went red.

## df2edbb0e test_relations_null §4 leonine lines drawn
- With `prepare` run on the observation only, not on null replicates, "§4 the observation and every null replicate run the declaration" and "§4 every refused replicate is a refusal for unresolved readings" went red.
- With one null replicate refused naming capability `caesura` (kind `capability`), "§4 every refused replicate is a refusal for unresolved readings (capability 'reading', kind 'span')" went red.
- With one null replicate refused and no refusal named, the same check went red, through the count equality.
- With the caesura declared on every stream even when `prepare=None`, "§4 without `prepare`, the same schema yields NO live row" went red.

## 72e56a0f9 test_plan F2b over 51,450 line-final pairs, known-open form
- (i) full claim on 51,424 pairs outside the shape: with the PROMOTED_RHYME row's promoted-final clause dropped, 20,572 pairs disagree and it went red; the non-vacuity check and (ii) also went red.
- (ii) known open, 26 pairs in the shape: with `line_anchors` patched to promote only a stress-0 final, 0 pairs fall in the shape, so (ii) went red and (i) passed on all 51,450 pairs. With "unstressed" dropped from the row, 0 disagree, so (ii) went red and (i) stayed green.
- The open finding for the PR text: 11 pairs where the grader gives PROMOTED_RHYME and the printed row ("an unstressed syllable") refuses. Every one is a stress-2 final: damn/dram, dram/dram, dram/flam, may/resume, repay/resume, resume/resume, resume/say, mays/resumes, res/resumes, resumes/resumes, resumes/sprays.

## 37d60e27c test_reader_quotes R-dropped table
- Breaking the reader's R-dropped reading turns the U+2019 check red by assertion on the rebuilt words (e.g. years'). The two breaks were: keep the syllable-closing R, or map ER0 to itself. The mark-consistency assertion also went red. With it disabled, the rebuilt comparison still went red.

## 0848010c1 test_reader_quotes owner pairs drawn
- Real grade: with the stressed line-end hearing switched off, `assertNotIn("SCHEME_VIOLATION")` failed for both drawn pairs.
- Screen: with the rule off in the "every site on" run, `assertIn("RHYME", on[0])` failed for both pairs.
- Rhyme search: with `LH._line_end_stressed_anchor` returning None, `assertIn("RHYME", offered)` failed in all 4 query directions.
- Real grade, findings moved: with the rule off in the "on" run, "PREMISE: the rule moved nothing" failed.

## F2b full claim, after #1091 (8e0c6ae5e)
- The stressed-final shape and the known-open check (ii) are dropped. F2b asserts the full claim on all 51,450 line-final pairs (12,629 words), with 0 disagreements.
- Dropping the row's promoted-final clause makes 20,573 pairs disagree, so it goes red; the non-vacuity check also goes red.
- Re-applying the old `line_anchors`, which promoted a stressed final, makes it go red on exactly the 11 pairs of the closed finding.

## Merge of main 338b4220e (#1089), bd8bed097
- All six touched files were run whole on the merged tree, default seed: rc 0 and no FAIL in each.
## Open findings (each stated in the test as a premise or a known-open check)
1. ~~F2b: 11 pairs where the grader gives PROMOTED_RHYME and the printed row ("an unstressed syllable") refuses, all a stress-2 final (listed above).~~ CLOSED by #1091 (8e0c6ae5e, the grader promotes only an unstressed final): the shape and the known-open check are dropped and F2b asserts the full claim on all 51,450 pairs.
2. `at_caesura` never confirms a leonine partner that is the line's first word (76 lines). The §4 draw excludes first-word partners until that fix lands.
3. Morphology's plural rows take the derivational productivity test by name: 28 raised-GOAT pairs ending in s stand in no homoioteleuton. The "cold" population excludes final-s words until that fix lands.
4. On -ee words `corpus_lines.spelled_end` and `lyric_harness.spelled_rime` spell the rime differently (111 plain words). The X7 feminine draw takes no -ee word, under a PREMISE.
5. Run-on chains: the grader's documented promoted-final rule passes 72 of 2,591 out-of-order chains; that shape is excluded from the out-of-order grade by a PREMISE.

