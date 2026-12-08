# Song path

What runs when each lyric tool is called, from one profiled run of a supplied song (`node map/trace.mjs --song=FILE`) through the connector, every call in a fresh Python process, so start-up (loading the pronunciation dictionary and tables) shows up in each tool. The deployed connector keeps one warm process and pays it once. Regenerate: `node map/trace.mjs --song=FILE --profile && python3 map/build.py --from-profile`.

## lyric_sweep

Runs `lyric_harness.py` `plan`.

416 named harness functions ran, in 34 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 90%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 73%
    - `lyric_harness.py:_derived_accent_entries` 72%
      - `lyric_harness.py:derive_accent_readings` 69%
  - `lyric_harness.py:_is_vowel` 13%
    - `lyric_harness.py:_base` 8%
- `quality/plan.py:sweep` 3%
  - `quality/plan.py:_sweep_one` 3%
    - `quality/plan.py:make_plan` 3%
      - `quality/plan.py:_redraw_past_joint_gate` 3%

Most time spent inside the function itself: `lyric_harness.py:derive_accent_readings` 14%, `lyric_harness.py:_is_vowel` 8%, `lyric_harness.py:_base` 8%, `lyric_harness.py:_vowel_letters` 7%, `lyric_harness.py:Lexicon.__init__` 7%, `lyric_harness.py:_smoothed` 3%


## lyric_screen

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

771 named harness functions ran, in 39 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:screen_pairs` 90%
  - `quality/revise.py:Reviser.inspect` 72%
    - `quality/floor.py:SlopFloor.check` 41%
      - `quality/features.py:QualityFeatures._predictability` 41%
    - `quality/revise.py:Reviser.grade` 15%
      - `quality/relations.py:whole_vocabulary_pairs` 13%
    - `quality/revise.py:Reviser.earned_pair_ban` 11%
      - `quality/revise.py:Reviser.modal_head_evidenced` 11%
    - `quality/revise.py:Reviser._band_findings` 4%
  - `quality/revise.py:Reviser.__init__` 15%
    - `quality/floor.py:SlopFloor.__init__` 15%
      - `quality/features.py:QualityFeatures.__init__` 9%
      - `quality/field_store.py:attach` 3%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 12%
  - `lyric_harness.py:Lexicon.__init__` 15%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 9%
      - `lyric_harness.py:_derived_accent_entries` 8%

Most time spent inside the function itself: `lyric_harness.py:score` 12%, `lyric_harness.py:shared_ending` 4%, `lyric_harness.py:Lexicon.__init__` 3%, `lyric_harness.py:channel_agreement` 3%, `lyric_harness.py:cluster_sim` 3%, `lyric_harness.py:syllabify` 2%


## lyric_plan

Runs `lyric_harness.py` `plan`.

435 named harness functions ran, in 35 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 82%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 68%
    - `lyric_harness.py:_derived_accent_entries` 67%
      - `lyric_harness.py:derive_accent_readings` 64%
  - `lyric_harness.py:_is_vowel` 13%
    - `lyric_harness.py:_base` 8%
- `quality/plan.py:make_plan` 13%
  - `quality/plan.py:_plan_drawn_shape` 13%
    - `quality/catalog_order.py:order` 10%
      - `quality/catalog_order.py:forms` 10%

Most time spent inside the function itself: `lyric_harness.py:derive_accent_readings` 13%, `lyric_harness.py:_is_vowel` 8%, `lyric_harness.py:_base` 8%, `lyric_harness.py:_vowel_letters` 7%, `lyric_harness.py:Lexicon.__init__` 6%, `lyric_harness.py:_smoothed` 3%


## lyric_grade

Runs `lyric_harness.py` `--lexicon-supplement=v2`, `plan`.

1106 named harness functions ran, in 51 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 52%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 39%
    - `lyric_harness.py:_derived_accent_entries` 37%
      - `lyric_harness.py:derive_accent_readings` 36%
      - `lyric_harness.py:_is_vowel` 7%
- `quality/revise.py:Reviser.__init__` 24%
  - `quality/floor.py:SlopFloor.__init__` 24%
    - `quality/features.py:QualityFeatures.__init__` 14%
      - `quality/features.py:staged_resources_or_refuse` 7%
      - `quality/features.py:RhymeField.__init__` 7%
    - `quality/field_store.py:attach` 5%
      - `quality/field_store.py:store_identity` 5%
    - `quality/floor.py:_default_lexicon` 4%
      - `quality/phonology/eng.py:_lexicon` 4%
- `lyric_harness.py:main._print_brief_report` 22%
  - `quality/revise.py:Reviser.grade` 17%
    - `quality/relations.py:whole_vocabulary_pairs` 13%
      - `quality/relations.py:line_pairs_for` 13%
  - `quality/revise.py:Reviser.inspect` 15%
    - `quality/revise.py:Reviser._band_findings` 3%
  - `quality/revise.py:Reviser.brief` 13%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 18%
- `quality/plan.py:make_plan` 5%
  - `quality/plan.py:_plan_drawn_shape` 5%
    - `quality/catalog_order.py:order` 4%
      - `quality/catalog_order.py:forms` 4%

Most time spent inside the function itself: `lyric_harness.py:derive_accent_readings` 7%, `lyric_harness.py:Lexicon.__init__` 6%, `lyric_harness.py:_is_vowel` 5%, `lyric_harness.py:_base` 4%, `lyric_harness.py:_vowel_letters` 4%, `lyric_harness.py:syllabify` 2%


## lyric_revise

Runs `lyric_harness.py` `--integrity`, `--lexicon-supplement=v2`, `plan`.

1220 named harness functions ran, in 49 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/loop.py:revise_loop` 37%
  - `quality/loop.py:_VerdictCache.brief` 25%
    - `quality/loop.py:_VerdictCache._gate` 37%
      - `quality/loop.py:Deadline.step` 37%
    - `quality/phonology/eng.py:English.parses` 7%
      - `lyric_harness.py:syllabify` 11%
      - `quality/lexicon_supplement.py:SupplementedLexicon.pronunciation_variants` 6%
      - `lyric_harness.py:_is_vowel` 4%
    - `quality/loop.py:_VerdictCache._menu` 4%
  - `quality/loop.py:_try_tier1` 5%
    - `quality/loop.py:_VerdictCache.verify` 8%
  - `quality/loop.py:_VerdictCache.inspect` 4%
  - `quality/loop.py:revise_loop._materialize` 4%
  - `quality/loop.py:_try_tier2` 3%
