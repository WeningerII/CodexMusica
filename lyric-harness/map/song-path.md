# Song path

What runs when each lyric tool is called, from one profiled run of a supplied song (`node map/trace.mjs --song=FILE`) through the connector, every call in a fresh Python process, so start-up (loading the pronunciation dictionary and tables) shows up in each tool. The deployed connector keeps one warm process and pays it once. Regenerate: `node map/trace.mjs --song=FILE --profile && python3 map/build.py --from-profile`.

## lyric_sweep

Runs `lyric_harness.py` `plan`.

461 named harness functions ran, in 34 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 96%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 71%
    - `lyric_harness.py:_derived_accent_entries` 67%
      - `lyric_harness.py:derive_accent_readings` 64%
  - `lyric_harness.py:_is_vowel` 12%
    - `lyric_harness.py:_base` 8%
- `quality/plan.py:sweep` 17%
  - `quality/plan.py:_sweep_one` 17%
    - `quality/plan.py:make_plan` 17%
      - `quality/plan.py:_redraw_past_joint_gate` 17%
  - `quality/plan.py:_bindable_at` 16%
    - `quality/relations.py:placement_bindable` 16%
      - `quality/relations.py:build_stream` 15%

Most time spent inside the function itself: `lyric_harness.py:derive_accent_readings` 13%, `lyric_harness.py:Lexicon.__init__` 12%, `lyric_harness.py:_is_vowel` 8%, `lyric_harness.py:_base` 8%, `lyric_harness.py:_vowel_letters` 7%, `lyric_harness.py:Lexicon._derive_cmu_readings` 4%


## lyric_screen

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

772 named harness functions ran, in 39 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:screen_pairs` 81%
  - `quality/revise.py:Reviser.inspect` 54%
    - `quality/revise.py:Reviser.grade` 28%
      - `quality/relations.py:whole_vocabulary_pairs` 24%
    - `quality/revise.py:Reviser.earned_pair_ban` 19%
      - `quality/revise.py:Reviser.modal_head_evidenced` 19%
    - `quality/revise.py:Reviser._band_findings` 5%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 4%
  - `quality/revise.py:Reviser.__init__` 21%
    - `quality/floor.py:SlopFloor.__init__` 21%
      - `quality/features.py:QualityFeatures.__init__` 11%
      - `quality/field_store.py:attach` 6%
      - `quality/floor.py:_default_lexicon` 4%
  - `lyric_harness.py:end_pair_relations` 5%
    - `lyric_harness.py:line_anchors` 3%
      - `lyric_harness.py:syllabify` 15%
      - `quality/lexicon_supplement.py:SupplementedLexicon.pronunciation_variants` 3%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 23%
  - `lyric_harness.py:Lexicon.__init__` 27%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 17%
      - `lyric_harness.py:_derived_accent_entries` 16%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 5%, `lyric_harness.py:syllabify` 5%, `lyric_harness.py:derive_accent_readings` 3%, `lyric_harness.py:split_phone` 3%, `quality/relations.py:evaluate` 3%, `quality/frequency.py:_count_rows` 2%


## lyric_plan

Runs `lyric_harness.py` `plan`.

452 named harness functions ran, in 34 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 95%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 72%
    - `lyric_harness.py:_derived_accent_entries` 68%
      - `lyric_harness.py:derive_accent_readings` 64%
  - `lyric_harness.py:_is_vowel` 13%
    - `lyric_harness.py:_base` 8%
- `quality/plan.py:make_plan` 16%
  - `quality/plan.py:_redraw_past_joint_gate` 16%
    - `quality/plan.py:_make_plan_candidate` 16%
      - `quality/plan.py:_assign_types` 16%
      - `quality/plan.py:eligible_types` 16%
      - `quality/plan.py:_bindable_at` 16%

Most time spent inside the function itself: `lyric_harness.py:derive_accent_readings` 13%, `lyric_harness.py:Lexicon.__init__` 11%, `lyric_harness.py:_is_vowel` 8%, `lyric_harness.py:_base` 8%, `lyric_harness.py:_vowel_letters` 7%, `lyric_harness.py:Lexicon._derive_cmu_readings` 4%


## lyric_grade

Runs `lyric_harness.py` `--lexicon-supplement=v2`, `plan`.

1042 named harness functions ran, in 48 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 64%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 45%
    - `lyric_harness.py:_derived_accent_entries` 42%
      - `lyric_harness.py:derive_accent_readings` 40%
      - `lyric_harness.py:_is_vowel` 8%
- `lyric_harness.py:main._print_brief_report` 23%
  - `quality/revise.py:Reviser.grade` 17%
    - `quality/relations.py:whole_vocabulary_pairs` 12%
      - `quality/relations.py:line_pairs_for` 12%
    - `quality/plan.py:_bindable_at` 8%
      - `quality/relations.py:placement_bindable` 8%
  - `quality/revise.py:Reviser.inspect` 16%
    - `quality/revise.py:Reviser._band_findings` 4%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 4%
  - `quality/revise.py:Reviser.brief` 14%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 21%
- `quality/revise.py:Reviser.__init__` 17%
  - `quality/floor.py:SlopFloor.__init__` 17%
    - `quality/features.py:QualityFeatures.__init__` 9%
      - `quality/features.py:RhymeField.__init__` 7%
    - `quality/field_store.py:attach` 5%
      - `quality/field_store.py:store_identity` 5%
    - `quality/floor.py:_default_lexicon` 3%
      - `quality/phonology/eng.py:_lexicon` 10%
- `quality/plan.py:make_plan` 8%
  - `quality/plan.py:_redraw_past_joint_gate` 8%
    - `quality/plan.py:_make_plan_candidate` 8%
      - `quality/plan.py:_assign_types` 8%
      - `quality/plan.py:eligible_types` 8%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 10%, `lyric_harness.py:derive_accent_readings` 8%, `lyric_harness.py:_is_vowel` 5%, `lyric_harness.py:_base` 5%, `lyric_harness.py:_vowel_letters` 4%, `lyric_harness.py:Lexicon._derive_cmu_readings` 3%


## lyric_revise

Runs `lyric_harness.py` `--integrity`, `--lexicon-supplement=v2`.

1229 named harness functions ran, in 49 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/loop.py:revise_loop` 44%
  - `quality/loop.py:_VerdictCache.brief` 36%
    - `quality/loop.py:_VerdictCache._gate` 44%
      - `quality/loop.py:Deadline.step` 44%
    - `lyric_harness.py:_is_vowel` 4%
  - `quality/loop.py:_try_tier1` 3%
    - `quality/loop.py:_VerdictCache.verify` 6%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 32%
  - `lyric_harness.py:Lexicon.__init__` 38%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 23%
      - `lyric_harness.py:_derived_accent_entries` 21%
