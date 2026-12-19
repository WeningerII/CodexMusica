# Limits

Numeric caps and budgets: module-level constants in the harness files that ran for the traced song, and in the connector (`mcp/`). Name, value, file. Byte values are also shown in KB.

| constant | value | file |
|---|---:|---|
| DOWNLOAD_ATTEMPTS | 4 | `lyric_harness.py` |
| DOWNLOAD_TIMEOUT_S | 120 | `lyric_harness.py` |
| WRAPPED_FOLLOW_MAX | 20 | `lyric_harness.py` |
| BRACKET_VERSE_FOLLOW_MAX | 40 | `lyric_harness.py` |
| ROLLUP_MIN_LINES | 4 | `lyric_harness.py` |
| JOURNAL_WORK_BYTES | 1,048,576 (1,024 KB) | `lyric_harness.py` |
| JOURNAL_BYTES | 1,114,112 (1,088 KB) | `lyric_harness.py` |
| JOURNAL_LINE_CHARS | 200 | `lyric_harness.py` |
| LINE_CHARS | 512 | `lyric_harness.py` |
| _ANSWER_SECONDS | 300 | `quality/catalog_order.py` |
| MATTR_WINDOW | 50 | `quality/features.py` |
| LOCK_WAIT_SECONDS | 30 | `quality/field_store.py` |
| MAX_COST_PER_LETTER | 7.5 | `quality/letter_sound.py` |
| MAX_EXPANDED_POSITIONS | 100,000 | `quality/meter.py` |
| MAX_FIT_DP_CELLS | 1,000,000 | `quality/meter.py` |
| MAX_BLUEPRINT_ITEMS | 10,000 | `quality/meter.py` |
| AMENDMENT_MAX_FILE_EXCLUSION | 0.15 | `quality/meter_bands.py` |
| AMENDMENT_MIN_KEPT_FRACTION | 0.4 | `quality/meter_bands.py` |
| READER_GATE_MAX_EXCLUSION | 0.25 | `quality/meter_bands.py` |
| MIN_ROOT | 2 | `quality/morphology.py` |
| RIME_DEPTH | 1 | `quality/phonology/cym.py` |
| MAX_CODA | 2 | `quality/phonology/fas.py` |
| MAX_PARSES | 128 | `quality/phonology/fas.py` |
| RADIF_MIN_COUNT | 3 | `quality/phonology/fas.py` |
| RADIF_MIN_FRACTION | 0.6 | `quality/phonology/fas.py` |
| RADIF_MIN_LINES | 4 | `quality/phonology/fas.py` |
| RADIF_MAX_TOKENS | 6 | `quality/phonology/fas.py` |
| RIME_DEPTH | 1 | `quality/phonology/fin.py` |
| RIME_DEPTH | 1 | `quality/phonology/msa.py` |
| PLANNED_LINE_CHARS | 200 | `quality/plan.py` |
| BEATS_PER_SYLLABLE_MAX | 1 | `quality/plan.py` |
| EXACT_ENUM_MAX | 10 | `quality/plan.py` |
| SONG_LINE_CAP | 150 | `quality/plan.py` |
| PATTERN_ATTEMPTS | 200 | `quality/plan.py` |
| MAX_CHOICES | 128 | `quality/pronunciation.py` |
| MAX_LINE_CHARS | 512 | `quality/propose.py` |
| LEGACY_REASONS_CAP | 4,096 | `quality/propose.py` |
| LINE_READS_CAP | 4,096 | `quality/relations.py` |
| _PHONE_MIX_CAP | 4,096 | `quality/relations.py` |
| _WVP_MEMO_CAP | 32 | `quality/relations.py` |
| _RESOLVE_MEMO_CAP | 20,000 | `quality/relations.py` |
| OVERHANG_CHAIN_CAP | 5 | `quality/relations.py` |
| PAIR_MEMO_CAP | 4,096 | `quality/relations.py` |
| _PAIR_SCHEMA_CONSTANTS_CAP | 4,096 | `quality/relations.py` |
| READING_COMBO_CAP | 64 | `quality/relations.py` |
| READING_COMBO_CACHE_MAX_KEYS | 64 | `quality/relations.py` |
| PINNED_PHONOLOGY_CAP | 256 | `quality/relations.py` |
| CACHED_BUILDER_CAP | 256 | `quality/relations.py` |
| FIELD_MEMO_CAP | 512 | `quality/revise.py` |
| SCORE_MEMO_CAP | 8,192 | `quality/revise.py` |
| RANK_MEMO_CAP | 2,048 | `quality/revise.py` |
| RIME_MEMO_CAP | 200,000 | `quality/revise.py` |
| END_PAIR_MEMO_CAP | 400,000 | `quality/revise.py` |
| _BOUND_TOKEN_MEMO_CAP | 50,000 | `quality/revise.py` |
| MEMBER_READING_CAP | 64 | `quality/rhyme_types.py` |
| MAX_RECORDS | 256 | `quality/schema_instance_evidence.py` |
| MAX_BYTES | 262,144 (256 KB) | `quality/schema_instance_evidence.py` |
| COUNT_TIME_BUDGET_S | 300 | `quality/schema_instance_evidence.py` |
| MAX_PENDING_INSTANCES | 4,096 | `quality/schema_instance_evidence.py` |

