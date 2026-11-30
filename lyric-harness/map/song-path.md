# Song path

What runs when each lyric tool is called, from one profiled run of a supplied song (`node map/trace.mjs --song=FILE`) through the connector, every call in a fresh Python process, so start-up (loading the pronunciation dictionary and tables) shows up in each tool. The deployed connector keeps one warm process and pays it once. Regenerate: `node map/trace.mjs --song=FILE --profile && python3 map/build.py --from-profile`.

## lyric_sweep

Runs `lyric_harness.py` `plan`.

456 named harness functions ran, in 34 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 95%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 69%
    - `lyric_harness.py:_derived_accent_entries` 66%
      - `lyric_harness.py:derive_accent_readings` 62%
  - `lyric_harness.py:_is_vowel` 12%
    - `lyric_harness.py:_base` 8%
- `quality/plan.py:sweep` 18%
  - `quality/plan.py:_sweep_one` 18%
    - `quality/plan.py:make_plan` 18%
      - `quality/plan.py:_redraw_past_joint_gate` 18%
  - `quality/plan.py:_bindable_at` 18%
    - `quality/relations.py:placement_bindable` 18%
      - `quality/relations.py:build_stream` 16%

Most time spent inside the function itself: `lyric_harness.py:derive_accent_readings` 13%, `lyric_harness.py:Lexicon.__init__` 12%, `lyric_harness.py:_is_vowel` 8%, `lyric_harness.py:_base` 8%, `lyric_harness.py:_vowel_letters` 7%, `lyric_harness.py:Lexicon._derive_cmu_readings` 4%


## lyric_screen

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

773 named harness functions ran, in 39 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:screen_pairs` 90%
  - `quality/revise.py:Reviser.inspect` 73%
    - `quality/floor.py:SlopFloor.check` 43%
      - `quality/features.py:QualityFeatures._predictability` 43%
    - `quality/revise.py:Reviser.grade` 16%
      - `quality/relations.py:whole_vocabulary_pairs` 14%
    - `quality/revise.py:Reviser.earned_pair_ban` 10%
      - `quality/revise.py:Reviser.modal_head_evidenced` 10%
  - `quality/revise.py:Reviser.__init__` 14%
    - `quality/floor.py:SlopFloor.__init__` 14%
      - `quality/features.py:QualityFeatures.__init__` 8%
      - `quality/field_store.py:attach` 3%
  - `lyric_harness.py:end_pair_relations` 3%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 12%
  - `lyric_harness.py:Lexicon.__init__` 14%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 9%
      - `lyric_harness.py:_derived_accent_entries` 8%

Most time spent inside the function itself: `lyric_harness.py:score` 12%, `lyric_harness.py:shared_ending` 4%, `lyric_harness.py:channel_agreement` 3%, `lyric_harness.py:cluster_sim` 3%, `lyric_harness.py:Lexicon.__init__` 2%, `lyric_harness.py:cons_sim` 2%


## lyric_plan

Runs `lyric_harness.py` `plan`.

456 named harness functions ran, in 34 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 95%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 70%
    - `lyric_harness.py:_derived_accent_entries` 66%
      - `lyric_harness.py:derive_accent_readings` 63%
  - `lyric_harness.py:_is_vowel` 12%
    - `lyric_harness.py:_base` 8%
- `quality/plan.py:make_plan` 19%
  - `quality/plan.py:_redraw_past_joint_gate` 19%
    - `quality/plan.py:_make_plan_candidate` 19%
      - `quality/plan.py:_assign_types` 19%
      - `quality/plan.py:eligible_types` 19%
      - `quality/plan.py:_bindable_at` 18%

Most time spent inside the function itself: `lyric_harness.py:derive_accent_readings` 13%, `lyric_harness.py:Lexicon.__init__` 12%, `lyric_harness.py:_is_vowel` 8%, `lyric_harness.py:_base` 8%, `lyric_harness.py:_vowel_letters` 7%, `lyric_harness.py:Lexicon._derive_cmu_readings` 4%


## lyric_grade

Runs `lyric_harness.py` `--lexicon-supplement=v2`, `plan`.

1046 named harness functions ran, in 48 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 60%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 43%
    - `lyric_harness.py:_derived_accent_entries` 39%
      - `lyric_harness.py:derive_accent_readings` 37%
      - `lyric_harness.py:_is_vowel` 7%
      - `quality/plan.py:_bindable_at` 7%
- `lyric_harness.py:main._print_brief_report` 23%
  - `quality/revise.py:Reviser.grade` 17%
    - `quality/relations.py:whole_vocabulary_pairs` 11%
      - `quality/relations.py:line_pairs_for` 12%
    - `quality/relations.py:pair_failed_parts_any` 3%
  - `quality/revise.py:Reviser.inspect` 16%
    - `quality/revise.py:Reviser._band_findings` 4%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 4%
  - `quality/revise.py:Reviser.brief` 14%
- `quality/revise.py:Reviser.__init__` 21%
  - `quality/floor.py:SlopFloor.__init__` 21%
    - `quality/features.py:QualityFeatures.__init__` 13%
      - `quality/features.py:staged_resources_or_refuse` 7%
      - `quality/features.py:RhymeField.__init__` 6%
    - `quality/field_store.py:attach` 5%
      - `quality/field_store.py:store_identity` 5%
    - `quality/floor.py:_default_lexicon` 3%
      - `quality/phonology/eng.py:_lexicon` 9%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 20%
- `quality/plan.py:make_plan` 7%
  - `quality/plan.py:_redraw_past_joint_gate` 7%
    - `quality/plan.py:_make_plan_candidate` 7%
      - `quality/plan.py:_assign_types` 7%
      - `quality/plan.py:eligible_types` 7%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 8%, `lyric_harness.py:derive_accent_readings` 8%, `lyric_harness.py:_is_vowel` 5%, `lyric_harness.py:_base` 5%, `lyric_harness.py:_vowel_letters` 4%, `lyric_harness.py:Lexicon._derive_cmu_readings` 4%


## lyric_revise

Runs `lyric_harness.py` `--integrity`, `--lexicon-supplement=v2`, `plan`.

1235 named harness functions ran, in 49 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/loop.py:revise_loop` 41%
  - `quality/loop.py:_VerdictCache.brief` 33%
    - `quality/loop.py:_VerdictCache._gate` 41%
      - `quality/loop.py:Deadline.step` 41%
    - `lyric_harness.py:_is_vowel` 4%
    - `quality/phonology/eng.py:English.parses` 3%
      - `lyric_harness.py:syllabify` 14%
      - `quality/plan.py:_bindable_at` 3%