- `quality/revise.py:Reviser.__init__` 26%
  - `quality/floor.py:SlopFloor.__init__` 26%
    - `quality/features.py:QualityFeatures.__init__` 15%
      - `quality/features.py:RhymeField.__init__` 11%
      - `quality/features.py:staged_resources_or_refuse` 4%
    - `quality/field_store.py:attach` 8%
      - `quality/field_store.py:store_identity` 8%
    - `quality/floor.py:_default_lexicon` 3%
      - `quality/phonology/eng.py:_lexicon` 6%
      - `quality/phonology/eng.py:English.parses` 4%
      - `quality/plan.py:_bindable_at` 3%
- `quality/plan.py:make_plan` 3%
  - `quality/plan.py:_redraw_past_joint_gate` 3%
    - `quality/plan.py:_make_plan_candidate` 3%
      - `quality/plan.py:_assign_types` 3%
      - `quality/plan.py:eligible_types` 3%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 8%, `lyric_harness.py:syllabify` 5%, `lyric_harness.py:derive_accent_readings` 4%, `lyric_harness.py:split_phone` 3%, `lyric_harness.py:_is_vowel` 3%, `lyric_harness.py:_base` 3%


## lyric_recover

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

566 named harness functions ran, in 37 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 51%
  - `lyric_harness.py:Lexicon.__init__` 60%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 43%
      - `lyric_harness.py:_derived_accent_entries` 42%
    - `lyric_harness.py:_is_vowel` 8%
      - `lyric_harness.py:_base` 5%
- `quality/recover.py:recover_file` 49%
  - `quality/recover.py:recover` 49%
    - `quality/relations.py:whole_vocabulary_pairs` 37%
      - `quality/relations.py:line_pairs_for` 37%
    - `quality/relations.py:VocabularyPairResults.listed` 6%
      - `quality/relations.py:VocabularyPairResults.resolve_readings` 6%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 8%, `lyric_harness.py:derive_accent_readings` 8%, `lyric_harness.py:_is_vowel` 5%, `lyric_harness.py:_base` 5%, `lyric_harness.py:_vowel_letters` 5%, `quality/relations.py:evaluate` 3%