- `lyric_harness.py:Lexicon.__init__` 36%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 24%
    - `lyric_harness.py:_derived_accent_entries` 20%
      - `lyric_harness.py:derive_accent_readings` 19%
- `quality/revise.py:Reviser.__init__` 32%
  - `quality/floor.py:SlopFloor.__init__` 32%
    - `quality/features.py:QualityFeatures.__init__` 20%
      - `quality/features.py:staged_resources_or_refuse` 10%
      - `quality/features.py:RhymeField.__init__` 10%
    - `quality/field_store.py:attach` 7%
      - `quality/field_store.py:store_identity` 7%
    - `quality/floor.py:_default_lexicon` 5%
      - `quality/phonology/eng.py:_lexicon` 5%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 28%
- `quality/plan.py:make_plan` 4%
  - `quality/plan.py:_plan_drawn_shape` 4%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 5%, `lyric_harness.py:derive_accent_readings` 4%, `lyric_harness.py:Lexicon._derive_cmu_readings` 4%, `lyric_harness.py:syllabify` 3%, `lyric_harness.py:_is_vowel` 3%, `lyric_harness.py:_base` 2%


## lyric_recover

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

570 named harness functions ran, in 38 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/recover.py:recover_file` 51%
  - `quality/recover.py:recover` 51%
    - `quality/relations.py:whole_vocabulary_pairs` 35%
      - `quality/relations.py:line_pairs_for` 35%
      - `quality/relations.py:whole_vocabulary_pairs._build` 4%
    - `lyric_harness.py:_is_vowel` 8%
      - `lyric_harness.py:_base` 5%
    - `quality/relations.py:VocabularyPairResults.listed` 7%
      - `quality/relations.py:VocabularyPairResults.resolve_readings` 7%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 49%
  - `lyric_harness.py:Lexicon.__init__` 57%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 42%
      - `lyric_harness.py:_derived_accent_entries` 41%

Most time spent inside the function itself: `lyric_harness.py:derive_accent_readings` 8%, `lyric_harness.py:Lexicon.__init__` 8%, `lyric_harness.py:_is_vowel` 5%, `lyric_harness.py:_base` 5%, `lyric_harness.py:_vowel_letters` 4%, `quality/relations.py:evaluate` 3%


## lyric_check

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

831 named harness functions ran, in 46 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:main._print_brief_report` 52%
  - `quality/revise.py:Reviser.inspect` 51%
    - `quality/revise.py:Reviser.earned_pair_ban` 18%
      - `quality/revise.py:Reviser.modal_head_evidenced` 18%
    - `quality/floor.py:SlopFloor.check` 15%
      - `quality/features.py:QualityFeatures._predictability` 15%
    - `quality/revise.py:Reviser.grade` 11%
      - `quality/relations.py:whole_vocabulary_pairs` 9%
    - `quality/revise.py:Reviser._band_findings` 6%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 6%
  - `quality/revise.py:Reviser.brief` 51%
