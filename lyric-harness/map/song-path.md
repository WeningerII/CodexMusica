# Song path

What runs when each lyric tool is called, from one profiled run of a supplied song (`node map/trace.mjs --song=FILE`) through the connector, every call in a fresh Python process, so start-up (loading the pronunciation dictionary and tables) shows up in each tool. The deployed connector keeps one warm process and pays it once. Regenerate: `node map/trace.mjs --song=FILE --profile && python3 map/build.py --from-profile`.

## lyric_sweep

Runs `lyric_harness.py` `plan`.

414 named harness functions ran, in 34 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 92%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 78%
    - `lyric_harness.py:_derived_accent_entries` 77%
      - `lyric_harness.py:derive_accent_readings` 72%
  - `lyric_harness.py:_is_vowel` 14%
    - `lyric_harness.py:_base` 9%
- `quality/plan.py:sweep` 4%
  - `quality/plan.py:_sweep_one` 4%
    - `quality/plan.py:make_plan` 4%
      - `quality/plan.py:_redraw_past_joint_gate` 4%

Most time spent inside the function itself: `lyric_harness.py:derive_accent_readings` 14%, `lyric_harness.py:_is_vowel` 9%, `lyric_harness.py:_base` 9%, `lyric_harness.py:_vowel_letters` 8%, `lyric_harness.py:Lexicon.__init__` 6%, `lyric_harness.py:_smoothed` 4%


## lyric_screen

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

737 named harness functions ran, in 38 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:screen_pairs` 90%
  - `quality/revise.py:Reviser.inspect` 73%
    - `quality/floor.py:SlopFloor.check` 44%
      - `quality/features.py:QualityFeatures._predictability` 44%
    - `quality/revise.py:Reviser.grade` 25%
      - `quality/relations.py:whole_vocabulary_pairs` 13%
      - `quality/relations.py:VocabularyPairResults.resolve_readings` 9%
      - `quality/relations.py:VocabularyPairResults.listed` 5%
    - `quality/revise.py:Reviser._band_findings` 4%
  - `quality/revise.py:Reviser.__init__` 11%
    - `quality/floor.py:SlopFloor.__init__` 11%
      - `quality/features.py:QualityFeatures.__init__` 5%
      - `quality/field_store.py:attach` 3%
  - `lyric_harness.py:end_pair_relations` 5%
    - `quality/relations.py:pair_satisfies_any` 4%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 13%
  - `lyric_harness.py:Lexicon.__init__` 15%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 9%
      - `lyric_harness.py:_derived_accent_entries` 8%

Most time spent inside the function itself: `lyric_harness.py:score` 12%, `lyric_harness.py:shared_ending` 4%, `lyric_harness.py:channel_agreement` 4%, `lyric_harness.py:Lexicon.__init__` 3%, `lyric_harness.py:cluster_sim` 3%, `quality/relations.py:evaluate` 2%


## lyric_plan

Runs `lyric_harness.py` `plan`.

426 named harness functions ran, in 36 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 85%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 70%
    - `lyric_harness.py:_derived_accent_entries` 69%
      - `lyric_harness.py:derive_accent_readings` 66%
  - `lyric_harness.py:_is_vowel` 12%
    - `lyric_harness.py:_base` 8%
- `quality/plan.py:make_plan` 11%
  - `quality/plan.py:_plan_drawn_shape` 11%
    - `quality/catalog_draw.py:order` 8%
      - `quality/catalog_draw.py:forms` 8%

Most time spent inside the function itself: `lyric_harness.py:derive_accent_readings` 13%, `lyric_harness.py:_is_vowel` 8%, `lyric_harness.py:_base` 8%, `lyric_harness.py:_vowel_letters` 7%, `lyric_harness.py:Lexicon.__init__` 6%, `lyric_harness.py:_smoothed` 3%


## lyric_grade

Runs `lyric_harness.py` `--lexicon-supplement=v2`, `plan`.

1091 named harness functions ran, in 52 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:Lexicon.__init__` 55%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 40%
    - `lyric_harness.py:_derived_accent_entries` 39%
      - `lyric_harness.py:derive_accent_readings` 37%
      - `lyric_harness.py:_is_vowel` 7%
      - `quality/phonology/eng.py:English.parses` 3%
- `lyric_harness.py:main._print_brief_report` 29%
  - `quality/revise.py:Reviser.grade` 22%
    - `quality/relations.py:line_pairs_for` 15%
      - `quality/relations.py:realise` 14%
    - `quality/relations.py:whole_vocabulary_pairs` 14%
  - `quality/revise.py:Reviser.inspect` 20%
    - `quality/revise.py:Reviser._band_findings` 5%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 5%
  - `quality/revise.py:Reviser.brief` 17%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 20%
