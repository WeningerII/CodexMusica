# Typed words and lines still in the tests — main 931ec8123

The search ran on main 931ec8123. Its tree, a47cee315, is the same tree as #1088's head a427ad013. Every line number below is on that tree.

**Short answer.** Typed English song lines and words, with no mark saying they are kept on purpose, are still in 36 test, fixture and test-helper files. The biggest ones:

- test_revise.py: about 40 typed draft lines.
- test_relations.py: a typed quatrain and other typed lines.
- quality/reader_cases.py: about 30 typed regression lines. It is a test helper, and two saved fixtures record its lines.
- quality/fixtures/anaphoric.txt: one whole typed song, 26 lines.
- My own test_capacity.py: typed carrier lines and typed word pairs.

## How the search worked

- **Files searched.**
  - Every test and check file: 186 Python and 224 JavaScript.
  - The 16 fixture files those tests read: 14 JSON and 2 text.
  - One test-only helper, quality/reader_cases.py, added after a first pass missed it.
  - 146,126 strings in all.
- **Pass 1.** I kept every string made only of words. I dropped docstrings, the messages that asserts and prints show, and any string that also appears in the shipped program code.
- **Pass 2.** I scored the strings that were left by how much each looks like a song line. The score compares the 879,738-line song collection with the program's own strings. Then I read 558 strings by hand: those whose words are rare in program code, with each one's score beside it.
- **Pass 3.** I re-scored the 1,310 strings of three or more words that pass 1 had dropped because the program code uses them too. I read the 78 that scored above zero.
- **Pass 4.** For every string handed straight to a function call, I recorded which function it went to. I then read every plain English word or line handed to any function outside the assert, print and file-handling family, grouped by function name. This pass ignores whether the program code also uses the word.
- **Fixtures.** I read every English-looking string in the four reader fixtures, and the whole of anaphoric.txt.
- **Collection check.** I checked 70 of the lines against the 560,034-line collection, to tell copied lines from typed ones.

## Limits (what this search can miss)

- **Comments and docstrings were not searched as input.** Many of them still quote typed words, such as "`remember`/`her` above".
- **Short strings without a direct call were only partly covered.** A one- or two-word string dropped as program vocabulary was seen again only if it went straight into a function call (pass 4). A word put into a variable or table first and read later is the weakest spot.
- **Not every dictionary-unknown word was reviewed.** Pass 4 dropped strings holding a word the pronouncing dictionary does not know, so old forms like `usest` and `grow'st` were not listed.
- **Low scores were sampled, not read.**
  - Of the 1,310 pass-3 strings, 1,232 scored zero or below and were not read.
  - Of pass 2's strings scoring zero or below, I read a random 120. All of them were program text: test names, messages and code.
- **Only one test helper was added.** The file list took test, check and fixture files, plus reader_cases.py. Thirty-seven other modules are imported only by tests, but they are measurement tools and scripts, so they were not searched. One of them, quality/schema_witnesses.py, says itself that some of its rows are "still typed".
- **Strings built while a test runs** are seen only as their pieces.
- **Hand reading is judgement.** A string I read as program text could be a typed line.

## Already marked as kept on purpose (not counted in A)

These places say in a comment that the words stay typed:

- **`KEPT TYPED` marks:**
  - test_lexicon_supplement.py:620 ("I turned thirty-one");
  - test_reader.py:1446 ("we go (oh) 's the night");
  - test_sound_inventory.py:375 (the MEAT words), :624 (father/bother), :976 (window / thin dough) and :1098 (re-write, to-day).
- **`STUCK … still typed` marks:**
  - test_letter_sound.py:378 (ENDINGS), :718 (AFTER_VOWEL), :770, :813 and :1480;
  - test_writing_rhyme_bans.py:651, :1190, :1274, :1332 and :1380. These cover square/anywhere, coordinates/subordinates and defect/effect.
- **`NOT YET DRAWN` or "left typed" marks:**
  - test_relations_null.py:172-179, covering the three typed lines at 181-184;
  - test_screen.py:1109, covering four/own;
  - test_structures.py:607.
