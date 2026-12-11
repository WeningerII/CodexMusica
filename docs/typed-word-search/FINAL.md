# Typed-word search: the combined result

This combines the first report (`REPORT.md`) with the three-way sort of the 5,797 strings nobody had read (`sorted-bb8.tsv`, `sorted-jony.tsv`, `sorted-don.tsv`). Every line number is on main 931ec8123.

## Totals

- **Song text typed by hand, with no "kept typed" mark:** 51 test, fixture and test-helper files.
  - 36 of them were already in `REPORT.md`, section A.
  - The three sorts added 15 files, listed below.
- **Typed music-style words fed in as recipe requests:** 5 files, listed below. They are not lyrics, but they are typed words someone picked.
- **The three sorts, by verdict:**

  | Verdict | BB8 | Jony | Don | Total |
  |---|---|---|---|---|
  | typed | 54 | 7 | 12 | 73 |
  | marked | 17 | 0 | 4 | 21 |
  | name | 1 | 0 | 7 | 8 |
  | copied | 0 | 0 | 3 | 3 |
  | non-English | 0 | 0 | 1 | 1 |
  | not | 1,871 | 1,919 | 1,901 | 5,691 |

## How far the sort can be trusted

- **The files are complete.** Each sorted file matches its part row for row, and every verdict is one of the six allowed words.
- **How each sorter read:**
  - Jony read by hand all 851 of his "not" rows whose string is not in the shipped program code.
  - Don checked the code around only a few rows.
  - BB8 did not say how he read.
- **My spot check:** I read a random 120 of the "not" rows that look like plain words, 40 from each part, and none of them was song text.
- **The sorters were not consistent on one kind of row: typed recipe words.**
  - BB8 marked music-style descriptors as typed (`four-on-the-floor kick`, `dusty delta blues`).
  - Jony marked similar ones as not (`loose banjo`, `Imported Bluegrass` in `check_prototype_hosts.js`).
  - They are listed separately below. Under Tony's rule they are still typed words someone chose, so I would count them.
- **Number-word and letter placeholders were also sorted unevenly.**
  - `mcp/test_catalog_form_creation.mjs` has a file comment that keeps them, so BB8 marked them "marked".
  - The same kind of placeholder in Python files has no such comment, so it was sorted "not": for example `zero nine` in `test_catalog_plan.py:782`.

## Added by the sort: song text, 15 files

The changes these need are mostly simple. Nearly every one is a filler line standing in for "some line of a song", so it can be drawn from the collection by seed.

| File | Typed text |
|---|---|
| `mcp/test_battery_archive.mjs` | `Private accepted lyric` at 37, 239 and 253 |
| `mcp/test_battery_repairs.mjs` | `A verified new line` at 8, 62 and 79 |
| `mcp/test_battery_storage.mjs` | `The original lyric` and `The retained lyric` at 101; `The retained lyric` again at 157 |
| `mcp/test_job_store.mjs` | `already accepted line` at 129 and 132; `worker words` at 892; `finished tool words` at 898 and 899 |
| `mcp/test_lyrics_evidence_binding.mjs` | `extra sung lyric` at 245 |
| `mcp/test_meter_admission.mjs` | `the only sung line` at 333 and 600; `a second line` at 813 and 866; `a line no draft holds` at 1314 |
| `mcp/test_reader_client.mjs` | `of a long reading,` at 404 |
| `scripts/check_connection_layout_browser.js` | `WWW punctuation?!` at 529 |
| `scripts/check_library_overcap_offer.js` | `Small selected excerpt` at 36 |
| `scripts/check_lyrics_inspection.js` | `cat bat cat` at 806 and 853, and the draft at line 12 |
| `scripts/check_prototype_hosts.js` | `unsaved words` at 603 |
| `scripts/check_prototype_lanes.js` | `unsaved words` at 440 |
| `scripts/test_library_import.js` | `A different song` at 250. The 463 repeats of `Alone` at 165-167 are already in `REPORT.md`, section D. |
| `scripts/test_library_import_browser.js` | `Must roll back this replacement` at 133 |
| `scripts/test_library_import_shipped.js` | `Keep every older line` at 108 |

**Rows the sort also found in files `REPORT.md` already lists:**
- `mcp/test_brief_gate.mjs`: `cat!` and `SUN...` at 430 and 433.
- `quality/test_reader.py:2447`: a typed variant of a collection line, `U--h, u--h, Lawdy`.
- `quality/fixtures/capture_reader_v1_oracle.py:143`: `U--h, Lawdy -- gaudy`.
- `quality/test_capacity.py:143`: bone/sown, inside the mocked test.
- `quality/test_sound_inventory.py:1094`: `they've`.

## Typed recipe words: 5 files

| File | Typed text |
|---|---|
| `mcp/test.mjs` | A brief and query words at 4740-4746 and 4944: `Folk gospel with deep delta blues…`, `folk gospel`, `appalachian bluegrass` |
| `mcp/test_prompt_provenance.mjs` | Phrases picked for a removal check, at 343-353: `garage rock fuzz`, `worn bitter struggling`, `nylon gut` |
| `scripts/check_connector_contract.js` | A search query at 694: `tape ribbon fuzz underwater` |
| `scripts/check_genre_bound_iconic.js` | Descriptor inputs at 33-64: `four-on-the-floor kick`, `two-step shuffle`, and the negatives `four layer system`, `clip on` |
| `scripts/check_layout_usability.js` | Chat requests and a mocked reply at 1536-1853 and 2963-2964. These are already in `REPORT.md`, section E. |

**What these could become instead of typed text:**
- `check_genre_bound_iconic.js`:
  - Its positives can READ the signature list FROM PROGRAM (`translate.js`), then GENERATE the hyphen, space and case variants by rule.
  - Its negatives can DERIVE from the catalog: every descriptor in the 7,755 traditions that holds a signature's words but not the signature as consecutive words must not bind. Its own comment says a sweep found 14 such recipes.
- The other four can DRAW real descriptors and genre names from the catalog by seed.

## Names, copied text and marks added by the sort

- **Names:**
  - `quality/test_corpus_audit.py:1248-1249`: `B. TAYLOR.`, a byline copied from a book.
  - `quality/test_structure_census.py:172` and `:177`: `And--Ms` and `Faire--Ms`, item titles from the same copied front matter `REPORT.md` lists.
  - `quality/test_letter_sound.py:724-725`: louella, inoue and kauai, in the AFTER_VOWEL rows.
  - `scripts/check_library_no_decompression.js:37`: `cym alun strict`, a collection file id.
- **Copied:**
  - `imports/gutenberg-next-ten/13646/test_adapter.py:21`: `Fiddle-de-dee`.
  - `imports/gutenberg-ten/21300/test_data.py:15`: `Whoo-a-whoo-a-whoo-a-whoo.`
  - `quality/test_reader.py:3600`: a collection line.
- **Marked:**
  - The number-word and letter lines in `mcp/test_catalog_form_creation.mjs`.
  - `a b d` in `mcp/test_song_form_recovery.mjs:329`.
  - The `KEPT TYPED` places `REPORT.md` already lists.
  - Tony has since ruled that nothing stays typed, so every one of these now needs a way to go too.
- **Non-English:** one Welsh line in `quality/test_relations.py:4813`, left alone.