- `lyric_harness.py:Lexicon.__init__` 35%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 23%
    - `lyric_harness.py:_derived_accent_entries` 21%
      - `lyric_harness.py:derive_accent_readings` 20%
- `quality/revise.py:Reviser.__init__` 30%
  - `quality/floor.py:SlopFloor.__init__` 30%
    - `quality/features.py:QualityFeatures.__init__` 20%
      - `quality/features.py:staged_resources_or_refuse` 10%
      - `quality/features.py:RhymeField.__init__` 10%
    - `quality/field_store.py:attach` 7%
      - `quality/field_store.py:store_identity` 7%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 29%
- `quality/plan.py:make_plan` 3%
  - `quality/plan.py:_redraw_past_joint_gate` 3%
    - `quality/plan.py:_make_plan_candidate` 3%
      - `quality/plan.py:_assign_types` 3%
      - `quality/plan.py:eligible_types` 3%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 5%, `lyric_harness.py:derive_accent_readings` 4%, `lyric_harness.py:syllabify` 4%, `lyric_harness.py:split_phone` 3%, `lyric_harness.py:_is_vowel` 3%, `lyric_harness.py:Lexicon._derive_cmu_readings` 3%


## lyric_recover

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

566 named harness functions ran, in 37 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/recover.py:recover_file` 50%
  - `quality/recover.py:recover` 50%
    - `quality/relations.py:whole_vocabulary_pairs` 37%
      - `quality/relations.py:line_pairs_for` 38%
    - `lyric_harness.py:_is_vowel` 8%
      - `lyric_harness.py:_base` 5%
    - `quality/relations.py:VocabularyPairResults.listed` 6%
      - `quality/relations.py:VocabularyPairResults.resolve_readings` 6%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 49%
  - `lyric_harness.py:Lexicon.__init__` 59%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 42%
      - `lyric_harness.py:_derived_accent_entries` 41%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 8%, `lyric_harness.py:derive_accent_readings` 8%, `lyric_harness.py:_is_vowel` 5%, `lyric_harness.py:_base` 5%, `lyric_harness.py:_vowel_letters` 5%, `quality/relations.py:evaluate` 3%


## lyric_check

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

829 named harness functions ran, in 46 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:main._print_brief_report` 52%
  - `quality/revise.py:Reviser.inspect` 52%
    - `quality/revise.py:Reviser.earned_pair_ban` 19%
      - `quality/revise.py:Reviser.modal_head_evidenced` 19%
    - `quality/floor.py:SlopFloor.check` 15%
      - `quality/features.py:QualityFeatures._predictability` 15%
      - `lyric_harness.py:_is_vowel` 3%
    - `quality/revise.py:Reviser.grade` 11%
      - `quality/relations.py:whole_vocabulary_pairs` 8%
    - `quality/revise.py:Reviser._band_findings` 4%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 3%
  - `quality/revise.py:Reviser.brief` 51%
