#!/usr/bin/env node
// check_connector_contract.js — the MCP surface is a contract; assert it.
//
// These promises are read off live listTools()/callTool() round-trips against
// real in-memory clients rather than off a compiled guess:
//
//   published schemas stay representable by a restricted client
// @covers: connector-schema-subset
//   the advertised tool surface and its annotations are what we claim
// @covers: connector-tool-effects
//   every edit action is visible in the response that reports it
// @covers: connector-edit-visible
//   the derived Gemini declarations carry nothing that client rejects
// @covers: connector-gemini-legal
//   a chain id can be used without guessing which of eight stages takes it
// @covers: chain-id-stage-known
//
// WHICH SERVERS. The raw engine (buildServer: /mcp/recipe, /mcp/lyrics, stdio)
// carries the behavioural checks. The surface promises — annotations, schema
// subset, Gemini legality — are checked on EVERY connector surface hosts are
// given: the raw engine and its two task scopes, the shared /mcp endpoint
// (sessions plus caller-managed compatibility) and the /mcp/chatgpt aliases.
// This gate once read only the raw engine, so it stayed green while /mcp — the
// endpoint the docs send hosts to — contradicted the promise it covered.
//
// WHY A ROUND-TRIP AND NOT z.toJSONSchema():
// the SDK does not publish what a bare compile produces. It converts through
// mcp/node_modules/@modelcontextprotocol/sdk/.../zod-json-schema-compat.js with
// {target:'draft-7', io:'input'} — draft-07, not draft-2020-12. A gate that
// compiles the schemas itself gates a document the server never sends, which is
// how five separate analyses of this exact code reached conclusions about
// keywords that were not in the advertised output.
//
// CJS so check_promises.js's scripts/*.js scan finds the @covers tags above; it
// reaches the ESM connector through an async import, which resolves zod against
// mcp/node_modules.

const path = require('path');
const { pathToFileURL } = require('url');

let failures = 0;
const check = (label, ok, detail) => {
  if (ok) {
    console.log(`  ✓ ${label}`);
  } else {
    failures++;
    console.log(`  ✗ ${label}${detail ? ` — ${detail}` : ''}`);
  }
};

// Keywords a restricted function-calling client cannot represent. These are
// STRUCTURAL: they change what shape of argument is legal, so a client that
// drops them sends the wrong thing. Validation refinements (minimum, maximum,
// minItems, exclusiveMinimum) are deliberately NOT here — a client that ignores
// them still sends a well-shaped argument, and the engine re-validates anyway.
const STRUCTURAL = [
  'additionalProperties',
  'propertyNames',
  'patternProperties',
  '$ref',
  'anyOf',
  'oneOf',
  'allOf',
  'not',
  'dependentSchemas',
];

// The known, justified exceptions. This list may SHRINK freely; anything new
// must be argued for here in writing, which is the point of enumerating them
// rather than loosening STRUCTURAL.
//
//   workspace.cards.items — the workspace is opaque state the model threads
//     back verbatim. Typing the card shape would either strip fields the engine
//     needs (a stripping z.object drops what it does not know) or emit
//     additionalProperties anyway, so the only honest options are an empty node
//     or closing functionality. It stays empty.
//
//     Measured, so this stops being a judgment call anyone re-litigates. A card
//     is {id, instrumentId, parts, tuning, room, chain, traditionId, preface,
//     prefaceAuto, prefaceLock, pinnedParts} — that union is stable across
//     seeding all 2503 traditions and exercising every edit action, and
//     `prefaceLock` appears ONLY after set_preface, which is precisely the field
//     a hand-written type drops on the floor. `pinnedParts` is the same shape of
//     thing: it appears only after set_variant, and it is what makes a pin
//     survive the NEXT edit rather than only the one that set it. Every scalar
//     there is typeable. `chain` is typeable, and is typed (CHAIN_STAGE_IDS,
//     eight named stages).
//
//     `parts` is what makes it impossible: a map from part id to variant id,
//     and the catalog holds 4051 distinct part ids across 1406 instruments.
//     The trick that fixed `chain` — enumerate the stages as named properties
//     derived from the catalog — does not survive four thousand of them, and
//     anything else (z.record, passthrough, catchall) emits the very keywords
//     STRUCTURAL forbids. So the empty node is not a shortcut anyone took; it
//     is the arithmetic. A consumer that cannot read an empty node must carry
//     the workspace itself rather than route it through the model.
//
//   edits.items.chain.additionalProperties — false, from strictObject, and
//     deliberate: a plain z.object silently swallows a typo'd stage, which is
//     the exact silent-failure class the chain validation exists to prevent.
//     One boolean is worth a loud error.
//
//   pronunciations.items.additionalProperties — false, from strictObject.
//     Occurrence bindings must reject typo'd provenance/position fields rather
//     than silently dropping them. The Gemini adapter removes this keyword
//     from its declarations while server-side strict validation stays intact.
//   catalog_function_readings.items.additionalProperties — false. Reject typos
//     in the section and text fingerprint bindings rather than dropping them.
const EXEMPT = new Set([
  'edit_recipe.properties.workspace.properties.cards.items:EMPTY',
  'render_recipe.properties.workspace.properties.cards.items:EMPTY',
  'edit_recipe.properties.edits.items.properties.chain.additionalProperties',
  ...['lyric_grade', 'lyric_revise', 'lyric_check'].map(
    (name) => `${name}.properties.catalog_function_readings.items.additionalProperties`
  ),
  ...['lyric_grade', 'lyric_revise', 'lyric_verify', 'lyric_recover', 'lyric_check'].map(
    (name) => `${name}.properties.pronunciations.items.additionalProperties`
  ),
]);