- `quality/revise.py:Reviser.__init__` 17%
  - `quality/floor.py:SlopFloor.__init__` 17%
    - `quality/features.py:QualityFeatures.__init__` 8%
      - `quality/features.py:RhymeField.__init__` 6%
    - `quality/field_store.py:attach` 5%
      - `quality/field_store.py:store_identity` 5%
    - `quality/floor.py:_default_lexicon` 4%
      - `quality/phonology/eng.py:_lexicon` 4%
- `quality/plan.py:make_plan` 4%
  - `quality/plan.py:_plan_drawn_shape` 4%
    - `quality/catalog_draw.py:order` 3%
      - `quality/catalog_draw.py:forms` 3%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 8%, `lyric_harness.py:derive_accent_readings` 7%, `lyric_harness.py:_is_vowel` 5%, `lyric_harness.py:_base` 5%, `lyric_harness.py:_vowel_letters` 4%, `lyric_harness.py:syllabify` 2%


## lyric_revise

Runs `lyric_harness.py` `--integrity`, `--lexicon-supplement=v2`, `plan`.

1271 named harness functions ran, in 50 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/loop.py:revise_loop` 42%
  - `quality/loop.py:_VerdictCache.brief` 32%
    - `quality/loop.py:_VerdictCache._gate` 42%
      - `quality/loop.py:Deadline.step` 42%
    - `quality/phonology/eng.py:English.parses` 6%
      - `lyric_harness.py:syllabify` 12%
      - `quality/lexicon_supplement.py:SupplementedLexicon.pronunciation_variants` 4%
    - `lyric_harness.py:_is_vowel` 4%
    - `quality/loop.py:_VerdictCache._menu` 3%
  - `quality/loop.py:_try_tier1` 4%
    - `quality/loop.py:_VerdictCache.verify` 7%
  - `quality/loop.py:revise_loop._materialize` 3%
  - `quality/loop.py:_try_tier2` 3%
  - `quality/loop.py:_VerdictCache.inspect` 3%
- `lyric_harness.py:Lexicon.__init__` 40%
  - `lyric_harness.py:Lexicon._derive_cmu_readings` 24%
    - `lyric_harness.py:_derived_accent_entries` 22%
      - `lyric_harness.py:derive_accent_readings` 21%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 32%
- `quality/revise.py:Reviser.__init__` 29%
  - `quality/floor.py:SlopFloor.__init__` 29%
    - `quality/features.py:QualityFeatures.__init__` 14%
      - `quality/features.py:RhymeField.__init__` 11%
      - `quality/features.py:staged_resources_or_refuse` 4%
    - `quality/field_store.py:attach` 8%
      - `quality/field_store.py:store_identity` 8%
    - `quality/floor.py:_default_lexicon` 7%
      - `quality/phonology/eng.py:_lexicon` 6%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 9%, `lyric_harness.py:derive_accent_readings` 4%, `lyric_harness.py:syllabify` 4%, `lyric_harness.py:_is_vowel` 3%, `lyric_harness.py:_base` 3%, `lyric_harness.py:Lexicon._derive_cmu_readings` 2%


## lyric_recover

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

589 named harness functions ran, in 37 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/recover.py:recover_file` 65%
  - `quality/recover.py:recover` 65%
    - `quality/relations.py:whole_vocabulary_pairs` 32%
      - `quality/relations.py:line_pairs_for` 44%
      - `quality/relations.py:whole_vocabulary_pairs._build` 9%
    - `quality/relations.py:VocabularyPairResults.listed` 26%
      - `quality/relations.py:VocabularyPairResults.resolve_readings` 26%
    - `lyric_harness.py:_is_vowel` 5%
      - `lyric_harness.py:_base` 3%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 34%
  - `lyric_harness.py:Lexicon.__init__` 41%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 29%
      - `lyric_harness.py:_derived_accent_entries` 28%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 6%, `lyric_harness.py:derive_accent_readings` 5%, `lyric_harness.py:_is_vowel` 3%, `lyric_harness.py:_base` 3%, `quality/relations.py:evaluate` 3%, `lyric_harness.py:_vowel_letters` 3%


## lyric_check

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

