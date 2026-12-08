# Song path

What runs when each lyric tool is called, from one profiled run of a supplied song (`node map/trace.mjs --song=FILE`) through the connector, every call in a fresh Python process, so start-up (loading the pronunciation dictionary and tables) shows up in each tool. The deployed connector keeps one warm process and pays it once. Regenerate: `node map/trace.mjs --song=FILE --profile && python3 map/build.py --from-profile`.

## lyric_sweep

Runs `lyric_harness.py` `plan`.

414 named harness functions ran, in 34 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 92%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 75%
    - `lyric_harness.py:_derived_accent_entries` 74%
      - `lyric_harness.py:derive_accent_readings` 71%
  - `lyric_harness.py:_is_vowel` 14%
    - `lyric_harness.py:_base` 9%
- `quality/plan.py:sweep` 4%
  - `quality/plan.py:_sweep_one` 4%
    - `quality/plan.py:make_plan` 4%
      - `quality/plan.py:_redraw_past_joint_gate` 4%

Most time spent inside the function itself: `lyric_harness.py:derive_accent_readings` 14%, `lyric_harness.py:_is_vowel` 9%, `lyric_harness.py:_base` 9%, `lyric_harness.py:_vowel_letters` 7%, `lyric_harness.py:Lexicon.__init__` 7%, `lyric_harness.py:_smoothed` 4%


## lyric_screen

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

736 named harness functions ran, in 38 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:screen_pairs` 82%
  - `quality/revise.py:Reviser.inspect` 53%
    - `quality/revise.py:Reviser.grade` 43%
      - `quality/relations.py:whole_vocabulary_pairs` 23%
      - `quality/relations.py:VocabularyPairResults.resolve_readings` 15%
      - `quality/relations.py:VocabularyPairResults.listed` 8%
    - `quality/revise.py:Reviser._band_findings` 6%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 4%
  - `quality/revise.py:Reviser.__init__` 20%
    - `quality/floor.py:SlopFloor.__init__` 20%
      - `quality/features.py:QualityFeatures.__init__` 10%
      - `quality/field_store.py:attach` 5%
      - `quality/floor.py:_default_lexicon` 4%
  - `lyric_harness.py:end_pair_relations` 9%
    - `quality/relations.py:pair_satisfies_any` 7%
      - `quality/relations.py:cached_builder.get` 3%
      - `quality/relations.py:pinned_phonology` 3%
    - `lyric_harness.py:line_anchors` 4%
      - `lyric_harness.py:syllabify` 9%
      - `quality/lexicon_supplement.py:SupplementedLexicon.pronunciation_variants` 4%
    - `quality/relations.py:build_stream` 4%
      - `quality/phonology/eng.py:English.syllabify` 3%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 22%
  - `lyric_harness.py:Lexicon.__init__` 26%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 16%
      - `lyric_harness.py:_derived_accent_entries` 14%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 5%, `quality/relations.py:evaluate` 4%, `lyric_harness.py:derive_accent_readings` 3%, `quality/relations.py:_set_agree` 2%, `lyric_harness.py:_is_vowel` 2%, `lyric_harness.py:syllabify` 2%


## lyric_plan

Runs `lyric_harness.py` `plan`.

431 named harness functions ran, in 35 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 83%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 69%
    - `lyric_harness.py:_derived_accent_entries` 68%
      - `lyric_harness.py:derive_accent_readings` 64%
  - `lyric_harness.py:_is_vowel` 13%
    - `lyric_harness.py:_base` 8%
- `quality/plan.py:make_plan` 14%
  - `quality/plan.py:_plan_drawn_shape` 14%
    - `quality/catalog_order.py:order` 11%
      - `quality/catalog_order.py:forms` 11%

Most time spent inside the function itself: `lyric_harness.py:derive_accent_readings` 13%, `lyric_harness.py:_is_vowel` 8%, `lyric_harness.py:_base` 8%, `lyric_harness.py:_vowel_letters` 7%, `lyric_harness.py:Lexicon.__init__` 6%, `lyric_harness.py:_smoothed` 3%


## lyric_grade

Runs `lyric_harness.py` `--lexicon-supplement=v2`, `plan`.

1123 named harness functions ran, in 52 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 56%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 41%
    - `lyric_harness.py:_derived_accent_entries` 39%
      - `lyric_harness.py:derive_accent_readings` 37%
      - `lyric_harness.py:_is_vowel` 7%
- `lyric_harness.py:main._print_brief_report` 25%
  - `quality/revise.py:Reviser.grade` 19%
    - `quality/relations.py:line_pairs_for` 13%
      - `quality/relations.py:realise` 13%
    - `quality/relations.py:whole_vocabulary_pairs` 13%
  - `quality/revise.py:Reviser.inspect` 17%
    - `quality/revise.py:Reviser._band_findings` 4%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 4%
  - `quality/revise.py:Reviser.brief` 15%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 20%
- `quality/revise.py:Reviser.__init__` 18%
  - `quality/floor.py:SlopFloor.__init__` 18%
    - `quality/features.py:QualityFeatures.__init__` 8%
      - `quality/features.py:RhymeField.__init__` 6%
    - `quality/field_store.py:attach` 5%
      - `quality/field_store.py:store_identity` 5%
    - `quality/floor.py:_default_lexicon` 4%
      - `quality/phonology/eng.py:_lexicon` 4%
- `quality/plan.py:make_plan` 5%
  - `quality/plan.py:_plan_drawn_shape` 5%
    - `quality/catalog_order.py:order` 4%
      - `quality/catalog_order.py:forms` 4%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 8%, `lyric_harness.py:derive_accent_readings` 7%, `lyric_harness.py:_is_vowel` 5%, `lyric_harness.py:_base` 5%, `lyric_harness.py:_vowel_letters` 4%, `lyric_harness.py:syllabify` 2%


## lyric_revise

Runs `lyric_harness.py` `--integrity`, `--lexicon-supplement=v2`, `plan`.

1276 named harness functions ran, in 49 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/loop.py:revise_loop` 42%
  - `quality/loop.py:_VerdictCache.brief` 32%
    - `quality/loop.py:_VerdictCache._gate` 42%
      - `quality/loop.py:Deadline.step` 42%
    - `quality/phonology/eng.py:English.parses` 6%
      - `lyric_harness.py:syllabify` 11%
      - `quality/lexicon_supplement.py:SupplementedLexicon.pronunciation_variants` 4%
    - `lyric_harness.py:_is_vowel` 4%
    - `quality/loop.py:_VerdictCache._menu` 3%
  - `quality/loop.py:_try_tier1` 4%
    - `quality/loop.py:_VerdictCache.verify` 7%
  - `quality/loop.py:_try_tier2` 3%
  - `quality/loop.py:revise_loop._materialize` 3%