- **File-level statements** that number words, single letters, nonsense words and the function words a meter needs stay typed:
  - mcp/test_catalog_form_creation.mjs:94, which includes the number words handed to `rhymesWith`;
  - mcp/test_song_form_recovery.mjs:411 and mcp/form_words_fixture.mjs:6.

## A. Unmarked typed English song lines and words, by file

All paths below are under `lyric-harness/quality/` unless another folder is named. "Not in the collection" means the line is not a line of the 560,034-line song collection.

- **test_revise.py**: typed drafts and lines. None is in the collection.
  - "shine on" at 2864-2881.
  - "he laid it down and made his claim, / an old and worn and common name." at 2969-2970.
  - "the wire hums low across the yard / a freight goes by and shakes the door / i counted every passing car" at 4104-4107, and again at 4225-4228.
  - "i never got the chance to let it go / her pen was scratching at the folded receipt" at 5595-5596.
  - "she turned the key and shut the door / and walked alone into the night / i left my keys …" at 5959-5961, 6118-6120, 6377-6379 and 6576-6577.
  - "she knew the chance was hers to seize" at 6004.
  - "door" at 6094-6098.
  - "we can wait for the pong hold / the weight of it, the chong cold" at 6256-6257.
  - "I sat down with a book to read / and fell asleep across the bed …" at 6317-6320, 6333 and 6359.
  - "we watched the quiet …" at 6464.
  - "Keep the lamp until the dawn / Leave it gone, the dark is long" at 6642.
  - "on" at 6672.
- **test_relations.py**:
  - "The cat sat on the mat / He wore a funny hat / I sang beneath the moon …" at 239-240.
  - sing / singing / love / loving / sung at 604-617.
  - "my love" / "i cannot prove" at 1383, 1394 and 1415.
  - "wind" at 2349-2350.
  - "cold" at 4689.
  - "old eight ate in arms / the cat sat by the door / a dog delivered log today …" at 4814-4821.
- **test_relations_null.py**: "my window" / "fresh thin dough" / "we stay" at 1157.
- **test_mosaic_rhyme.py**:
  - "what is it about / my lights went out" at 147, not in the collection;
  - "my pillow / be still owe" and "my window / fresh thin dough" at 156-157;
  - "her heart was always tender / the letter I will send her" at 159, marked HELD for another reason;
  - "sat a gee" at 185;
  - "the yellow pillow of a fellow / the mellow willow of a cello" at 217;
  - "we carry the evening to the record / … to the night" at 248.
- **test_readability.py**:
  - "i saw the cat (zzzqx)" / "i wore the hat (zzzqx)" at 257-260.
  - cat/hat at 428.
  - "The river took the bridge at dawn / and no one saw the water again / the cattle waded through the silt" at 449-452 and 559.
  - Typed word pairs: now/why at 2454-2473, cat/hat at 2482 and 2507, see/free at 2490, sun/much at 2527-2542, home/alone at 2690.
- **test_capacity.py (mine)**:
  - Carrier lines with typed end words at 215-248, such as "we carry the evening to the bone" and "and no one had to tell us about bin".
  - Typed pairs and words at 72-85, 194-206, 245 and 267-297: bone/sown/bin, wind/find, hair/chair/hire, silver/deliver, taught/thought.
  - The carrier frame itself is typed in program code; see section G.