806 named harness functions ran, in 45 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `lyric_harness.py:main._print_brief_report` 51%
  - `quality/revise.py:Reviser.inspect` 50%
    - `quality/floor.py:SlopFloor.check` 23%
      - `quality/features.py:QualityFeatures._predictability` 23%
      - `lyric_harness.py:_is_vowel` 3%
    - `quality/revise.py:Reviser.grade` 20%
      - `quality/relations.py:whole_vocabulary_pairs` 9%
      - `quality/relations.py:VocabularyPairResults.resolve_readings` 8%
    - `quality/revise.py:Reviser._band_findings` 6%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 6%
  - `quality/revise.py:Reviser.brief` 50%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 28%
  - `lyric_harness.py:Lexicon.__init__` 33%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 20%
      - `lyric_harness.py:_derived_accent_entries` 18%
- `quality/revise.py:Reviser.__init__` 27%
  - `quality/floor.py:SlopFloor.__init__` 27%
    - `quality/features.py:QualityFeatures.__init__` 14%
      - `quality/features.py:RhymeField.__init__` 10%
      - `quality/features.py:staged_resources_or_refuse` 4%
    - `quality/field_store.py:attach` 7%
      - `quality/field_store.py:store_identity` 7%
    - `quality/floor.py:_default_lexicon` 6%
      - `quality/phonology/eng.py:_lexicon` 6%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 7%, `lyric_harness.py:score` 6%, `lyric_harness.py:derive_accent_readings` 3%, `lyric_harness.py:syllabify` 3%, `lyric_harness.py:channel_agreement` 2%, `lyric_harness.py:_is_vowel` 2%


## lyric_verify

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

755 named harness functions ran, in 40 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/revise.py:Reviser.verify` 40%
  - `quality/revise.py:Reviser.inspect` 40%
    - `quality/revise.py:Reviser.grade` 29%
      - `quality/relations.py:whole_vocabulary_pairs` 15%
      - `quality/relations.py:VocabularyPairResults.resolve_readings` 11%
      - `lyric_harness.py:_is_vowel` 4%
    - `quality/revise.py:Reviser._band_findings` 9%
      - `quality/lexicon_supplement.py:supplemented_lexicon` 8%
- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 36%
  - `lyric_harness.py:Lexicon.__init__` 42%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 25%
      - `lyric_harness.py:_derived_accent_entries` 23%
- `quality/revise.py:Reviser.__init__` 32%
  - `quality/floor.py:SlopFloor.__init__` 32%
    - `quality/features.py:QualityFeatures.__init__` 16%
      - `quality/features.py:RhymeField.__init__` 12%
      - `quality/features.py:staged_resources_or_refuse` 4%
    - `quality/field_store.py:attach` 9%
      - `quality/field_store.py:store_identity` 8%
    - `quality/floor.py:_default_lexicon` 7%
      - `quality/phonology/eng.py:_lexicon` 7%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 10%, `lyric_harness.py:derive_accent_readings` 4%, `lyric_harness.py:syllabify` 4%, `quality/relations.py:evaluate` 3%, `lyric_harness.py:_is_vowel` 3%, `lyric_harness.py:_base` 3%


## lyric_types

Runs `lyric_harness.py` `--lexicon-supplement=v2`.

498 named harness functions ran, in 37 files. Tree: each function's share of this tool's time (time inside the calls it makes included; a function that calls itself can show more than its parent), 4 levels, under 3% left out, each function shown once.

- `quality/lexicon_supplement.py:SupplementedLexicon.__init__` 73%
  - `lyric_harness.py:Lexicon.__init__` 88%
    - `lyric_harness.py:Lexicon._derive_cmu_readings` 62%
      - `lyric_harness.py:_derived_accent_entries` 60%
    - `lyric_harness.py:_is_vowel` 11%
      - `lyric_harness.py:_base` 7%
- `lyric_harness.py:end_pair_relations` 18%
  - `quality/relations.py:pair_satisfies_any` 16%
    - `quality/relations.py:pair_satisfies` 16%
      - `quality/relations.py:evaluate` 16%
- `quality/rhyme_types.py:names_at` 6%
  - `quality/rhyme_types.py:_member_reading_combos` 6%
    - `lyric_harness.py:accents_agree` 6%
      - `lyric_harness.py:_rules_bearing` 6%

Most time spent inside the function itself: `lyric_harness.py:Lexicon.__init__` 13%, `lyric_harness.py:derive_accent_readings` 11%, `lyric_harness.py:_is_vowel` 7%, `lyric_harness.py:_base` 7%, `lyric_harness.py:_vowel_letters` 6%, `lyric_harness.py:_smoothed` 3%