- `quality/revise.py:Reviser.__init__` 27%
  - `quality/floor.py:SlopFloor.__init__` 27%
    - `quality/features.py:QualityFeatures.__init__` 17%
      - `quality/features.py:staged_resources_or_refuse` 9%
      - `quality/features.py:RhymeField.__init__` 8%
    - `quality/field_store.py:attach` 6%
      - `quality/field_store.py:store_identity` 6%
    - `quality/floor.py:_default_lexicon` 5%
      - `quality/phonology/eng.py:_lexicon` 5%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 23%
  - `lyric_harness.py:Lexicon.__init__` 28%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 18%
      - `lyric_harness.py:_derived_accent_entries` 17%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 4%, `lyric_harness.py:score` 4%, `lyric_harness.py:derive_accent_readings` 3%, `lyric_harness.py:syllabify` 3%, `lyric_harness.py:split_phone` 3%, `quality/frequency.py:_count_rows` 2%


## lyric_verify

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

779 named harness functions ran, in 41 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/revise.py:Reviser.verify` 44%
  - `quality/revise.py:Reviser.inspect` 44%
    - `quality/revise.py:Reviser.earned_pair_ban` 21%
      - `quality/revise.py:Reviser.modal_head_evidenced` 21%
    - `quality/revise.py:Reviser.grade` 16%
      - `quality/relations.py:whole_vocabulary_pairs` 11%
      - `lyric_harness.py:_is_vowel` 4%
      - `quality/rhyme_types.py:coarse_relation_consensus` 3%
    - `quality/revise.py:Reviser._band_findings` 6%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 6%
- `quality/revise.py:Reviser.__init__` 32%
  - `quality/floor.py:SlopFloor.__init__` 32%
    - `quality/features.py:QualityFeatures.__init__` 20%
      - `quality/features.py:staged_resources_or_refuse` 10%
      - `quality/features.py:RhymeField.__init__` 10%
    - `quality/field_store.py:attach` 7%
      - `quality/field_store.py:store_identity` 7%
    - `quality/floor.py:_default_lexicon` 5%
      - `quality/phonology/eng.py:_lexicon` 5%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 29%
  - `lyric_harness.py:Lexicon.__init__` 33%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 21%
      - `lyric_harness.py:_derived_accent_entries` 19%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 7%, `lyric_harness.py:derive_accent_readings` 4%, `lyric_harness.py:syllabify` 3%, `lyric_harness.py:split_phone` 3%, `quality/frequency.py:_count_rows` 3%, `lyric_harness.py:_is_vowel` 2%


## lyric_types

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

513 named harness functions ran, in 36 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 76%
  - `lyric_harness.py:Lexicon.__init__` 90%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 64%
      - `lyric_harness.py:_derived_accent_entries` 63%
    - `lyric_harness.py:_is_vowel` 12%
      - `lyric_harness.py:_base` 8%
- `lyric_harness.py:end_pair_relations` 17%
  - `quality/relations.py:build_stream` 14%
    - `quality/phonology/eng.py:English.tokens_for_line` 14%
      - `quality/phonology/eng.py:English._aside_rule` 14%
  - `lyric_harness.py:_screen_not_applicable` 14%
    - `quality/relations.py:placement_bindable` 14%
- `quality/rhyme_types.py:names_at` 5%
  - `quality/rhyme_types.py:_member_reading_combos` 4%
    - `lyric_harness.py:accents_agree` 4%
      - `lyric_harness.py:_rules_bearing` 4%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 12%, `lyric_harness.py:derive_accent_readings` 12%, `lyric_harness.py:_is_vowel` 8%, `lyric_harness.py:_base` 8%, `lyric_harness.py:_vowel_letters` 7%, `lyric_harness.py:_smoothed` 3%