- **test_capacity_receipt.py**: "hair chair", "wind find", "bone bin" at 104.
- **test_band.py**: see/free at 55-56; sun/much at 92; love/prove at 113; bad/bat at 138; "nation" at 167-168.
- **test_interlocking_chain.py**: cat/hat/moon at 39-41; "cat moon" and "hat day" at 45; cat/hat at 52 and 55.
- **test_null_shapes.py**: cat/moon at 466, wind/find at 499, meadow at 594.
- **test_align.py**: remember/her at 124-135, "get to go"/"receipt" at 171-172, cat/hat at 201.
- **test_mut_band.py**: yellow/belly at 536.
- **test_chance_rate.py**: running/singing at 239.
- **test_taxonomy.py**: quiz at 398, wolf/hound at 401, cat/hat/dog at 810-819. The Finnish and Welsh pairs in this file are left alone (section F).
- **test_g2p.py**: tingly / singly / jingly at 494-504.
- **test_homograph.py**: "apart" at 578.
- **test_readings_seam.py**: "or" at 1102.
- **test_lexicon_supplement.py**: "re-sign" at 339-342; 'tis and wi' at 437-440.
- **test_sound_inventory.py**: "we carry the morning to the light / … to the road" at 830; "it's" at 1092.
- **test_reader.py**:
  - "king-dom" and "king-'s" at 586-587;
  - "Olo run love" at 1730-1731;
  - "night" at 2004;
  - "we go live" / "they all give" at 2622-2634;
  - "Sail the year 1999" / "Sail away home" at 2680.
- **test_letter_sound.py**: hand-picked word tables with no mark:
  - PREFIX at 568, JOINED at 584, MC_UNREAD at 595, ONE_VOWEL at 603, PAIR_ENDINGS at 609 and KEPT_WRONG at 674. Examples: pirouettes, dury, mcleod, richelieu.
  - ALIKE (482), ALIKE_U (520) and SECOND_LETTER (696) are counts pinned from whole-dictionary runs, not hand-picked words.
- **reader_cases.py** (test helper): typed regression lines.
  - REGRESSIONS at 105-139, such as "we sing 4ever", "the year 1999", "Read cafés record", "Sing cafés" and "we drove away (chorus)".
  - V2_REGRESSIONS at 150-178, such as "rock & roll all night", "her eyes burn like a fire", "fly away, off we go" and "an efficient raffle".
  - QUOTE_REGRESSIONS at 180-200: typed elision and quote-mark lines.
- **fixtures/reader_v1_oracle.json and fixtures/reader_v2_mirror.json**: saved records of the reader_cases.py lines above. reader_v2_mirror.json also holds "dog's bone" written about 40 ways, and variants such as "love,night … sing", "sing along … love" and "we sing … tonight".
- **fixtures/capture_reader_v1_oracle.py**: the CLI_CASES lines at 138-145, such as "we sing 4ever -- we sing together"; "zing" at 67.
- **fixtures/reader_v1_checkpoint.json**: "Azure dog ran out the door--", "Azure dog came running in" and "Copper cat came home in 1999". test_lexicon_supplement drew new lines in place of these on 10 Dec, but this saved checkpoint still holds the old typed ones.
- **fixtures/seeded_lines.py**:
  - "Wait for …", "Sing home" and "Walk by …" at 155-156.
  - Typed frames that test a drawn word's part of speech, at 59-69: "the _ of the night", "a _ is here", "_, stone, rope", "we _ the door", "_ it now" and "to _ it".
- **fixtures/function_fixture.blueprint.json**: the hook "a hook line for the reader to find".
- **fixtures/anaphoric.txt**: a whole typed song, 26 lines ("I counted every door along the block …"), read by test_floor.py. sources.tsv lists it as "written for this project".
- **library/test_connection_acceptance.py**: "cat cat" at 345; "cat bat hat" at 429.
- **library/test_form.py**: the rime spellings ay / ee / ow at 425-426.
- **mcp/test_brief_gate.mjs**: a typed four-line draft, Cat / Hut / Sun / Fig, at 934 and 1009.
- **scripts/check_lyrics_gate.js:13, check_lyrics_natural_resize.js:13, check_lyrics_readable_lines.js:17 and check_lyrics_viewport.js:13**: "I sing the quiet song N", repeated 12 or 40 times to fill the page.

## B. Copied published or collection text

"In the collection" means the line was checked and found in the song collection.

- **test_reader.py**: "Meinself--und Gott." at 1863-1868, 2002-2004, 2256 and 2271. It is in the collection.
- **test_mosaic_rhyme.py**:
  - a published couplet from a comic opera at 151-152, again at 196-197 and 276-277. It is not in the collection.
  - "Sweet summer now is by, / And cauld winter is nigh," at 173. It is in the collection.
  - a sonnet quote at 296-297.