Connector:

| constant | value | file |
|---|---:|---|
| BRIEF_RETAIN_MS | 10,800,000 | `../mcp/brief_ledger.js` |
| BRIEF_CAP | 2,000 | `../mcp/brief_ledger.js` |
| BRIEF_PAID_CAP | 2,000 | `../mcp/brief_ledger.js` |
| BRIEF_LINE_BUDGET | 100,000 | `../mcp/brief_ledger.js` |
| BRIEF_SAVE_GAP_MS | 1,000 | `../mcp/brief_ledger.js` |
| MAX_WIRES | 8 | `../mcp/brief_ledger.js` |
| MAX_UNDO | 256 | `../mcp/brief_ledger.js` |
| DEFAULT_TOOL_BUDGET_MS | 600,000 | `../mcp/budget.js` |
| TOOL_DELIVERY_MARGIN_MS | 30,000 | `../mcp/budget.js` |
| LIST_TRADITIONS_MAX | 100 | `../mcp/engine.js` |
| MAX_QUERY_CHARS | 200 | `../mcp/engine.js` |
| MAX_QUERY_TERMS | 16 | `../mcp/engine.js` |
| VARIANT_BUDGET | 120 | `../mcp/engine.js` |
| MIN_PER_PART | 4 | `../mcp/engine.js` |
| MAX_COMPLETED_REVISE_KEYS | 4,096 | `../mcp/gemini_agent.js` |
| RECIPE_FINISH_MS | 10,000 | `../mcp/gemini_agent.js` |
| TYPED_QUOTE_CHARS | 120 | `../mcp/gemini_agent.js` |
| DEFAULT_TTL_MS | 86,400,000 | `../mcp/job_store.js` |
| MAX_RECORD_BYTES | 18,874,368 (18,432 KB) | `../mcp/job_store.js` |
| INTENT_BYTES | 2,097,152 (2,048 KB) | `../mcp/job_store.js` |
| CHECKPOINT_BYTES | 7,077,888 (6,912 KB) | `../mcp/job_store.js` |
| PROGRESS_BYTES | 2,097,152 (2,048 KB) | `../mcp/job_store.js` |
| RESPONSE_BYTES | 9,437,184 (9,216 KB) | `../mcp/job_store.js` |
| DEFAULT_MAX_BYTES | 268,435,456 (262,144 KB) | `../mcp/job_store.js` |
| DAY_MS | 86,400,000 | `../mcp/library_corpus_routes.js` |
| PLAN_TTL_MS | 3,600,000 | `../mcp/library_export_routes.js` |
| PLAN_CAP | 2,000 | `../mcp/library_export_routes.js` |
| PLAN_BYTES | 9,437,184 (9,216 KB) | `../mcp/library_export_routes.js` |
| BODY_WINDOW_BYTES | 1,048,576 (1,024 KB) | `../mcp/library_search.js` |
| PAGE_BYTES | 2,097,152 (2,048 KB) | `../mcp/library_search.js` |
| SEARCH_LIMIT | 100 | `../mcp/library_search.js` |
| MAX_AGE | 2,592,000 | `../mcp/library_viewer_routes.js` |
| MAX_WORDS | 12 | `../mcp/lyric_tools.js` |
| MAX_WORD_CHARS | 40 | `../mcp/lyric_tools.js` |
| MAX_LINES | 463 | `../mcp/lyric_tools.js` |
| MAX_WRITE_LINES | 150 | `../mcp/lyric_tools.js` |
| MAX_LINE_CHARS | 512 | `../mcp/lyric_tools.js` |
| ANSWER_LINE_UTF8_BYTES | 800 | `../mcp/lyric_tools.js` |
| ANSWER_LINE_JSON_BYTES | 1,200 (1 KB) | `../mcp/lyric_tools.js` |
| MAX_MANDATE_CHARS | 65,536 | `../mcp/lyric_tools.js` |
| MAX_SWEEP_SEEDS | 28 | `../mcp/lyric_tools.js` |
| MAX_WANTS | 13 | `../mcp/lyric_tools.js` |
| MAX_WANT_CHARS | 80 | `../mcp/lyric_tools.js` |
| MAX_OUTPUT_BYTES | 9,437,184 (9,216 KB) | `../mcp/lyric_tools.js` |
| LOOKUP_MAX_ADMITTED | 8 | `../mcp/lyric_tools.js` |
| CONNECTOR_ATTEMPTS | 1 | `../mcp/lyric_tools.js` |
| KITCHEN_ATTEMPTS | 3 | `../mcp/lyric_tools.js` |
| REFUSAL_HEADLINE_MAX | 400 | `../mcp/lyric_tools.js` |
| MAX_SWEEP_START | 2,147,483,000 | `../mcp/lyric_workflow.js` |
| ADMISSION_MAX_LINES | 463 | `../mcp/meter_admission.js` |
| ADMISSION_MAX_LINE_CHARS | 512 | `../mcp/meter_admission.js` |
| REQUEST_BUDGET_LINE_CHARS | 200 | `../mcp/meter_admission.js` |
| METER_LINE_DIGITS_CAP | 769 | `../mcp/meter_admission.js` |
| METER_REQUEST_DIGITS_CAP | 139,363 | `../mcp/meter_admission.js` |
| RAW_ROWS_CAP | 1,389 | `../mcp/meter_admission.js` |
| METER_LINE_RESPONSE_BYTES | 7,507 (7 KB) | `../mcp/meter_admission.js` |
| METER_LINE_WRAPPER_BYTES | 200 | `../mcp/meter_admission.js` |
| METER_REQUEST_RESPONSE_BYTES | 3,568,341 (3,485 KB) | `../mcp/meter_admission.js` |
| MAX_LEDGER_BYTES | 1,048,576 (1,024 KB) | `../mcp/paid_budget.js` |
| STATE_WIRE_BYTES | 2,359,296 (2,304 KB) | `../mcp/payload_limits.js` |
| HTTP_REQUEST_BYTES | 4,718,592 (4,608 KB) | `../mcp/payload_limits.js` |
| CONTROL_CAP | 18,874,368 | `../mcp/python_bridge.js` |
| READER_FRAME_CAP | 2,113,536 | `../mcp/python_bridge.js` |
| CONTROL_RECEIPT_CAP | 256 | `../mcp/reader_job_store.js` |
| READINESS_PROBE_MS | 60,000 | `../mcp/reader_job_store.js` |
| RESERVE_BYTES | 16,384 (16 KB) | `../mcp/reader_job_store.js` |
| TOUCH_INTERVAL_MS | 3,600,000 | `../mcp/reader_job_store.js` |
| READER_BODY_BYTES | 2,097,152 (2,048 KB) | `../mcp/reader_protocol.js` |
| RUN_TTL_MS | 21,600,000 | `../mcp/run_store.js` |
| RUN_CAP | 64 | `../mcp/run_store.js` |
| RUN_TEXT_BUDGET | 11,852,800 | `../mcp/run_store.js` |
| LEDGER_RETAIN_MS | 2,592,000,000 | `../mcp/run_store.js` |
| LEDGER_CAP | 5,000 | `../mcp/run_store.js` |
| LEDGER_PAID_CAP | 20,000 | `../mcp/run_store.js` |
| MAX_TRADITIONS_PER_CALL | 16 | `../mcp/schemas.js` |
| MAX_EDITS_PER_CALL | 64 | `../mcp/schemas.js` |
| MAX_WORKSPACE_CARDS | 512 | `../mcp/schemas.js` |
| HEADER_LOG_LIMIT | 300 | `../mcp/server_http.js` |
| LOGGED_TOKEN_CHARS | 64 | `../mcp/server_http.js` |
| SONG_IDLE_MS | 3,600,000 | `../mcp/song_scope.js` |
| WORKER_STATE_BYTES | 1,114,112 (1,088 KB) | `../mcp/state_codec.js` |
| STATE_DECODED_BYTES | 1,179,648 (1,152 KB) | `../mcp/state_codec.js` |
| CONNECTOR_DECLARATION_BYTES | 32,768 (32 KB) | `../mcp/state_codec.js` |
| B2_ENTRY_BYTES | 4 | `../mcp/sweep_pass_primitives.js` |
| SWEEP_EPISODE_MAX_WINDOWS | 3 | `../mcp/sweep_pass_primitives.js` |
| RESULT_KEPT_MS | 600,000 | `../mcp/workflow_sessions.js` |
| FINISHED_CAP | 4,096 | `../mcp/workflow_sessions.js` |
| PENDING_POLL_SECONDS | 5 | `../mcp/workflow_sessions.js` |