- `quality/revise.py:Reviser.__init__` 27%
  - `quality/floor.py:SlopFloor.__init__` 27%
    - `quality/features.py:QualityFeatures.__init__` 16%
      - `quality/features.py:staged_resources_or_refuse` 8%
      - `quality/features.py:RhymeField.__init__` 8%
    - `quality/field_store.py:attach` 6%
      - `quality/field_store.py:store_identity` 6%
    - `quality/floor.py:_default_lexicon` 5%
      - `quality/phonology/eng.py:_lexicon` 5%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 26%
  - `lyric_harness.py:Lexicon.__init__` 30%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 18%
      - `lyric_harness.py:_derived_accent_entries` 16%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 7%, `lyric_harness.py:score` 4%, `lyric_harness.py:syllabify` 4%, `lyric_harness.py:derive_accent_readings` 3%, `lyric_harness.py:split_phone` 2%, `quality/frequency.py:_count_rows` 2%


## lyric_verify

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

784 named harness functions ran, in 41 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/revise.py:Reviser.verify` 45%
  - `quality/revise.py:Reviser.inspect` 45%
    - `quality/revise.py:Reviser.earned_pair_ban` 21%
      - `quality/revise.py:Reviser.modal_head_evidenced` 21%
    - `quality/revise.py:Reviser.grade` 15%
      - `quality/relations.py:whole_vocabulary_pairs` 12%
      - `lyric_harness.py:_is_vowel` 4%
    - `quality/revise.py:Reviser._band_findings` 7%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 7%
- `quality/revise.py:Reviser.__init__` 31%
  - `quality/floor.py:SlopFloor.__init__` 31%
    - `quality/features.py:QualityFeatures.__init__` 19%
      - `quality/features.py:staged_resources_or_refuse` 10%
      - `quality/features.py:RhymeField.__init__` 9%
    - `quality/field_store.py:attach` 7%
      - `quality/field_store.py:store_identity` 7%
    - `quality/floor.py:_default_lexicon` 5%
      - `quality/phonology/eng.py:_lexicon` 5%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 29%
  - `lyric_harness.py:Lexicon.__init__` 33%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 20%
      - `lyric_harness.py:_derived_accent_entries` 19%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 7%, `lyric_harness.py:syllabify` 5%, `lyric_harness.py:derive_accent_readings` 4%, `lyric_harness.py:split_phone` 3%, `quality/frequency.py:_count_rows` 3%, `lyric_harness.py:_is_vowel` 2%


## lyric_types

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

519 named harness functions ran, in 36 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 71%
  - `lyric_harness.py:Lexicon.__init__` 86%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 60%
      - `lyric_harness.py:_derived_accent_entries` 59%
    - `lyric_harness.py:_is_vowel` 11%
      - `lyric_harness.py:_base` 7%
- `lyric_harness.py:end_pair_relations` 22%
  - `quality/relations.py:pair_satisfies_any` 16%
    - `quality/relations.py:pair_satisfies` 16%
      - `quality/relations.py:evaluate` 16%
- `quality/rhyme_types.py:names_at` 5%
  - `quality/rhyme_types.py:_member_reading_combos` 5%
    - `lyric_harness.py:accents_agree` 5%
      - `lyric_harness.py:_rules_bearing` 5%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 13%, `lyric_harness.py:derive_accent_readings` 11%, `lyric_harness.py:_is_vowel` 7%, `lyric_harness.py:_base` 7%, `lyric_harness.py:_vowel_letters` 6%, `lyric_harness.py:_smoothed` 3%