- **test_meter_strict.py**: "That time of year thou mayst in me behold" at 31 and 35, and "Tell me not in mournful numbers" at 227-228. Both are in the collection.
- **reader_cases.py**:
  - QUOTE_REGRESSIONS at 182-184: two sonnet lines and "Margaret! Margaret!". "If thou couldst answer …" is in the collection.
  - "Wha 'll buy caller herrin'" and "U--h, Lawdy, ol' lady got rough," in REGRESSIONS. Both are in the collection.
  - "The rose prepar'd" in REGRESSIONS. It was not found in the collection.
- **scripts/test_connection_views.js**: a famous published poem quoted in full at 129-132. It is not in the collection. Its words "watch", "know" and "though" are used as ids at 118, 173 and 401, and in scripts/check_connection_layout_browser.js:345.
- **fixtures/reader_v1_defer_states.json and mcp/fixtures/wall_nested_replay.json**: collection lines, some with a drawn nonsense word in place of the end word. All six checked lines are in the collection.
- **The Gutenberg import tests** copy collection titles and lines: imports/*/test_adapter.py and test_data.py, for example "THE MERRYMAN AND HIS MAID".
- **test_structure_census.py:157-183**: copies of book front matter.

## C. People's names and titles

- **Poets' names:**
  - test_structure_census.py:157-183 and :235: collection file names that hold poets' names; one of them is a tag for a collection file named after a poet.
  - test_meter_strict.py:31: a collection file name that holds a poet's name.
  - scripts/check_library_shell.js:217 and 250: a poet's full name typed into the Library search box.
  - test_mosaic_rhyme.py:149 and 170: comments that name a lyricist and a collection poet, plus an operetta title.
- **reader_cases.py and capture_reader_v1_oracle.py:**
  - a band name ("I love the B-52s");
  - a novel title ("I read Catch-22");
  - a film robot's name ("R2-D2 song");
  - "rock & roll all night", which is close to a well-known song title.
- **test_letter_sound.py:** a celebrity surname (kardashian) in the word tables.

## D. Placeholders and filler (the word itself does not matter)

- Number words standing in as lines: "one two three …" and "ten ten ten …" in mcp/test_catalog_form_creation.mjs, mcp/test_song_form_recovery.mjs, mcp/test_song_form_check.mjs, tests/song-form-creation.test.mjs and scripts/test_lyric_continuations.py. The two mcp files mark them as kept on purpose.
- "x y z z" style letters.
- Made-up non-words: zqx, zzzqx, qzzxv.
- "Alone" repeated 463 or 464 times to fill rows, in scripts/test_library_import.js:165-167.

## E. Requests and chatter typed into the page or the writer (not song text)

- **scripts/check_lyrics_page.js**: "Edit this draft: smooth the wording." at 4797; "the singer" at 6594 and 6640.
- **scripts/check_layout_usability.js**: "make it bluesy" at 1536, "add a fiddle" at 1543 and 1554, "dusty delta blues" at 1853, and the reply at 1817.
- **scripts/check_workbench.js**: the same requests at 369, 386 and 428.
- **test_fit.py**: the refusal phrase "I was not given what I would need to tell" at 611.

## F. Non-English, left alone as the owner ruled

- Welsh lines: test_relations.py, test_verbs.py and test_taxonomy.py (llon/ton).
- Finnish lines: test_taxonomy.py.
- A Somali line: test_relations.py ("hooyo macaan").
- The Welsh fixture: fixtures/m40_ceiriog_nant_y_mynydd.txt.

## G. Typed lines inside the shipped program code that tests repeat

- lyric_harness.py:7857 `_SCREEN_CARRIERS` and capacity.py:487 hold typed carrier lines such as "we carry the evening to the …" and "and no one had to tell us about …".
- These tests repeat those lines: test_capacity.py:62-63, test_schema_report.py:48, test_mosaic_rhyme.py:248 and test_sound_inventory.py:830.
- Changing the program code needs the owner's OK. That is why the carriers are listed here and not fixed.