## lyric_check

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

828 named harness functions ran, in 46 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:main._print_brief_report` 47%
  - `quality/revise.py:Reviser.inspect` 47%
    - `quality/revise.py:Reviser.earned_pair_ban` 26%
      - `quality/revise.py:Reviser.modal_head_evidenced` 26%
    - `quality/revise.py:Reviser.grade` 13%
      - `quality/relations.py:whole_vocabulary_pairs` 10%
      - `lyric_harness.py:_is_vowel` 4%
    - `quality/revise.py:Reviser._band_findings` 7%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 7%
  - `quality/revise.py:Reviser.brief` 46%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 32%
  - `lyric_harness.py:Lexicon.__init__` 36%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 22%
      - `lyric_harness.py:_derived_accent_entries` 21%
- `quality/revise.py:Reviser.__init__` 27%
  - `quality/floor.py:SlopFloor.__init__` 27%
    - `quality/features.py:QualityFeatures.__init__` 14%
      - `quality/features.py:RhymeField.__init__` 10%
      - `quality/features.py:staged_resources_or_refuse` 4%
    - `quality/field_store.py:attach` 8%
      - `quality/field_store.py:store_identity` 8%
    - `quality/floor.py:_default_lexicon` 6%
      - `quality/phonology/eng.py:_lexicon` 5%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 8%, `lyric_harness.py:syllabify` 5%, `lyric_harness.py:derive_accent_readings` 4%, `lyric_harness.py:split_phone` 3%, `quality/frequency.py:_count_rows` 3%, `lyric_harness.py:_is_vowel` 3%


## lyric_verify

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

779 named harness functions ran, in 41 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/revise.py:Reviser.verify` 47%
  - `quality/revise.py:Reviser.inspect` 47%
    - `quality/revise.py:Reviser.earned_pair_ban` 23%
      - `quality/revise.py:Reviser.modal_head_evidenced` 23%
    - `quality/revise.py:Reviser.grade` 16%
      - `quality/relations.py:whole_vocabulary_pairs` 13%
      - `lyric_harness.py:_is_vowel` 4%
    - `quality/revise.py:Reviser._band_findings` 7%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 7%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 32%
  - `lyric_harness.py:Lexicon.__init__` 37%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 23%
      - `lyric_harness.py:_derived_accent_entries` 21%
- `quality/revise.py:Reviser.__init__` 27%
  - `quality/floor.py:SlopFloor.__init__` 27%
    - `quality/features.py:QualityFeatures.__init__` 13%
      - `quality/features.py:RhymeField.__init__` 10%
      - `quality/features.py:staged_resources_or_refuse` 3%
    - `quality/field_store.py:attach` 8%
      - `quality/field_store.py:store_identity` 8%
    - `quality/floor.py:_default_lexicon` 6%
      - `quality/phonology/eng.py:_lexicon` 6%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 8%, `lyric_harness.py:syllabify` 5%, `lyric_harness.py:derive_accent_readings` 4%, `lyric_harness.py:split_phone` 3%, `lyric_harness.py:_is_vowel` 3%, `lyric_harness.py:_base` 3%


## lyric_types

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

513 named harness functions ran, in 36 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 76%
  - `lyric_harness.py:Lexicon.__init__` 89%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 62%
      - `lyric_harness.py:_derived_accent_entries` 61%
    - `lyric_harness.py:_is_vowel` 11%
      - `lyric_harness.py:_base` 7%
- `lyric_harness.py:end_pair_relations` 17%
  - `quality/relations.py:build_stream` 15%
    - `quality/phonology/eng.py:English.tokens_for_line` 14%
      - `quality/phonology/eng.py:English._aside_rule` 14%
  - `lyric_harness.py:_screen_not_applicable` 15%
    - `quality/relations.py:placement_bindable` 15%
- `quality/rhyme_types.py:names_at` 5%
  - `quality/rhyme_types.py:_member_reading_combos` 5%
    - `lyric_harness.py:accents_agree` 5%
      - `lyric_harness.py:_rules_bearing` 5%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 13%, `lyric_harness.py:derive_accent_readings` 12%, `lyric_harness.py:_is_vowel` 7%, `lyric_harness.py:_base` 7%, `lyric_harness.py:_vowel_letters` 7%, `lyric_harness.py:_smoothed` 3%