// Exactly the surface we intend to advertise. A tenth tool inflates the schema
// prefix on every request forever, and a vanished tool breaks callers, so the
// set may only change on purpose.
const EXPECTED_TOOLS = [
  'edit_recipe',
  'get_instrument',
  'get_tradition',
  'list_options',
  'list_traditions',
  // The lyric family joined 2026-08-18 BY THE OWNER'S DIRECT REQUEST — the
  // deliberate surface change this pin exists to force a decision on. A
  // disjoint family (mcp/lyric_tools.js): subprocess over the lyric
  // harness CLI, zero shared state with the recipe workspace.
  'lyric_check',
  'lyric_grade',
  'lyric_plan',
  'lyric_recover',
  // `lyric_revise` joined 2026-08-28 by the owner's directive ("go, start
  // on the seam" — `MISSING.md` M-154). The 92s objection two comments down
  // named the SYNCHRONOUS-WAIT shape, and this tool never waits: one
  // `finish --propose=defer:` step per call (measured 34s to the first
  // question, 4s to re-ask, 32s warm to fold an answer), the CALLER carries
  // the state blob, and no response contains a rendered song until the loop
  // reaches a stop condition. This edit is the on-purpose decision this
  // pin's own header demands.
  'lyric_revise',
  'lyric_screen',
  // `lyric_sweep` joined 2026-08-24: `plan --sweep` became a verb on
  // 2026-08-23 and the connector predated it, so a caller could NAME a seed
  // and not FIND one. Its window is bounded because the SDK's own request
  // timeout is tighter than this connector's subprocess kill.
  'lyric_sweep',
  'lyric_types',
  // `lyric_verify` joined 2026-08-24. ~~`revise` stays OFF the connector~~
  // (STRUCK 2026-08-28 — the loop is wrapped as `lyric_revise` above, in the
  // defer shape the 92s objection never applied to; the objection named the
  // synchronous wait, and a deferred run suspends instead of waiting). The
  // historical argument, kept: revise-as-one-call is measured at 92s on a
  // 28-line draft, past the SDK's own 60s request timeout, and it holds the
  // serial python queue while the client has already given up. `verify` runs
  // no loop and no proposer: 22-32s, one subprocess. The recorded argument
  // covered both verbs with one verb's number; they are a factor of three
  // apart (`MISSING.md` M-104).
  'lyric_verify',
  'render_recipe',
  'search_catalog',
  'search_prefaces',
  'start_recipe',
];

function scanSchema(toolName, schema) {
  const found = [];
  (function walk(node, at, insideProperties) {
    if (!node || typeof node !== 'object') return;
    if (Array.isArray(node)) return node.forEach((n, i) => walk(n, `${at}[${i}]`, false));
    // Keys directly under `properties` are user-chosen field NAMES, not
    // schema keywords — never flag those.
    if (!insideProperties) {
      for (const key of Object.keys(node)) {
        if (STRUCTURAL.includes(key)) found.push(`${at}.${key}`);
      }
      if (Object.keys(node).length === 0) found.push(`${at}:EMPTY`);
    }
    for (const [key, value] of Object.entries(node)) {
      walk(value, `${at}.${key}`, !insideProperties && key === 'properties');
    }
  })(schema, toolName, false);
  return found;
}

// Every array a caller can send carries maxItems. An unbounded array whose
// items all fail validation makes the validator build one issue per item:
// measured 2026-10-23 at 308-365 MiB per 4.2 MiB request on zod 4.4.3 AND on
// 4.6.7, whose GHSA-mrhx-c7xc-m3w5 fix only helps when a size check exists.
// With maxItems the same request is refused in 4 ms with no growth.
// Pick one entry of a catalog table by seed: the entry whose hash under the seed
// and the tag sorts first. The seed is the one the drawn-lines helper reports.
function seededPick(items, tag, idOf) {
  const { createHash } = require('crypto');
  const seed = process.env.LYRIC_DRAW_SEED || 'default';
  const key = (x) => createHash('sha256').update(`${seed}/${tag}/${idOf(x)}`).digest('hex');
  const picked = [...items].sort((a, b) => (key(a) < key(b) ? -1 : 1))[0];
  if (!picked) throw new Error(`PREMISE: no entries to pick for ${tag}`);
  return picked;
}

function unboundedArrays(toolName, schema) {
  const found = [];
  (function walk(node, at, insideProperties) {
    if (!node || typeof node !== 'object') return;
    if (Array.isArray(node)) return node.forEach((n, i) => walk(n, `${at}[${i}]`, false));
    if (!insideProperties && node.type === 'array' && node.maxItems === undefined) found.push(at);
    for (const [key, value] of Object.entries(node)) {
      walk(value, `${at}.${key}`, !insideProperties && key === 'properties');
    }
  })(schema, toolName, false);
  return found;
}

