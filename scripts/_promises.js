'use strict';
// _promises.js — the registry of machine-verifiable promises this project makes
// to agents, each bound to the gate that proves it.
//
// check_promises.js enforces a BIJECTION across three sets:
//   • doc markers   — `<!-- @promise: <id> -->` next to the claim in a doc
//   • this registry — the {id, doc, gate, claim} rows below
//   • gate covers   — `// @covers: <id>` in the gate script that verifies it
// All three must be equal: a documented promise with no gate fails CI, and a
// gate covering an unregistered/undocumented promise fails CI. No orphans.
//
// To add a promise: add a row here, drop the `@promise` marker in its doc, and
// add (or extend) the `@covers` tag in its gate. All three or it won't pass.
//
// `doc_terms` (optional) binds the WORDS as well as the tags: each term must
// appear both in the row's `claim` and in the doc paragraph that carries the
// marker (case, backticks and line breaks ignored). A doc that widens or
// narrows a claim then fails until the registry, and so the gate, agree.

module.exports = [
  {
    id: 'recipe-char-ceiling',
    doc: 'AGENTS.md',
    gate: 'check_api.js',
    claim: 'every recipe string is <= 1000 chars',
  },
  {
    id: 'all-traditions-one-fetch',
    doc: 'AGENTS.md',
    gate: 'check_api.js',
    claim: 'the whole catalog is fetchable in bulk without per-id requests (today: api/all.json)',
  },
  {
    id: 'every-id-resolves',
    doc: 'AGENTS.md',
    gate: 'check_api.js',
    claim: 'every config id resolves against the catalog',
  },
  {
    id: 'retired-ids-resolve',
    doc: 'AGENTS.md',
    gate: 'check_aliases.js',
    claim:
      'a merged (retired) tradition id stays an alias: every surface that takes a tradition id answers it with the tradition it was merged into',
  },
  {
    id: 'no-duplicate-entities',
    doc: 'SKILL.md',
    gate: 'check_duplicates.js',
    claim:
      'no two entities of one kind share a display label once case, accents and punctuation are stripped (unruled collisions fail the gate)',
  },
  {
    id: 'signature-attribution-ruled',
    doc: 'SKILL.md',
    gate: 'check_signature_tokens.js',
    // "any copy of it the product publishes" rather than "anything the product
    // publishes": the gate reads the table and its two published copies
    // (src/app.js, codex.html). A preface label whose id happens to spell a
    // ruled-out token (andalusi_nuba's bendir still auto-derives the preface
    // `sufi-mystical` from other words) is a different channel it does not read.
    claim:
      'every cultural token on a tradition carries a written verdict, and no token ruled false survives in the signature table or in any copy of it the product publishes',
  },
  {
    id: 'catalog-counts',
    doc: 'SKILL.md',
    gate: 'check_docs.js',
    claim: 'documented catalog counts match the live data',
  },
  {
    id: 'documented-commands-run',
    doc: 'AGENTS.md',
    gate: 'check_doc_commands.js',
    claim: 'every documented CLI command exits 0',
  },
  {
    id: 'documented-paths-exist',
    doc: 'AGENTS.md',
    gate: 'check_doc_paths.js',
    claim:
      'every file path cited in a documented command exists, is ' +
      'git-ignored, or is declared unreproducible in the document',
  },
  {
    id: 'documented-behaviors',
    doc: 'SKILL.md',
    gate: 'check_doc_behaviors.js',
    claim: 'the cited "Verified" outputs still hold',
  },
  {
    id: 'browser-node-parity',
    doc: 'SKILL.md',
    gate: 'equivalence.js',
    claim: 'browser and node agree on descriptors + preface picks',
  },
  {
    id: 'artifact-reproducible',
    doc: 'README.md',
    gate: 'check_artifact_fresh.js',
    claim: 'published api/, codex.html and the discovery files are a pure function of the source',
  },
  {
    id: 'gates-two-sided',
    doc: 'README.md',
    gate: 'faults.js',
    claim: 'every gate is proven to fail on a planted defect',
  },
  {
    id: 'lazy-shell-parity',
    doc: 'README.md',
    gate: 'check_lazy_app.js',
    claim:
      'the shipped lazy shell behaves identically to the embedded build once the genre descriptions and the instrument data have loaded; before then it draws its first view from the boot index alone (a saved recipe waits for the instrument data before it is drawn, and asks for it as the page loads), a description or instrument list it shows is marked as loading, never as missing, a search says it matched names only, and an action that needs the instrument data waits for it instead of acting without it',
    doc_terms: [
      'once the genre descriptions and the instrument data have loaded',
      'never as missing',
      'waits for the instrument data',
      'instead of acting without it',
    ],
  },
  {
    id: 'minified-equivalence',
    doc: 'README.md',
    gate: 'check_minified_equivalence.js',
    claim: 'the minified page behaves identically to the unminified build of the same source',
  },
  {
    id: 'chain-stage-validated',
    doc: 'AGENTS.md',
    gate: 'check_workspace_ops.js',
    claim:
      'a chain override is validated for SHAPE as well as id, so a multi-select stage can never be corrupted into characters',
  },
  {
    // Was `connector-tools-read-only`: "every advertised MCP tool is read-only,
    // idempotent and closed-world", which lyric_revise contradicted on the raw
    // engine and every session tool contradicted on /mcp, while the gate read
    // only the raw engine. The claim now names what each surface's annotations
    // say, and the gate reads every surface.
    id: 'connector-tool-effects',
    doc: 'AGENTS.md',
    gate: 'check_connector_contract.js',
    claim:
      'no tool on any connector surface reaches a model provider or the open web (openWorldHint: false throughout); on the raw engine every tool is read-only and idempotent except lyric_revise, and lyric_sweep, which is read-only but, when it names no form, draws its catalog form from its seed_from; on the session endpoints the lookups and get_operation are read-only, and every tool that opens or takes a session_id is annotated as a write, idempotent except start_recipe and begin_lyrics, and lyric_sweep and lyric_revise on /mcp',
    doc_terms: [
      'openWorldHint: false',
      'read-only and idempotent except lyric_revise',
      'draws its catalog form from its seed_from',
      'get_operation are read-only',
      'annotated as a write',
      'except start_recipe and begin_lyrics',
    ],
  },
  {
    id: 'connector-schema-subset',
    doc: 'AGENTS.md',
    gate: 'check_connector_contract.js',
    claim:
      'published tool schemas on every connector surface (raw engine, /mcp, /mcp/chatgpt*) carry no structural keyword a restricted client cannot represent, beyond an enumerated exemption list',
    doc_terms: ['on every connector surface', 'exemption list'],
  },
  {
    id: 'connector-edit-visible',
    doc: 'AGENTS.md',
    gate: 'check_connector_contract.js',
    claim: 'every edit a recipe call applies is visible in the response that reports it',
  },
  {
    id: 'connector-gemini-legal',
    doc: 'AGENTS.md',
    gate: 'check_connector_contract.js',
    claim:
      "the function declarations mcp/gemini_tools.js derives from the live tool list of the website chat's own server and of every connector surface are accepted by a restricted function-calling client: no keyword it rejects, and no workspace or state parameter",
    doc_terms: [
      'mcp/gemini_tools.js',
      'every connector surface',
      'no workspace or state parameter',
    ],
  },
  {
    id: 'chain-id-stage-known',
    doc: 'AGENTS.md',
    gate: 'check_connector_contract.js',
    claim:
      'a chain id is usable without guessing: search returns the stage that accepts it, and a real id offered to the wrong stage is refused with the stage that would take it',
  },
  {
    id: 'connector-edit-parity',
    doc: 'AGENTS.md',
    gate: 'check_edit_parity.js',
    // Scope widened when the gate did, not before. It now runs set_variant,
    // set_preface and set_environment through BOTH surfaces and compares the
    // card AND the rendered recipe in every format; previously it ran
    // set_variant alone and compared card state only. The wording tracks that
    // exactly — "an edit" rather than "a part edit", and renders included —
    // because a claim quantified wider than its gate is the failure this repo
    // keeps re-learning. set_preface's error policy is deliberately NOT claimed:
    // the connector refuses a preface it cannot inverse-configure where the app
    // relabels without reshaping, so those pairs are skipped and counted.
    claim:
      "an edit — set_variant, set_preface or set_environment — reshapes the card identically in the connector and the app, the edited workspace renders byte-identically in every format, and the record of what set_environment wrote (envWritten) comes through the app's own edits untouched, and a card the app duplicates starts without it",
  },
  {
    id: 'connector-render-parity',
    doc: 'AGENTS.md',
    gate: 'check_app_parity.js',
    claim: 'every format render_recipe offers returns exactly what the app shows',
  },
  {
    id: 'name-isolation',
    doc: 'AGENTS.md',
    gate: 'check_name_isolation.js',
    claim:
      "a tradition's compiled configuration never depends on what any OTHER tradition is called",
  },
  {
    id: 'mobile-layout-usable',
    doc: 'README.md',
    gate: 'check_mobile_layout.js',
    claim: 'the shipped page fits the device width on a phone, with every header control tappable',
  },
  {
    id: 'theme-preference-honoured',
    doc: 'README.md',
    gate: 'check_ui_foundation.js',
    claim:
      'the Light/Dark/System preference is applied before first paint in the app and the atlas, persists across reloads and routes, follows the system live, reaches the embedded map, and no dark shell surface carries a hue',
  },
  {
    id: 'one-recipe-workspace',
    doc: 'README.md',
    gate: 'check_ui_foundation.js',
    claim:
      'Genre, Instrument and Map present one recipe panel and editor (one node, one state); a reload restores it with Undo/Redo, and autosave never reports a write the browser refused',
  },
  {
    id: 'cli-output-complete',
    doc: 'SKILL.md',
    gate: 'check_cli_output.js',
    claim:
      'a read-only CLI writes the same bytes and returns the same exit code whether stdout is a file, a terminal or a pipe',
  },
  {
    id: 'cli-stderr-complete',
    doc: 'SKILL.md',
    gate: 'check_cli_stderr.js',
    claim:
      'recipe.js writes the same stderr bytes and returns the same exit code whether stderr is a file or a pipe, and those bytes carry its literal note lines',
    doc_terms: ['same stderr bytes', 'same exit code', 'file or a pipe'],
  },
];