- `lyric_harness.py:Lexicon.__init__` 39%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 24%
    - `lyric_harness.py:_derived_accent_entries` 22%
      - `lyric_harness.py:derive_accent_readings` 21%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 32%
- `quality/revise.py:Reviser.__init__` 28%
  - `quality/floor.py:SlopFloor.__init__` 28%
    - `quality/features.py:QualityFeatures.__init__` 14%
      - `quality/features.py:RhymeField.__init__` 11%
      - `quality/features.py:staged_resources_or_refuse` 4%
    - `quality/field_store.py:attach` 8%
      - `quality/field_store.py:store_identity` 8%
    - `quality/floor.py:_default_lexicon` 6%
      - `quality/phonology/eng.py:_lexicon` 6%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 8%, `lyric_harness.py:derive_accent_readings` 4%, `lyric_harness.py:syllabify` 3%, `lyric_harness.py:_is_vowel` 3%, `lyric_harness.py:_base` 3%, `lyric_harness.py:_vowel_letters` 2%


## lyric_recover

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

589 named harness functions ran, in 37 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/recover.py:recover_file` 66%
  - `quality/recover.py:recover` 66%
    - `quality/relations.py:whole_vocabulary_pairs` 33%
      - `quality/relations.py:line_pairs_for` 44%
      - `quality/relations.py:whole_vocabulary_pairs._build` 10%
    - `quality/relations.py:VocabularyPairResults.listed` 27%
      - `quality/relations.py:VocabularyPairResults.resolve_readings` 27%
    - `lyric_harness.py:_is_vowel` 5%
      - `lyric_harness.py:_base` 3%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 34%
  - `lyric_harness.py:Lexicon.__init__` 41%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 28%
      - `lyric_harness.py:_derived_accent_entries` 27%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 6%, `lyric_harness.py:derive_accent_readings` 5%, `lyric_harness.py:_is_vowel` 3%, `lyric_harness.py:_base` 3%, `quality/relations.py:evaluate` 3%, `lyric_harness.py:_vowel_letters` 3%


## lyric_check

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

805 named harness functions ran, in 45 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:main._print_brief_report` 39%
  - `quality/revise.py:Reviser.inspect` 38%
    - `quality/revise.py:Reviser.grade` 30%
      - `quality/relations.py:whole_vocabulary_pairs` 15%
      - `quality/relations.py:VocabularyPairResults.resolve_readings` 11%
      - `lyric_harness.py:_is_vowel` 4%
    - `quality/revise.py:Reviser._band_findings` 7%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 6%
  - `quality/revise.py:Reviser.brief` 37%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 34%
  - `lyric_harness.py:Lexicon.__init__` 40%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 25%
      - `lyric_harness.py:_derived_accent_entries` 23%