(async () => {
  const sdk = (m) =>
    import(pathToFileURL(path.join(__dirname, '..', 'mcp', 'node_modules', m)).href);
  const { Client } = await sdk('@modelcontextprotocol/sdk/dist/esm/client/index.js');
  const { InMemoryTransport } = await sdk('@modelcontextprotocol/sdk/dist/esm/inMemory.js');
  const { buildServer } = await import(
    pathToFileURL(path.join(__dirname, '..', 'mcp', 'tools.js')).href
  );

  const server = buildServer();
  const [clientSide, serverSide] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'contract-gate', version: '0' }, { capabilities: {} });
  await Promise.all([server.connect(serverSide), client.connect(clientSide)]);

  const { tools } = await client.listTools();

  // ── the advertised surface ────────────────────────────────────────────────
  console.log('\n=== Advertised tool surface ===');
  const names = tools.map((t) => t.name).sort();
  check(
    `exactly ${EXPECTED_TOOLS.length} tools advertised`,
    JSON.stringify(names) === JSON.stringify(EXPECTED_TOOLS),
    `got ${JSON.stringify(names)}`
  );
  for (const t of tools) {
    const a = t.annotations || {};
    const revision = t.name === 'lyric_revise';
    const draws = t.name === 'lyric_sweep';
    // No outside surface reaches a model provider (owner's rule, 2026-09-27):
    // lyric_revise mutates its run, but the caller writes every line.
    check(
      `${t.name}: annotations describe mutation and no external calls`,
      a.readOnlyHint === !revision &&
        a.idempotentHint === (!revision && !draws) &&
        a.openWorldHint === false,
      JSON.stringify(a)
    );
  }

  // ── schema subset ─────────────────────────────────────────────────────────
  // A field may itself be NAMED `properties`; only a `properties` keyword opens
  // the field-name map. Before this, both scanners skipped such a field's schema.
  const fieldNamedProperties = {
    type: 'object',
    properties: { properties: { type: 'array', items: { type: 'string' }, anyOf: [] } },
  };
  check(
    'scanners read a field named `properties` as a schema, not a field map',
    JSON.stringify(unboundedArrays('test', fieldNamedProperties)) ===
      JSON.stringify(['test.properties.properties']) &&
      scanSchema('test', fieldNamedProperties).includes('test.properties.properties.anyOf'),
    `${unboundedArrays('test', fieldNamedProperties)} / ${scanSchema('test', fieldNamedProperties)}`
  );
  console.log('\n=== Published schema subset (live listTools, draft-07) ===');
  let unexpected = 0;
  let exemptSeen = 0;
  for (const t of tools) {
    for (const hit of scanSchema(t.name, t.inputSchema)) {
      const key = hit.replace(/^([a-z_]+)\./, '$1.');
      if (EXEMPT.has(key)) {
        exemptSeen++;
        continue;
      }
      unexpected++;
      console.log(`  ✗ ${t.name}: ${hit}`);
    }
  }
  check(`no unexempted structural keywords`, unexpected === 0, `${unexpected} found`);
  const unbounded = tools.flatMap((t) => unboundedArrays(t.name, t.inputSchema));
  check(`every input array declares maxItems`, unbounded.length === 0, unbounded.join(', '));
  // Stale exemptions are their own kind of rot: if one stops being needed, the
  // list should lose it rather than quietly cover nothing.
  check(
    `all ${EXEMPT.size} exemptions still apply`,
    exemptSeen === EXEMPT.size,
    `${exemptSeen}/${EXEMPT.size} observed`
  );

  // ── response shape ────────────────────────────────────────────────────────
  console.log('\n=== Response shape ===');
  const call = async (name, args) => {
    const r = await client.callTool({ name, arguments: args });
    return { isError: !!r.isError, text: r.content?.[0]?.text ?? '', type: r.content?.[0]?.type };
  };

  const seeded = await call('start_recipe', { traditions: ['tamil_filmi'] });
  check('start_recipe returns a text block', seeded.type === 'text' && !seeded.isError);
  check('result is single-line JSON (no pretty-print indent)', !seeded.text.includes('\n'));
  let seedPayload = null;
  try {
    seedPayload = JSON.parse(seeded.text);
  } catch {
    // Left null on purpose: the `result parses as JSON` check below reports it.
  }
  check('result parses as JSON', !!seedPayload);
  check(
    'a clean seed carries no `changed` noise',
    (seedPayload?.cards || []).every((c) => !c.changed)
  );

  // Rule for published text: a recipe tool's MAIN description is served on
  // every surface, including the shared endpoint whose session carries the
  // workspace for the caller. Threading the workspace is a raw-surface mechanic,
  // so it belongs on the `workspace` parameter and in the raw instructions.
  for (const name of ['start_recipe', 'edit_recipe', 'render_recipe']) {
    const t = tools.find((x) => x.name === name);
    check(
      `${name}: the main description does not describe threading a workspace`,
      !!t && !/workspace/i.test(t.description || ''),
      (t?.description || '').match(/.{0,40}workspace.{0,40}/i)?.[0]
    );
  }

  // ── every edit action is visible ──────────────────────────────────────────
  console.log('\n=== Edit visibility ===');
  const ws = seedPayload.workspace;
  const card = ws.cards[0].id;

  const edited = async (edits) => {
    const r = await call('edit_recipe', { workspace: ws, edits });
    if (r.isError) return { err: r.text };
    return JSON.parse(r.text);
  };

  const envRes = await edited([
    { action: 'set_environment', card, room: 'wooden_barn', chain: { mic: 'ribbon_passive' } },
  ]);
  const envRow = envRes.cards?.find((c) => c.card === card);
  check(
    'set_environment room is reported in `changed`',
    envRow?.changed?.room === 'wooden_barn',
    JSON.stringify(envRow?.changed)
  );
  check(
    'set_environment chain stage is reported in `changed`',
    envRow?.changed?.chain?.mic === 'ribbon_passive',
    JSON.stringify(envRow?.changed)
  );

  const fxRes = await edited([
    { action: 'set_environment', card, chain: { fx: 'fuzz_germanium' } },
  ]);
  const fxRow = fxRes.cards?.find((c) => c.card === card);
  // The seeded plate_reverb has to still be there: an added effect joins the
  // list, as it does in the app. This used to read `fx[0] === 'fuzz_germanium'`,
  // which only held because the add replaced the list.
  check(
    'a multi-select chain stage is reported as a list, with the added id beside the seeded one',
    Array.isArray(fxRow?.changed?.chain?.fx) &&
      fxRow.changed.chain.fx.includes('fuzz_germanium') &&
      fxRow.changed.chain.fx.includes('plate_reverb'),
    JSON.stringify(fxRow?.changed?.chain?.fx)
  );
  const clearRes = await edited([{ action: 'set_environment', clear: ['fx', 'room'] }]);
  const clearRow = clearRes.cards?.find((c) => c.card === card);
  check(
    'clear is visible in `changed` (room null, fx empty)',
    clearRow?.changed?.room === null &&
      Array.isArray(clearRow?.changed?.chain?.fx) &&
      clearRow.changed.chain.fx.length === 0,
    JSON.stringify(clearRow?.changed)
  );

  // `changed` is absent on an untouched card — including one just added. A bare
  // card's empty fx list used to read as a change against a baseline with no fx
  // key, and a guest card's tradition environment as changes nobody made.
  const addInstrument = seededPick(require('./_loader.js').INSTRUMENTS, 'connector-contract/instrument', (i) => i.id).id;
  const addTradition = seededPick(require('./_loader.js').TRADITIONS, 'connector-contract/tradition', (t) => t.id).id;
  for (const add of [
    { action: 'add_instrument', instrument: addInstrument },
    { action: 'add_instrument', instrument: addInstrument, tradition: addTradition },
  ]) {
    const addRes = await edited([add]);
    const addRow = addRes.cards?.find((c) => c.instrument === addInstrument);
    check(
      `an untouched added card carries no \`changed\` (${add.tradition ? 'guest' : 'bare'})`,
      !!addRow && !addRow.changed,
      JSON.stringify(addRow?.changed)
    );
  }

  // Derive a real (card, part, non-default variant) from the catalog rather than
  // naming one. A hardcoded 'guitar' card silently skipped this whole assertion
  // on any tradition without one — a check that quietly does not run is worse
  // than no check, because the row still prints green.
  let variantTarget = null;
  for (const c of ws.cards) {
    const inst = JSON.parse((await call('get_instrument', { id: c.instrumentId })).text);
    for (const p of inst.parts || []) {
      const alt = (p.variants || []).find((v) => !v.default);
      if (alt) {
        variantTarget = { card: c.id, part: p.id, variant: alt.id };
        break;
      }
    }
    if (variantTarget) break;
  }
  check('a non-default variant exists to exercise set_variant', !!variantTarget);
  if (variantTarget) {
    const vRes = await edited([{ action: 'set_variant', ...variantTarget }]);
    const vRow = vRes.cards?.find((c) => c.card === variantTarget.card);
    check(
      'set_variant is reported in `changed.parts`',
      vRow?.changed?.parts?.[variantTarget.part] === variantTarget.variant,
      JSON.stringify(vRow?.changed)
    );
  }

  // set_preface is the action the connector instructions push hardest — every
  // mood word routes through it — and it was the one with no confirmation. It
  // shipped looking covered because a preface usually re-derives parts and the
  // parts diff stood in for it; when it re-derived none, `changed` was absent
  // and the response said "nothing changed" about an edit that landed.
  //
  // The preface id comes from the live search_prefaces round-trip, not a literal
  // and not the local catalog: this gate's whole premise is reading what the
  // server actually serves, and a hardcoded id would rot into a silent no-op the
  // first time the lexicon moved.
  const prefaceQuery = seededPick(require('./_loader.js').PREFACE_LEXICON, 'connector-contract/preface', (p) => p.id).id;
  const pfRes = await call('search_prefaces', { query: prefaceQuery });
  const prefaceId = pfRes.isError ? null : JSON.parse(pfRes.text).items?.[0]?.id;
  check('search_prefaces yields a preface id to set', !!prefaceId, pfRes.text?.slice(0, 80));
  if (prefaceId) {
    const pRes = await edited([{ action: 'set_preface', card, preface: prefaceId }]);
    const pRow = pRes.cards?.find((c) => c.card === card);
    check(
      'set_preface is reported in `changed`',
      pRow?.changed?.preface === prefaceId,
      JSON.stringify(pRow?.changed)
    );
  }

  // ── the derived Gemini declarations ───────────────────────────────────────
  //
  // The subset scan above asks whether the PUBLISHED schema is representable.
  // This asks the next question, which is the one the chat bar's life depends
  // on: does the document we hand Google actually parse? They are not the same
  // document — the adapter deletes `workspace` and drops every keyword outside
  // Gemini's Schema type — so a schema change can leave the scan above green and
  // still 400 every request. Deriving from `tools` (the live listTools result
  // this gate already holds) is what makes that impossible to miss.
  console.log('\n=== Derived Gemini function declarations ===');
  const { toGeminiDeclarations, scanGeminiIllegal } = await import(
    pathToFileURL(path.join(__dirname, '..', 'mcp', 'gemini_tools.js')).href
  );
  // The literal, NOT the adapter's own WORKSPACE_PROPERTY. Importing that
  // constant made this gate self-consistent instead of correct: point the
  // adapter at a property that does not exist and both sides of the comparison
  // go empty together, so the check agreed with itself while the removal it
  // exists to verify had stopped happening. `workspace` is the name the SERVER
  // publishes — that is the contract, and a contract gate spells it out.
  const WORKSPACE_PROPERTY = 'workspace';
  // Same argument, same spelling rule, for the second carried property: the
  // literal, not the adapter's own STATE_PROPERTY.
  const STATE_PROPERTY = 'state';
  const { declarations, workspaceTools, stateTools } = toGeminiDeclarations(tools);
  check(
    `all ${tools.length} tools become declarations`,
    declarations.length === tools.length,
    `${declarations.length}`
  );
  const illegal = scanGeminiIllegal(declarations);
  for (const hit of illegal) console.log(`  ✗ GEMINI-ILLEGAL ${hit}`);
  check(
    'no keyword Gemini rejects survives into the declarations',
    illegal.length === 0,
    `${illegal.length} found`
  );

  // The workspace must be GONE, not merely tolerated. It is the one node that
  // cannot be typed (see EXEMPT above), so if it ever reaches a declaration the
  // adapter has stopped removing it and every call fails at Google.
  const leaked = declarations.filter((d) => d.parameters?.properties?.[WORKSPACE_PROPERTY]);
  check(
    `no declaration exposes \`${WORKSPACE_PROPERTY}\``,
    leaked.length === 0,
    leaked.map((d) => d.name).join(', ')
  );
  // …and the tools that DO take one must still be recognised, or the adapter
  // would silently stop injecting it and every edit would hit an empty recipe.
  const publishWorkspace = tools
    .filter((t) => t.inputSchema?.properties?.[WORKSPACE_PROPERTY])
    .map((t) => t.name)
    .sort();
  check(
    'every workspace-taking tool is flagged for injection',
    JSON.stringify(workspaceTools.slice().sort()) === JSON.stringify(publishWorkspace),
    `${JSON.stringify(workspaceTools)} vs ${JSON.stringify(publishWorkspace)}`
  );

  // The revise state gets the workspace treatment (2026-08-28): the record is
  // ~262KB on a real run, the agent's own maxOutputTokens is 2,048, so a
  // declaration that exposes `state` is asking the model to type an argument
  // no model can type through this adapter. Gone, not merely tolerated — and
  // the tools that DO take one must be recognised, or the adapter silently
  // stops injecting and every second revise call refuses "answer without
  // state".
  const stateLeaked = declarations.filter((d) => d.parameters?.properties?.[STATE_PROPERTY]);
  check(
    `no declaration exposes \`${STATE_PROPERTY}\``,
    stateLeaked.length === 0,
    stateLeaked.map((d) => d.name).join(', ')
  );
  const publishState = tools
    .filter((t) => t.inputSchema?.properties?.[STATE_PROPERTY])
    .map((t) => t.name)
    .sort();
  check(
    'every state-taking tool is flagged for state carriage',
    JSON.stringify(stateTools.slice().sort()) === JSON.stringify(publishState) &&
      publishState.length > 0,
    `${JSON.stringify(stateTools)} vs ${JSON.stringify(publishState)}`
  );

  // ── every other connector surface ─────────────────────────────────────────
  //
  // The checks above read the raw engine. Hosts are sent to /mcp, which wraps
  // every raw tool in a session layer with its own annotations and schemas, and
  // ChatGPT to the /mcp/chatgpt aliases; the task endpoints scope the raw engine.
  // Each is listed live and held to the same three promises.
  console.log('\n=== Every other connector surface: effects, schema subset, Gemini legality ===');
  const mcpModule = (file) => import(pathToFileURL(path.join(__dirname, '..', 'mcp', file)).href);
  const { buildWorkflowServer } = await mcpModule('workflow_tools.js');
  const { WorkflowSessions } = await mcpModule('workflow_sessions.js');
  const { JobStore } = await mcpModule('job_store.js');
  const listed = async (built) => {
    const [c, s] = InMemoryTransport.createLinkedPair();
    const lister = new Client(
      { name: 'contract-gate-surface', version: '0' },
      { capabilities: {} }
    );
    await Promise.all([built.connect(s), lister.connect(c)]);
    try {
      return (await lister.listTools()).tools;
    } finally {
      await lister.close();
      await built.close();
    }
  };
  const sessions = new WorkflowSessions({ store: new JobStore() });
  const workflow = (domain, compatibility) =>
    buildWorkflowServer({ domain, sessions, compatibility });
  const recipeTools = EXPECTED_TOOLS.filter((name) => !name.startsWith('lyric_'));
  const lyricTools = EXPECTED_TOOLS.filter((name) => name.startsWith('lyric_'));
  const CONTROLS = ['get_operation', 'resume_operation'];
  const otherSurfaces = [
    {
      label: 'raw /mcp/recipe',
      tools: await listed(buildServer({ task: { domain: 'recipe' } })),
      expect: recipeTools,
    },
    {
      label: 'raw /mcp/lyrics',
      tools: await listed(buildServer({ task: { domain: 'lyrics' } })),
      expect: lyricTools,
    },
    {
      label: '/mcp',
      session: true,
      compatibility: true,
      tools: await listed(await workflow(null, true)),
      expect: [...EXPECTED_TOOLS, ...CONTROLS, 'begin_lyrics'],
    },
    {
      label: '/mcp/chatgpt',
      session: true,
      tools: await listed(await workflow(null, false)),
      expect: [...EXPECTED_TOOLS, ...CONTROLS, 'begin_lyrics'],
    },
    {
      label: '/mcp/chatgpt/recipe',
      session: true,
      tools: await listed(await workflow('recipe', false)),
      expect: [...recipeTools, ...CONTROLS],
    },
    {
      label: '/mcp/chatgpt/lyrics',
      session: true,
      tools: await listed(await workflow('lyrics', false)),
      expect: [...lyricTools, ...CONTROLS, 'begin_lyrics'],
    },
  ];
  // Lookups read the catalog or the lexicon and hold nothing for the caller.
  const LOOKUPS = new Set([
    'search_catalog',
    'search_prefaces',
    'get_instrument',
    'get_tradition',
    'list_traditions',
    'list_options',
    'lyric_types',
    'get_operation',
  ]);
  // On a session surface every tool that opens or takes a session_id records
  // it. A repeat with the same session_id and arguments returns the same
  // operation, except where a call opens a new session, or (on /mcp) runs the
  // raw engine without one, whose lyric_revise advances its run.
  const effects = (surface, name) => {
    const rawChanges = ['lyric_sweep', 'lyric_revise'].includes(name);
    if (!surface.session) return { read: name !== 'lyric_revise', same: !rawChanges };
    if (LOOKUPS.has(name)) return { read: true, same: true };
    const opens = ['start_recipe', 'begin_lyrics'].includes(name);
    return { read: false, same: !opens && !(surface.compatibility && rawChanges) };
  };
  const leaksCarried = (declarations) =>
    declarations
      .filter(
        (d) =>
          d.parameters?.properties?.[WORKSPACE_PROPERTY] ||
          d.parameters?.properties?.[STATE_PROPERTY]
      )
      .map((d) => d.name);
  for (const surface of otherSurfaces) {
    const listedNames = surface.tools.map((t) => t.name).sort();
    check(
      `${surface.label}: advertises exactly its ${surface.expect.length} tools`,
      JSON.stringify(listedNames) === JSON.stringify([...surface.expect].sort()),
      JSON.stringify(listedNames)
    );
    const misdescribed = surface.tools.filter((t) => {
      const a = t.annotations || {};
      const e = effects(surface, t.name);
      return (
        a.openWorldHint !== false ||
        a.destructiveHint === true ||
        a.readOnlyHint !== e.read ||
        a.idempotentHint !== e.same
      );
    });
    check(
      `${surface.label}: annotations say what each tool touches, and none reaches outside`,
      misdescribed.length === 0,
      misdescribed.map((t) => `${t.name} ${JSON.stringify(t.annotations)}`).join('; ')
    );
    const structural = surface.tools
      .flatMap((t) => scanSchema(t.name, t.inputSchema))
      .filter((hit) => !EXEMPT.has(hit));
    check(
      `${surface.label}: no unexempted structural keywords`,
      structural.length === 0,
      structural.join(', ')
    );
    const unboundedHere = surface.tools.flatMap((t) => unboundedArrays(t.name, t.inputSchema));
    check(
      `${surface.label}: every input array declares maxItems`,
      unboundedHere.length === 0,
      unboundedHere.join(', ')
    );
    const derived = toGeminiDeclarations(surface.tools);
    const rejected = [
      ...scanGeminiIllegal(derived.declarations),
      ...leaksCarried(derived.declarations),
    ];
    check(
      `${surface.label}: derived Gemini declarations are legal and carry no workspace or state`,
      rejected.length === 0 && derived.declarations.length === surface.tools.length,
      rejected.join(', ')
    );
  }
  // The website chat's own server is published nowhere, but the declarations
  // derived from it are the document Google actually parses for the chat bar.
  const chatTools = await listed(buildServer({ kitchen: true }));
  const chatDerived = toGeminiDeclarations(chatTools).declarations;
  const chatRejected = [...scanGeminiIllegal(chatDerived), ...leaksCarried(chatDerived)];
  check(
    "website chat's server: derived Gemini declarations are legal and carry no workspace or state",
    chatRejected.length === 0,
    chatRejected.join(', ')
  );
  const outward = chatTools
    .filter((t) => t.annotations?.openWorldHint !== false)
    .map((t) => t.name);
  check(
    "website chat's server: only its lyric_revise reaches a model provider",
    JSON.stringify(outward) === '["lyric_revise"]',
    JSON.stringify(outward)
  );

  // ── a chain id is usable, not merely findable ─────────────────────────────
  //
  // Every other id in this catalog is addressed by itself. A chain id is only
  // usable as `chain: {<stage>: <id>}`, so search returning the id alone left a
  // one-in-eight guess at the end of a successful lookup — measured as a 14-call,
  // 93k-token failure loop on a prompt that now resolves in 5 calls.
  console.log('\n=== Chain ids carry the stage that accepts them ===');
  // The query is the first plain word of the names of four chain entries drawn by seed from the catalog
  // (the owner's rule of 11 Dec 2026: no typed words in tests), so the search
  // has real entries to find on any seed.
  const chainQuery = (() => {
    const { createHash } = require('crypto');
    const seed = (process.env.LYRIC_DRAW_SEED || 'default');
    const key = (id) =>
      createHash('sha256').update(`${seed}/connector-contract/chain/${id}`).digest('hex');
    const items = require('./_loader.js').CHAIN_SECTIONS.flatMap((sec) => sec.items || []);
    const picked = [...items].sort((a, b) => (key(a.id) < key(b.id) ? -1 : 1)).slice(0, 4);
    if (picked.length < 4)
      throw new Error('PREMISE: the catalog holds fewer than four chain entries');
    return picked
      .map((i) => i.name.match(/[A-Za-z]{4,}/)?.[0] ?? '')
      .join(' ')
      .trim();
  })();
  const chainHits = JSON.parse(
    (
      await call('search_catalog', {
        query: chainQuery,
        types: ['chain'],
        limit: 25,
      })
    ).text
  ).items;
  check('search_catalog returns chain hits to check', chainHits.length > 0, `${chainHits.length}`);
  const sections = JSON.parse((await call('list_options', { kind: 'chain_sections' })).text).items;
  const stageIds = new Set(sections.map((s) => s.id));
  const stageless = chainHits.filter((h) => !h.stage || !stageIds.has(h.stage));
  check(
    'every chain hit names a real stage',
    stageless.length === 0,
    stageless.map((h) => h.id).join(', ')
  );

  // The stage a hit claims must be the stage that actually accepts it — a label
  // that is merely present but wrong is worse than none, because it is believed.
  let stageAccepts = true;
  let stageDetail = '';
  for (const hit of chainHits.slice(0, 6)) {
    const r = await edited([{ action: 'set_environment', card, chain: { [hit.stage]: hit.id } }]);
    if (r.err) {
      stageAccepts = false;
      stageDetail = `${hit.id} → ${hit.stage}: ${r.err}`;
      break;
    }
  }
  check('the stage a hit names is the stage that takes the id', stageAccepts, stageDetail);

  // And the recovery path: a REAL id filed under the wrong stage is the mistake
  // search used to force, so the refusal has to name the stage that would take
  // it rather than say "Unknown" and stop.
  //
  // The pair is SEARCHED FOR rather than named: an id that happens to exist in
  // two stages would be accepted by both, and hardcoding such a pair would print
  // a green row for an assertion that never ran. Finding a pair that genuinely
  // errors is what makes the row mean something.
  let misfiledErr = null;
  let misfiledExpect = null;
  let misfiledLabel = '';
  outer: for (const hit of chainHits) {
    for (const stage of stageIds) {
      if (stage === hit.stage) continue;
      const r = await edited([{ action: 'set_environment', card, chain: { [stage]: hit.id } }]);
      if (r.err) {
        misfiledErr = r.err;
        // Captured here, not re-derived from the label afterwards: looking the
        // hit up again by substring matched whichever OTHER hit's id happened to
        // be a substring of this one, and compared against that one's stage.
        misfiledExpect = hit.stage;
        misfiledLabel = `${stage}:${hit.id} (really ${hit.stage})`;
        break outer;
      }
    }
  }
  check('a misfiled chain id could be exercised at all', !!misfiledErr, 'no rejecting pair found');
  if (misfiledErr) {
    check(
      'a real id in the wrong stage is refused with the stage that would take it',
      misfiledErr.includes(`"${misfiledExpect}" stage`),
      `${misfiledLabel} → ${misfiledErr}`
    );
  }

  // A stage that does not exist is refused by the published schema (chain is
  // strict) before the engine sees it, so the schema's message is the only one
  // a caller gets — it has to name the stages, not just "Unrecognized key".
  const badStage = await edited([{ action: 'set_environment', chain: { mick: 'x' } }]);
  check(
    'an unknown chain stage is refused with the stages that exist',
    !!badStage.err &&
      // The SDK prints the issue as JSON, so the quotes arrive escaped.
      /Unknown chain stage \\?"mick\\?"/.test(badStage.err) &&
      [...stageIds].every((s) => badStage.err.includes(s)),
    badStage.err?.slice(0, 200)
  );

  // ── a variant id is usable, not merely findable ───────────────────────────
  //
  // The same invariant as the chain block above, for the type that needed it
  // most and did not have it. set_variant takes (card, part, variant), so a
  // variant row without a part is the one-in-4051 version of the chain problem;
  // and because mergeFamilyParts copies the materials table into every string
  // instrument, the old per-tuple rows also repeated one id up to hundreds of
  // times — the variant query returned 5,354 rows whose top ten held two distinct ids.
  //
  // Gated here because the chain fix proved the class is real and then this
  // gate only ever checked chains: the invariant was enforced on the type that
  // had already been fixed, and absent on the type still broken.
  console.log('\n=== Variant hits are distinct and carry their parts ===');
  const variantWord = (() => {
    const cat = require('./_loader.js');
    const variants = cat.INSTRUMENTS.flatMap((i) => (i.parts || []).flatMap((p) => p.variants || []));
    const named = variants.filter((v) => /[A-Za-z]{4,}/.test(v.name || ''));
    return seededPick(named, 'connector-contract/variant', (v) => v.id).name.match(/[A-Za-z]{4,}/)[0];
  })();
  const variantHits = JSON.parse(
    (await call('search_catalog', { query: variantWord, types: ['variant'], limit: 25 })).text
  ).items;
  check(
    'search_catalog returns variant hits to check',
    variantHits.length > 0,
    `${variantHits.length}`
  );
  const dupeIds = variantHits.length - new Set(variantHits.map((h) => h.id)).size;
  check('no duplicate variant ids on a page', dupeIds === 0, `${dupeIds} duplicate row(s)`);
  const uncounted = variantHits.filter((h) => !Number.isInteger(h.part_count) || h.part_count < 1);
  check(
    'every variant hit says how many parts accept it',
    uncounted.length === 0,
    uncounted.map((h) => h.id).join(', ')
  );
  // When the row DOES enumerate parts, the list must be the WHOLE list. A
  // truncated list is worse than none: the caller cannot tell that the part
  // their card actually uses was cut, so they pick from a sample and get
  // refused. Either the row answers the question completely or it reports the
  // size and sends the caller to get_instrument — never a plausible-looking
  // prefix.
  const enumerated = variantHits.filter((h) => Array.isArray(h.parts));
  const truncated = enumerated.filter((h) => h.parts.length !== h.part_count);
  check(
    'an enumerated parts list is complete, never a truncated sample',
    truncated.length === 0,
    truncated.map((h) => `${h.id}: ${h.parts.length}/${h.part_count}`).join(', ')
  );

  // ── a borrowed variant says so ────────────────────────────────────────────
  //
  // mergeFamilyParts lends every string material to every string part and every
  // tonewood to every soundbox, deliberately — this catalog synthesizes audio
  // and is not bound by buildability. The consequence is that 96.4% of all
  // (instrument, part, variant) tuples are borrowed rather than authored:
  // 311,908 of 323,709, across 354 instruments.
  //
  // That is fine as a capability and indefensible as an undifferentiated list.
  // get_instrument used to return all 803 of kithara's string variants with
  // `ernie_ball_slinky_bass` and `kithara_gut` shaped identically, so a caller
  // could neither honour the period default nor knowingly override it. The
  // distinction existed in the data and died at the serializer.
  //
  // Gated because it is invisible when it breaks: dropping the flag again would
  // change no count, throw no error, and fail no other check here.
  // ── the material palette reaches things that are not guitars ──────────────
  //
  // augmentUniversalMaterial lends the tonewood union to parts that carry a
  // curated wood variant, gated by a name test. That test was written in a
  // lutherie vocabulary — top, back, sides, soundboard — and silently excluded
  // every resonant wooden body that is not shaped like a guitar. Measured: 178
  // instruments carried curated wood variants on a part the predicate did not
  // recognise, nearly all drums, on parts named exactly what a drum's wood is
  // called (djembe_wood, conga_shell_wood, drum_kit.shell_wood).
  //
  // Gated on the drums specifically, and on the aggregate, because this is a
  // REGEX. It narrows by accident — one more clause, one changed word boundary
  // — and nothing else here would notice: no count changes in the API (the
  // static build strips lent variants), no recipe changes (lent variants are
  // never defaults), no error. It would simply stop being possible to make a
  // djembe out of maple.
  console.log('\n=== The material palette is not guitar-shaped ===');
  const cat = require('./_loader.js');
  const lends = (id) => {
    const inst = (cat.INSTRUMENTS || []).find((i) => i.id === id);
    return !!inst && (inst.parts || []).some((p) => (p.variants || []).some((v) => v.expanded));
  };
  // The drums are the predicate-coverage cases. phorminx and aulos are the two
  // the audit named by hand, and they failed for two DIFFERENT reasons worth
  // keeping pinned: the aulos already had a materials part called "Build and
  // materials" and was excluded by the plural alone, while the phorminx had no
  // material part at all until one was authored (references/02_instruments.js).
  for (const id of ['djembe', 'congas', 'drum_kit', 'atabaque', 'bodhran', 'aulos', 'phorminx']) {
    check(`${id} can take a material edit`, lends(id), 'no part carries lent material variants');
  }
  // One per POOL, because there are four and each can die independently. A drum
  // whose only material choice is its head needs the membrane pool; a timbale
  // shell or a tambourine's jingles need the metal one. Neither existed until
  // the partition showed 71 and 68 instruments sitting on parts named "Head
  // material" and "Shell metal" with nowhere to draw from.
  const lentKinds = new Set();
  for (const i of cat.INSTRUMENTS || [])
    for (const p of i.parts || [])
      for (const v of p.variants || []) if (v.expanded) lentKinds.add(v.expanded);
  for (const kind of ['string', 'wood', 'membrane', 'metal']) {
    check(
      `the ${kind} material pool is populated`,
      lentKinds.has(kind),
      `no variant carries expanded:${kind}`
    );
  }
  const lendCount = (cat.INSTRUMENTS || []).filter((i) =>
    (i.parts || []).some((p) => (p.variants || []).some((v) => v.expanded))
  ).length;
  // A floor rather than an equality: the catalog grows, and a gate that has to
  // be re-numbered on every import is a gate people edit without reading. 440
  // sits just under the measured 459 — low enough not to be brittle, high
  // enough that losing a pool, or reverting the predicate (354), fails it.
  check(
    'the material palette reaches at least 600 instruments',
    lendCount >= 600,
    `only ${lendCount} instruments carry lent material variants`
  );

  // A material the pool held twice under two ids (pure_nickel / pure_nickel_h:
  // one label, one set of descriptors) is listed once per part; the other id is
  // lent as an alias (alias_of, scripts/_merge.js). It is not listed, but a
  // workspace, a stored card or a caller may already carry it, so it must still
  // resolve for set_variant and render exactly as the sound it stands for.
  console.log('\n=== A sound offered twice is listed once, and the other id still resolves ===');
  let alias = null;
  for (const i of cat.INSTRUMENTS || []) {
    for (const p of i.parts || []) {
      const a = (p.variants || []).find((v) => v.alias_of);
      if (a) {
        alias = { inst: i.id, part: p.id, id: a.id, of: a.alias_of, name: a.name };
        break;
      }
    }
    if (alias) break;
  }
  check('the material pools lend at least one alias', !!alias);
  if (alias) {
    const listed = JSON.parse(
      (
        await call('get_instrument', {
          id: alias.inst,
          part: alias.part,
          query: alias.name,
          limit: 200,
        })
      ).text
    );
    const ids = ((listed.parts || [])[0]?.variants || []).map((v) => v.id);
    check(
      'get_instrument lists the sound once: the alias is absent and what it stands for is present',
      !ids.includes(alias.id) && ids.includes(alias.of),
      `${alias.inst}.${alias.part}: ${alias.id} listed=${ids.includes(alias.id)}, ${alias.of} listed=${ids.includes(alias.of)}`
    );
    check(
      'the part reports how many ids it resolves but does not list',
      Number.isInteger((listed.parts || [])[0]?.alias_count) && listed.parts[0].alias_count > 0,
      `alias_count=${(listed.parts || [])[0]?.alias_count}`
    );
    const added = await edited([{ action: 'add_instrument', instrument: alias.inst }]);
    const card = (added.workspace?.cards || []).find((c) => c.instrumentId === alias.inst)?.id;
    const pick = async (variant) => {
      const r = await call('edit_recipe', {
        workspace: added.workspace,
        edits: [{ action: 'set_variant', card, part: alias.part, variant }],
      });
      return r.isError ? { err: r.text } : JSON.parse(r.text);
    };
    const viaAlias = await pick(alias.id);
    const viaSurvivor = await pick(alias.of);
    check(
      'set_variant accepts the alias id and reports it in `changed.parts`',
      !viaAlias.err &&
        viaAlias.cards?.find((c) => c.card === card)?.changed?.parts?.[alias.part] === alias.id,
      viaAlias.err || JSON.stringify(viaAlias.cards?.find((c) => c.card === card)?.changed)
    );
    check(
      'the alias renders exactly as the sound it stands for',
      !viaAlias.err && !viaSurvivor.err && viaAlias.recipe === viaSurvivor.recipe,
      `${alias.id} vs ${alias.of}`
    );
  }

  console.log('\n=== A borrowed variant is marked as one ===');
  const kithara = JSON.parse(
    (await call('get_instrument', { id: 'kithara', part: 'kithara_strings', limit: 6 })).text
  );
  const strings = (kithara.parts || [])[0] || {};
  const vs = strings.variants || [];
  check(
    'the part reports how many variants are curated for this instrument',
    Number.isInteger(strings.curated_count) && strings.curated_count < strings.variant_count,
    `curated_count=${strings.curated_count} variant_count=${strings.variant_count}`
  );
  check(
    'curated variants are listed before borrowed ones',
    vs.length > 1 && !vs[0].borrowed && vs[vs.length - 1].borrowed,
    vs.map((v) => v.id + (v.borrowed ? '[b]' : '')).join(', ')
  );
  check(
    'the borrowed ones carry the flag and the curated ones do not',
    vs.some((v) => v.borrowed) && vs.some((v) => !v.borrowed),
    `${vs.filter((v) => v.borrowed).length} borrowed of ${vs.length} shown`
  );
  const wordHits = JSON.parse(
    (await call('search_catalog', { query: variantWord, types: ['variant'], limit: 5 })).text
  ).items;
  check(
    'a search hit separates where it is OFFERED from where it is AUTHORED',
    wordHits.length > 0 &&
      wordHits.every((h) => Number.isInteger(h.instruments) && Number.isInteger(h.curated_for)),
    JSON.stringify(wordHits[0] || null)
  );

  const untouched = envRes.cards?.filter((c) => c.card !== card) || [];
  check(
    'cards nobody edited carry no `changed` key',
    untouched.length > 0 && untouched.every((c) => !c.changed)
  );

  console.log(
    failures === 0
      ? '\nCONNECTOR CONTRACT: PASS — surface, annotations, schema subset and edit visibility all hold.'
      : `\nCONNECTOR CONTRACT: FAIL — ${failures} check(s) above.`
  );
  process.exit(failures === 0 ? 0 : 1);
})().catch((e) => {
  console.error('\nCONNECTOR CONTRACT: FAIL — gate threw:', e && e.stack ? e.stack : e);
  process.exit(1);
});