- `quality/revise.py:Reviser.__init__` 33%
  - `quality/floor.py:SlopFloor.__init__` 33%
    - `quality/features.py:QualityFeatures.__init__` 16%
      - `quality/features.py:RhymeField.__init__` 12%
      - `quality/features.py:staged_resources_or_refuse` 4%
    - `quality/field_store.py:attach` 10%
      - `quality/field_store.py:store_identity` 10%
    - `quality/floor.py:_default_lexicon` 7%
      - `quality/phonology/eng.py:_lexicon` 7%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 9%, `lyric_harness.py:derive_accent_readings` 4%, `lyric_harness.py:syllabify` 4%, `quality/relations.py:evaluate` 3%, `lyric_harness.py:_is_vowel` 3%, `lyric_harness.py:_base` 3%


## lyric_verify

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

755 named harness functions ran, in 40 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/revise.py:Reviser.verify` 42%
  - `quality/revise.py:Reviser.inspect` 41%
    - `quality/revise.py:Reviser.grade` 32%
      - `quality/relations.py:whole_vocabulary_pairs` 16%
      - `quality/relations.py:VocabularyPairResults.resolve_readings` 12%
      - `lyric_harness.py:_is_vowel` 4%
    - `quality/revise.py:Reviser._band_findings` 8%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 8%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 35%
  - `lyric_harness.py:Lexicon.__init__` 41%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 24%
      - `lyric_harness.py:_derived_accent_entries` 22%
- `quality/revise.py:Reviser.__init__` 31%
  - `quality/floor.py:SlopFloor.__init__` 31%
    - `quality/features.py:QualityFeatures.__init__` 14%
      - `quality/features.py:RhymeField.__init__` 10%
      - `quality/features.py:staged_resources_or_refuse` 4%
    - `quality/field_store.py:attach` 9%
      - `quality/field_store.py:store_identity` 9%
    - `quality/floor.py:_default_lexicon` 7%
      - `quality/phonology/eng.py:_lexicon` 6%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 10%, `lyric_harness.py:derive_accent_readings` 4%, `lyric_harness.py:syllabify` 4%, `quality/relations.py:evaluate` 3%, `lyric_harness.py:_is_vowel` 3%, `lyric_harness.py:_base` 3%


## lyric_types

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

498 named harness functions ran, in 37 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 77%
  - `lyric_harness.py:Lexicon.__init__` 89%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 64%
      - `lyric_harness.py:_derived_accent_entries` 62%
    - `lyric_harness.py:_is_vowel` 12%
      - `lyric_harness.py:_base` 7%
- `lyric_harness.py:end_pair_relations` 16%
  - `quality/relations.py:pair_satisfies_any` 13%
    - `quality/relations.py:pair_satisfies` 13%
      - `quality/relations.py:evaluate` 13%
- `quality/rhyme_types.py:names_at` 6%
  - `quality/rhyme_types.py:_member_reading_combos` 5%
    - `lyric_harness.py:accents_agree` 5%
      - `lyric_harness.py:_rules_bearing` 5%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 13%, `lyric_harness.py:derive_accent_readings` 12%, `lyric_harness.py:_is_vowel` 8%, `lyric_harness.py:_base` 7%, `lyric_harness.py:_vowel_letters` 6%, `lyric_harness.py:_smoothed` 3%

