import { resumeStopped } from './test_resume_stopped.mjs';
// test.mjs — checks the MCP engine drives the deterministic workspace correctly.
// Engine tests need no SDK; the server-build check is skipped if the SDK isn't
// installed (npm ci in mcp/). Run: npm test
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { decodeState, encodeState } from './state_codec.js';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { posix } from 'node:path';
import { fileURLToPath } from 'node:url';
import * as E from './engine.js';
import { TOOL_BUDGET_MS } from './budget.js';
import { assertCorruptSpendFailsClosed } from './test_spend_store.mjs';
import { drawBatch } from './corpus_lines.mjs';
// Keep a real network client for the checks that exercise localhost HTTP while
// model fixtures replace globalThis.fetch. Checks themselves execute serially.
const NET_FETCH = globalThis.fetch;

// THE SURFACE THE INTERVIEW TESTS BELOW DRIVE (M-254). The chat surface
// COOKS by default since 2026-09-06: every lyric_revise call it makes is
// `writer: 'kitchen'` and the interview fields never reach the tool from
// there. The M-158/M-221/M-226/M-229/M-232/M-248 blocks test the INTERVIEW
// mechanics — state carry, answer folding, the parked rewrite — which still
// exist for MCP clients that write their own lines and for a measured
// comparison; they run under the interview surface, declared here once.
// The kitchen block sets its own surface around its own calls.
process.env.LYRIC_CHAT_WRITER = 'interview';
const machine = (findings = [], extra = {}) => ({
  version: 1,
  status: 'graded',
  findings,
  coverage: { certified: true },
  ...extra,
});
const finding = (code, severity, locations = [], message = code) => ({
  code,
  severity,
  locations,
  message,
});
const hash = (value) => createHash('sha256').update(value).digest('hex');
function certifiedTestDelivery(payload) {
  const latest = payload.tools?.filter((t) => t.name === 'lyric_revise').at(-1);
  if (latest?.exit_code !== 0 || latest.error || payload.stopped || payload.error) return payload;
  const final_draft = [payload.reply];
  const task = { domain: 'lyrics', brief: 'local transport fixture', plan: {} };
  const draft_fp = hash(payload.reply).slice(0, 10);
  const final_draft_sha256 = hash(JSON.stringify(final_draft));
  Object.assign(latest, { certified: true, draft_fp, final_draft_sha256 });
  return {
    ...payload,
    task,
    artifact: { text: payload.reply, final_draft, certified: true, draft_fp, final_draft_sha256 },
    completion: {
      certified: true,
      draft_fp,
      final_draft_sha256,
      delivery_sha256: hash(payload.reply),
      task_sha256: hash(JSON.stringify(task)),
    },
  };
}

// Raw merged catalog (with the universal cross-instrument materials present) so the
// guard below can tell a curated variant from a borrowed (expanded, auto:false) one.
//
// This comment used to end "getInstrument strips expanded variants, so it can't
// be used for this", and getInstrument does not strip them — it returns all 803
// of kithara's string variants, of which 2 are authored for a kithara. It is the
// STATIC API build that strips them, which is why api/instruments/kithara.json
// lists exactly gut and sinew. Two surfaces, opposite policies, one sentence
// conflating them; the borrowed copies now come back marked, so the raw catalog
// is no longer the only place the difference is visible.
const require = createRequire(import.meta.url);
const C = require('../scripts/_loader.js');
const EXPANDED = new Set();
for (const inst of C.INSTRUMENTS || [])
  for (const p of inst.parts || [])
    for (const v of p.variants || []) if (v.expanded) EXPANDED.add(`${inst.id}|${p.id}|${v.id}`);

// A part is a disjoint CI ownership boundary. Without --part the standing
// command still runs this entire suite, in its original order. The planner
// fixture is initialized independently for revision and title checks; no part
// inherits a warm worker, remembered run, or mocked fetch from another process.
const PARTS = JSON.parse(
  readFileSync(new URL('../scripts/ci_mcp_test_parts.json', import.meta.url), 'utf8')
);
const suiteStarted = performance.now();
const partArg = process.argv.find((arg) => arg.startsWith('--part='));
const PART = partArg ? partArg.slice('--part='.length) : null;
if (process.argv.includes('--list-parts')) {
  console.log(JSON.stringify(PARTS));
  process.exit(0);
}
if ((partArg && !PARTS.includes(PART)) || (partArg && process.argv.includes('--checks-only'))) {
  console.error(
    `test.mjs: --part must name one of ${PARTS.join(', ')} and cannot accompany --checks-only`
  );
  process.exit(2);
}
const runs = (part) => PART === null || PART === part;
let passed = 0;
// EVERY LINE, WORD, TITLE AND TOPIC this file sends as song text is drawn by
// seed from the real song collection (the owner's rule, 1 Dec 2026: no typed
// writing in tests), in one start of the drawing tool. Print `DRAWN.lines.seed`
// with a failure to replay it. What stays typed is a label, never song text:
// single letters, number words standing for their line numbers, made-up
// non-words and the engine's own report wording.
const DRAWN = drawBatch({
  lines: { n: 18, tag: 'mcp-test/lines', words: '4-8', plain: true, readable: true },
  titles: { n: 3, tag: 'mcp-test/titles', words: '2-4', letters: true },
  words: { n: 1, tag: 'mcp-test/words', wordList: true },
  // Rhyme pairs whose last words share their spelling from the rime on, for
  // a report fixture that quotes a same-spelled-ending finding.
  spelled: { n: 20, tag: 'mcp-test/spelled', wordPairs: 'rhyme' },
  // The live checks' song text, sent only when the lexicon is staged. Every
  // line sent to a real grade is plain (no dash or double quote), read by the
  // dictionary throughout, and keyed (its last word has an end key), so a
  // grade can hold it to a rhyme without refusing it.
  liveLines: {
    n: 260,
    tag: 'mcp-test/live-lines',
    words: '4-8',
    plain: true,
    readable: true,
    keyed: true,
  },
  // Rhyme pairs a writer could use: the partner word drawn evenly, the two
  // spelled differently from the rime on.
  livePairs: {
    n: 120,
    tag: 'mcp-test/live-pairs',
    pairs: 'rhyme',
    words: '4-8',
    plain: true,
    readable: true,
    spread: true,
    unlikeSpelling: true,
  },
  // Rhyme pairs spelled alike from the rime on: the pair the same-spelled-
  // ending ban refuses. As lines, and as words.
  liveLike: {
    n: 12,
    tag: 'mcp-test/live-like',
    pairs: 'rhyme',
    words: '4-8',
    plain: true,
    readable: true,
    likeSpelling: true,
  },
  liveLikeWords: { n: 12, tag: 'mcp-test/live-like-words', wordPairs: 'rhyme', likeSpelling: true },
  // Word pairs that begin on one consonant sound and share nothing else.
  liveAllit: { n: 12, tag: 'mcp-test/live-allit', wordPairs: 'alliteration' },
  liveWords: { n: 12, tag: 'mcp-test/live-words', wordList: true, nonwords: 2 },
  // Two word pairs the worker checks screen, warm and cold.
  screenPairs: { n: 2, tag: 'mcp-test/screen-pairs', wordPairs: 'rhyme' },
});
const LINES = DRAWN.lines.lines.map((d) => d.line);
const TITLES = DRAWN.titles.lines.map((d) => d.line.replace(/[^A-Za-z' ]+/g, '').trim());
const WORD = DRAWN.words.words[0].word;
// The longest spelled ending two words share, in letters.
const sharedEnd = (a, b) => {
  let k = 0;
  while (k < Math.min(a.length, b.length) && a[a.length - 1 - k] === b[b.length - 1 - k]) k++;
  return a.slice(a.length - k);
};
const SPELLED = DRAWN.spelled.word_pairs.find(([a, b]) => sharedEnd(a, b).length >= 2);
assert.ok(
  SPELLED,
  `PREMISE: no drawn rhyme pair shares a spelled ending (seed ${DRAWN.spelled.seed})`
);
const SPELLED_END = sharedEnd(...SPELLED);
const [SCREEN_A, SCREEN_B] = DRAWN.screenPairs.word_pairs.map((pair) => ['screen', ...pair]);
// Each check settles before another can replace process-global fetch or state.
// Running these concurrently allowed one test to consume another test's model
// response, hiding failures and producing order-dependent results.
async function check(name, fn) {
  if (!runs('offline')) return;
  try {
    await fn();
    console.log(`  ok  ${name}`);
    passed++;
  } catch (err) {
    console.error(`FAIL  ${name}\n      ${err.stack || err.message}`);
    process.exitCode = 1;
  }
}
// Simulate the model threading state: round-trip the workspace through JSON.
const thread = (ws) => JSON.parse(JSON.stringify(ws));

await check('catalog loaded', () => {
  assert.ok(E.counts.traditions > 1000 && E.counts.instruments > 400 && E.counts.prefaces > 500);
});

await check('start_recipe = the Current Recipe (deterministic, primary-only header)', () => {
  const r = E.startRecipe({ traditions: ['garage_rock'] });
  assert.equal(r.mode, 'single');
  assert.ok(r.recipe.startsWith('Garage rock, '), `header: ${r.recipe.slice(0, 30)}`);
  assert.ok(!/Garage rock \+/.test(r.recipe), 'no auto-staple in header');
  assert.ok(r.recipe.length <= 1000 && r.recipe.length > 900);
  assert.equal(r.cards.length, 5);
  assert.ok(r.workspace && Array.isArray(r.workspace.cards));
  const voice = r.cards.find((c) => c.instrument === 'voice');
  assert.equal(
    voice.preface,
    'evangelizing',
    'cards summary surfaces the auto-deduped preface (not null)'
  );
});

await check('max_chars ceiling honored', () => {
  const r = E.startRecipe({ traditions: ['garage_rock'], max_chars: 300 });
  assert.ok(r.recipe_chars <= 300, `got ${r.recipe_chars}`);
});

await check('max_chars above 1000 is clamped to the canonical 1000-char cap', () => {
  // The tool schema rejects >1000 at the boundary (max: 1000); the engine
  // clamps defensively so a direct call can't blow past the Current-Recipe cap.
  for (const mc of [1001, 4000, Number.MAX_SAFE_INTEGER]) {
    const r = E.startRecipe({ traditions: ['garage_rock'], max_chars: mc });
    assert.ok(r.recipe_chars <= 1000, `max_chars=${mc} produced ${r.recipe_chars} chars`);
  }
});

await check('edit_recipe set_preface re-derives + labels verbatim (state threaded)', () => {
  const s = E.startRecipe({ traditions: ['garage_rock'] });
  const r = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [{ action: 'set_preface', card: 'voice', preface: 'satirical' }],
  });
  assert.ok(/(^|,\s*)satirical voice:/.test(r.recipe), 'preface labeled verbatim');
  const voice = r.workspace.cards.find((c) => c.instrumentId === 'voice');
  assert.ok(
    voice.prefaceLock === true && voice.preface === 'satirical',
    'preface locked on the card'
  );
  assert.notDeepEqual(voice.parts, s.workspace.cards[0].parts, 'voice settings re-derived');
});

await check('set_preface never AUTO-selects a borrowed (auto:false) material', () => {
  // The universal cross-instrument materials are auto:false — a human picks them,
  // the inverse-configure optimizer must never reach for one on its own. This guards
  // scripts/_inverse_configure.js (shared by connector + CLI) against re-introducing
  // the borrowed-material auto-pick that the wood/strings merge let slip in. afrobeat
  // seeds material instruments (guitar/bass body_wood + string parts, drum shell_wood),
  // all with CURATED defaults — so any expanded pick after set_preface is the bug.
  const s = E.startRecipe({ traditions: ['afrobeat'] });
  const prefaces = ['shrieking', 'keening', 'brooding', 'caressing', 'raging', 'groaning'];
  let runs = 0;
  for (const seed of s.workspace.cards) {
    const before = { ...seed.parts };
    for (const pref of prefaces) {
      const r = E.editRecipe({
        workspace: thread(s.workspace),
        edits: [{ action: 'set_preface', card: seed.instrumentId, preface: pref }],
      });
      const edited = r.workspace.cards.find((c) => c.instrumentId === seed.instrumentId);
      for (const [partId, vid] of Object.entries(edited.parts || {})) {
        if (EXPANDED.has(`${seed.instrumentId}|${partId}|${vid}`)) {
          assert.equal(
            before[partId],
            vid,
            `set_preface("${pref}") auto-selected borrowed material ${seed.instrumentId}.${partId}=${vid}`
          );
        }
      }
      runs++;
    }
  }
  assert.ok(runs >= 6, `expected several inverse runs, got ${runs}`);
});

await check('edit_recipe add_tradition reflects in the header (explicit staple)', () => {
  const s = E.startRecipe({ traditions: ['garage_rock'] });
  const r = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [{ action: 'add_tradition', tradition: 'punk' }],
  });
  assert.ok(r.recipe.startsWith('Garage rock + Punk, '), `header: ${r.recipe.slice(0, 40)}`);
  assert.ok(r.cards.length > s.cards.length);
});

await check('edit_recipe set_variant applies + chains multiple edits', () => {
  const s = E.startRecipe({ traditions: ['garage_rock'] });
  const r = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [
      {
        action: 'set_variant',
        card: 'electric_guitar_single_coil',
        part: 'body_wood',
        variant: 'mahogany',
      },
      { action: 'remove_instrument', card: 'tonewheel_organ' },
    ],
  });
  assert.ok(/mahogany/.test(r.recipe));
  assert.equal(r.cards.length, 4);
  assert.ok(!r.cards.some((c) => c.instrument === 'tonewheel_organ'));
});

await check('set_environment with no card targets the environment card (and only it)', () => {
  // The recipe renders its tuning/room/chain from ONE card — the first that has
  // any (envCardOf) — so an omitted `card` has one correct meaning. Asserting the
  // recipe MOVED (not just that a field was written) is the point: a default that
  // wrote to some other card would leave the output identical and look like it
  // had worked.
  const s = E.startRecipe({ traditions: ['ethio_jazz'] });
  const r = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [{ action: 'set_environment', room: 'cathedral', tuning: 'gamelan_pelog' }],
  });
  assert.notEqual(r.recipe, s.recipe, 'recipe did not change');
  assert.match(r.recipe, /cathedral/);
  assert.equal(r.workspace.cards[0].room, 'cathedral');
  assert.equal(r.render_scope.environment_card, r.workspace.cards[0].id);
  assert.equal(r.render_scope.environment_settings.room, 'cathedral');
  assert.equal(
    r.cards.filter((c) => c.changed).length,
    1,
    'the default must touch exactly one card, not the whole roster'
  );
  // The per-instrument actions keep requiring an explicit card — an omitted one
  // there is a real ambiguity, not a single obvious target.
  for (const bad of [
    { action: 'set_preface', preface: 'woozy' },
    { action: 'set_variant', part: 'body_wood', variant: 'mahogany' },
  ]) {
    assert.throws(
      () => E.editRecipe({ workspace: thread(s.workspace), edits: [bad] }),
      /requires "card"/,
      `${bad.action} should still require a card`
    );
  }
  // No cards at all is still an error, and it names what to do instead.
  assert.throws(
    () =>
      E.editRecipe({
        workspace: { cards: [] },
        edits: [{ action: 'set_environment', room: 'cathedral' }],
      }),
    /no cards.*start_recipe/
  );
});

await check('a card-less set_environment keeps the tuning and chain when a bare card leads', () => {
  // The audit repro: a bare theremin moved to the front is cards[0] but not the
  // environment card. Writing the room onto it made it the environment card and
  // the recipe lost its tuning, mic, pre, tape and console.
  const s = E.startRecipe({ traditions: ['appalachian_folk'] });
  const lead = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [
      { action: 'add_instrument', instrument: 'theremin' },
      { action: 'move_instrument', card: 'theremin' },
    ],
  });
  assert.equal(lead.workspace.cards[0].instrumentId, 'theremin');
  const envBefore = lead.render_scope.environment_settings;
  const r = E.editRecipe({
    workspace: thread(lead.workspace),
    edits: [{ action: 'set_environment', room: 'cathedral' }],
  });
  assert.equal(r.workspace.cards[0].room, null, 'the bare lead card was written to');
  assert.equal(r.render_scope.environment_card, lead.render_scope.environment_card);
  assert.deepEqual(r.render_scope.environment_settings, { ...envBefore, room: 'cathedral' });
  assert.match(r.recipe, /cathedral/);
  assert.match(r.recipe, /ribbon/, 'the mic the recipe had is gone');
});

await check('an environment that stops rendering is reported, not lost silently', () => {
  const s = E.startRecipe({ traditions: ['appalachian_folk'] });
  const set = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [{ action: 'set_environment', room: 'cathedral' }],
  });
  assert.deepEqual(set.render_warnings, []);
  const envCard = set.render_scope.environment_card;
  for (const edits of [
    [{ action: 'remove_instrument', card: envCard }],
    [{ action: 'move_instrument', card: set.cards[1].card }],
  ]) {
    const r = E.editRecipe({ workspace: thread(set.workspace), edits });
    assert.doesNotMatch(r.recipe, /cathedral/);
    const w = r.render_warnings.find((x) => x.code === 'ENVIRONMENT_MOVED');
    assert.ok(w, `${edits[0].action} dropped the room without a warning`);
    assert.equal(w.card, envCard);
    assert.equal(w.settings.room.was, 'cathedral');
    assert.equal(w.environment_card, r.render_scope.environment_card);
    // Named as edits name cards, by instrument, beside the card ids.
    const inst = (id) => set.workspace.cards.find((c) => c.id === id)?.instrumentId;
    assert.equal(w.instrument, inst(envCard));
    assert.equal(w.environment_instrument, r.render_scope.environment_instrument);
    assert.match(
      w.meaning,
      new RegExp(`^The environment set on ${inst(envCard)}\\b no longer sets the rendered recipe: `)
    );
    // The named next step works: repeating the edit restores the room.
    const again = E.editRecipe({
      workspace: thread(r.workspace),
      edits: [{ action: 'set_environment', room: 'cathedral' }],
    });
    assert.match(again.recipe, /cathedral/);
  }
  // A seeded environment changing hands is what move_instrument is for — no warning.
  const blend = E.startRecipe({ traditions: ['garage_rock', 'delta_blues'] });
  const moved = E.editRecipe({
    workspace: thread(blend.workspace),
    edits: [{ action: 'move_instrument', card: blend.cards.at(-1).card }],
  });
  assert.ok(!moved.render_warnings.some((x) => x.code === 'ENVIRONMENT_MOVED'));
  // A warning that stands describes the recipe returned: it names the card the
  // environment renders from at the END of the batch, with that card's values,
  // not the card an intermediate step handed it to (Jony's B, #519).
  const twice = E.editRecipe({
    workspace: thread(blend.workspace),
    edits: [
      { action: 'set_environment', room: 'cathedral' },
      { action: 'move_instrument', card: blend.cards.at(-1).card },
      { action: 'move_instrument', card: blend.cards.at(-2).card },
    ],
  });
  const last = twice.render_warnings.filter((x) => x.code === 'ENVIRONMENT_MOVED');
  const finalEnv = twice.render_scope.environment_card;
  assert.ok(last.length, 'the room set on the first card no longer renders');
  for (const w of last) {
    assert.equal(w.environment_card, finalEnv);
    const final = twice.workspace.cards.find((c) => c.id === finalEnv);
    assert.equal(w.settings.room.now, final.room);
  }
  // An OVERWRITTEN that stands on a card the environment has since left says
  // which card its `now` values come from (Jony's nit on b1750eff2).
  const folk = E.startRecipe({ traditions: ['appalachian_folk', 'delta_blues'] });
  const leftBehind = E.editRecipe({
    workspace: thread(folk.workspace),
    edits: [
      { action: 'set_environment', room: 'cathedral' },
      { action: 'set_preface', card: 'voice', preface: 'raging' },
      { action: 'move_instrument', card: folk.cards.at(-1).card },
    ],
  });
  const over = leftBehind.render_warnings.find((x) => x.code === 'ENVIRONMENT_OVERWRITTEN');
  assert.ok(over, 'fixture: the preface overwrote the room');
  assert.notEqual(over.card, leftBehind.render_scope.environment_card, 'fixture: env moved');
  assert.equal(over.environment_card, leftBehind.render_scope.environment_card);
});

await check('#671 B2-B8/C5/C7: recipe text states facts, not steers', async () => {
  const src = ['tools.js', 'schemas.js', 'engine.js']
    .map((f) => readFileSync(new URL(`./${f}`, import.meta.url), 'utf8'))
    .join('\n');
  for (const steer of [
    /never derives declarations/,
    /SCAFFOLD/,
    /reach for|ANY stylistic|EACH instrument|not just once/,
    /every word the user said/,
    /usually best omitted|Narrow it rather|which knob/,
    /Do not claim/,
    /Batch edits in one/,
  ])
    assert.doesNotMatch(src, steer);
  const { expectedSurface } = await import('./surface_contract.js');
  const said = async (task) => (await expectedSurface(task)).init.instructions;
  assert.match(await said(null), /refuses the other family \(SESSION_SCOPE\)/);
  for (const domain of ['recipe', 'lyrics'])
    assert.doesNotMatch(await said({ domain }), /SESSION_SCOPE|separate tasks/);
  // C7: the seed's `guidance` is the one intent-to-edit map, without the batch steer.
  const g = E.startRecipe({ traditions: ['bluegrass'] }).guidance;
  assert.match(g, /set_preface per instrument/);
  assert.doesNotMatch(g, /Batch/);
});

await check('set_preface after set_environment reports the environment it replaced', () => {
  // Same batch, same card: the preface cascade re-derives the room, as the app's
  // preface pick does. The ordering is documented; the response says so too.
  const s = E.startRecipe({ traditions: ['appalachian_folk'] });
  const r = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [
      { action: 'set_environment', room: 'cathedral' },
      { action: 'set_preface', card: 'voice', preface: 'raging' },
    ],
  });
  assert.notEqual(r.workspace.cards[0].room, 'cathedral', 'fixture: raging must move the room');
  const w = r.render_warnings.find((x) => x.code === 'ENVIRONMENT_OVERWRITTEN');
  assert.ok(w, 'no warning for an overwritten room');
  assert.equal(w.edit, 1);
  assert.equal(w.settings.room.was, 'cathedral');
  // The meaning names the card and the values, not "this card".
  assert.equal(w.instrument, 'voice');
  assert.match(
    w.meaning,
    new RegExp(
      `^set_preface on voice replaced the environment you set \\(room cathedral → ${w.settings.room.now}`
    )
  );
  assert.match(w.meaning, /put set_environment after set_preface/);
  // The documented order keeps both.
  const ordered = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [
      { action: 'set_preface', card: 'voice', preface: 'raging' },
      { action: 'set_environment', room: 'cathedral' },
    ],
  });
  assert.equal(ordered.workspace.cards[0].room, 'cathedral');
  assert.equal(ordered.workspace.cards[0].preface, 'raging');
  assert.ok(!ordered.render_warnings.some((x) => x.code === 'ENVIRONMENT_OVERWRITTEN'));
  // A later edit that puts the room back settles the warning: the response
  // describes the recipe it returns, not a step on the way there.
  const restored = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [
      { action: 'set_environment', room: 'cathedral' },
      { action: 'set_preface', card: 'voice', preface: 'raging' },
      { action: 'set_environment', room: 'cathedral' },
    ],
  });
  assert.match(restored.recipe, /cathedral/);
  assert.ok(!restored.render_warnings.some((x) => x.code === 'ENVIRONMENT_OVERWRITTEN'));
  // Same for a card moved away and back within one batch.
  const roundTrip = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [
      { action: 'set_environment', room: 'cathedral' },
      { action: 'move_instrument', card: s.cards.at(-1).card },
      { action: 'move_instrument', card: s.cards[0].card },
    ],
  });
  assert.match(roundTrip.recipe, /cathedral/);
  assert.ok(!roundTrip.render_warnings.some((x) => x.code === 'ENVIRONMENT_MOVED'));
  // Away and back, then a preface on it: the overwrite is real and reported;
  // the move that was undone is not (Jony's A, #519).
  const backThenPreface = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [
      { action: 'set_environment', room: 'cathedral' },
      { action: 'move_instrument', card: s.cards.at(-1).card },
      { action: 'move_instrument', card: s.cards[0].card },
      { action: 'set_preface', card: s.cards[0].card, preface: 'raging' },
    ],
  });
  assert.deepEqual(
    backThenPreface.render_warnings
      .filter((x) => x.code.startsWith('ENVIRONMENT_'))
      .map((x) => x.code),
    ['ENVIRONMENT_OVERWRITTEN']
  );
  // A set_environment after the preface is the documented order even when it
  // picks a different room from the first: the final room is the caller's own
  // (Jony's C).
  const other = s.workspace.cards[0].room;
  assert.ok(other && other !== 'cathedral' && other !== r.workspace.cards[0].room, 'fixture');
  const changedMind = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [
      { action: 'set_environment', room: 'cathedral' },
      { action: 'set_preface', card: 'voice', preface: 'raging' },
      { action: 'set_environment', room: other },
    ],
  });
  assert.equal(changedMind.workspace.cards[0].room, other);
  assert.ok(!changedMind.render_warnings.some((x) => x.code === 'ENVIRONMENT_OVERWRITTEN'));
});

await check(
  'compact renders ONE environment, from the environment card, like every format (#662)',
  () => {
    const s = E.startRecipe({ traditions: ['bluegrass'], format: 'compact' });
    const rooms = E.listOptions({ kind: 'rooms' }).items;
    const room = rooms.find((x) => x.id !== s.workspace.cards[0].room && x.name);
    const rid = room.id;
    const keep = s.workspace.cards.slice(0, 2).map((c) => c.id);
    const drop = s.workspace.cards
      .slice(2)
      .map((c) => ({ action: 'remove_instrument', card: c.id }));
    // The reproduction: a room set on the SECOND card, which is not the
    // environment card. Before #662's fix compact tier 1 printed it on that
    // card's line while ENVIRONMENT_NOT_RENDERED said it was not used.
    const r = E.editRecipe({
      workspace: thread(s.workspace),
      format: 'compact',
      edits: [...drop, { action: 'set_environment', card: keep[1], room: rid }],
    });
    assert.ok(r.render_warnings.some((x) => x.code === 'ENVIRONMENT_NOT_RENDERED'));
    assert.ok(!r.recipe.includes(room.name), 'the warning and the output must agree');
    const lines = r.recipe.split('\n');
    assert.equal(lines.length, 3, 'one line per instrument, then the environment once');
    const seedRoom = rooms.find((x) => x.id === s.workspace.cards[0].room);
    assert.equal(r.recipe.split(seedRoom.name).length - 1, 1, 'the environment is said once');
    // Control: the environment card is not cards[0]. With the first card's
    // environment cleared, compact takes the later card's, as envCardOf does.
    const cleared = E.editRecipe({
      workspace: thread(r.workspace),
      format: 'compact',
      edits: [
        {
          action: 'set_environment',
          card: keep[0],
          clear: ['room', 'tuning', 'fx', 'amp', 'mic', 'pre', 'comp', 'eq', 'medium', 'console'],
        },
      ],
    });
    assert.equal(cleared.render_scope.environment_card, keep[1]);
    assert.ok(
      cleared.recipe.includes(room.name),
      'the later card is now the environment card and its room renders'
    );
    // Every format agrees on which card the environment comes from.
    for (const format of ['rich', 'tags', 'prose', 'compact'])
      assert.equal(
        E.renderRecipe({ workspace: thread(cleared.workspace), format }).render_scope
          .environment_card,
        keep[1],
        format
      );
    // Tier 3: when even the one environment line does not fit, it is dropped
    // whole AND the requested environment word is named as absent.
    const tight = E.renderRecipe({
      workspace: thread(cleared.workspace),
      format: 'compact',
      max_chars: 120,
    });
    // The fallback is actually reached: instrument lines only, no environment.
    assert.equal(
      tight.recipe.split('\n').length,
      2,
      'tier 3: one line per instrument, nothing else'
    );
    assert.ok(!tight.recipe.includes(room.name), 'tier 3 drops the environment line whole');
    const lost = tight.render_warnings.find((x) => x.code === 'ENVIRONMENT_NOT_LITERAL');
    assert.ok(lost, 'a dropped environment line must be named in render_warnings');
    assert.ok(
      lost.items.some((it) => it.name === room.name),
      'the warning names the requested room the output lost'
    );
  }
);

await check('an environment edit that does not reach the output is not confirmed silently', () => {
  const s = E.startRecipe({ traditions: ['appalachian_folk'] });
  // On a card the recipe does not render the environment from.
  const other = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [{ action: 'set_environment', card: s.cards.at(-1).card, room: 'cathedral' }],
  });
  assert.equal(other.recipe, s.recipe, 'fixture: a non-environment card must not render');
  const nr = other.render_warnings.find((x) => x.code === 'ENVIRONMENT_NOT_RENDERED');
  assert.ok(nr, 'changed reported a room the recipe does not contain, with no warning');
  assert.equal(nr.environment_card, s.render_scope.environment_card);
  // Both cards named by instrument, as edits address them. It says the setting
  // does not set the rendered environment, and that it can still shape the
  // card's own preface word while that is auto-derived (#671, BB8 6681659990).
  assert.equal(nr.instrument, s.cards.at(-1).instrument);
  assert.equal(nr.environment_instrument, s.render_scope.environment_instrument);
  assert.equal(
    s.render_scope.environment_instrument,
    s.cards.find((c) => c.card === s.render_scope.environment_card).instrument
  );
  assert.match(
    nr.meaning,
    new RegExp(
      `^Saved on ${s.cards.at(-1).instrument}\\b.*from ${nr.environment_instrument}\\b.*does not set the rendered environment\\. While ${s.cards.at(-1).instrument}'s preface is auto-derived, it can still shape`
    )
  );
  assert.doesNotMatch(nr.meaning, /no effect/);
  // Compressed out of a long blend.
  const big = E.startRecipe({
    traditions: ['afrobeat', 'bluegrass', 'javanese_gamelan', 'zydeco', 'bossa_nova'],
  });
  const r = E.editRecipe({
    workspace: thread(big.workspace),
    format: 'compact',
    edits: [{ action: 'set_environment', room: 'cathedral', chain: { mic: 'hydrophone_piezo' } }],
  });
  assert.doesNotMatch(r.recipe, /cathedral/i, 'fixture: compact must drop the environment here');
  const nl = r.render_warnings.find((x) => x.code === 'ENVIRONMENT_NOT_LITERAL');
  assert.deepEqual(
    nl?.items.map((it) => it.id),
    ['cathedral', 'hydrophone_piezo']
  );
  // …and silent when the words are there.
  const rich = E.renderRecipe({ workspace: thread(r.workspace) });
  assert.match(rich.recipe, /cathedral/);
  assert.ok(!rich.render_warnings.some((x) => x.code === 'ENVIRONMENT_NOT_LITERAL'));
});

await check('fx: an added effect joins the list; clear empties or replaces it', () => {
  const s = E.startRecipe({ traditions: ['tamil_filmi'] });
  const r = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [
      { action: 'set_environment', chain: { fx: 'analog_delay' } },
      { action: 'set_environment', chain: { fx: 'digital_delay' } },
    ],
  });
  assert.deepEqual(r.render_scope.environment_settings.chain.fx, [
    'plate_reverb',
    'analog_delay',
    'digital_delay',
  ]);
  const replaced = E.editRecipe({
    workspace: thread(r.workspace),
    edits: [{ action: 'set_environment', clear: ['fx'], chain: { fx: 'analog_delay' } }],
  });
  assert.deepEqual(replaced.render_scope.environment_settings.chain.fx, ['analog_delay']);
  const cleared = E.editRecipe({
    workspace: thread(r.workspace),
    edits: [{ action: 'set_environment', clear: ['fx', 'room', 'tuning'] }],
  });
  const env = cleared.render_scope.environment_settings;
  assert.equal(env.room, null);
  assert.equal(env.tuning, null);
  assert.equal(env.chain.fx, undefined);
  // Clearing EVERY setting leaves the card with no environment, so the recipe
  // renders the next card's — in a seeded tradition, the same one. Said, not
  // left for the caller to discover in an unchanged recipe.
  const all = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [{ action: 'set_environment', clear: [...E.ENV_FIELDS] }],
  });
  const moved = all.render_warnings.find((x) => x.code === 'ENVIRONMENT_MOVED');
  assert.ok(moved, 'a clear that changed nothing visible came back without a warning');
  assert.equal(moved.card, s.render_scope.environment_card);
  assert.equal(moved.environment_card, all.render_scope.environment_card);
  assert.notEqual(moved.environment_card, moved.card);
});

await check('edits that would do nothing, or undo the recipe, are refused with a next step', () => {
  const s = E.startRecipe({ traditions: ['tamil_filmi'] });
  const ws = () => thread(s.workspace);
  const refuses = (edits, re) =>
    assert.throws(() => E.editRecipe({ workspace: ws(), edits }), re, JSON.stringify(edits));
  // An environment edit with nothing to set names what it takes.
  refuses([{ action: 'set_environment' }], /sets nothing: it needs room, tuning, chain or clear/);
  refuses([{ action: 'set_environment', chain: {} }], /sets nothing/);
  // An unknown id names the lookup that finds a real one, under `edits[i]`.
  refuses(
    [{ action: 'set_preface', card: s.cards[0].card, preface: 'zzzhaunting' }],
    /: edits\[0\] \(set_preface\): Unknown preface: "zzzhaunting"\. Find one with search_prefaces/
  );
  refuses(
    [{ action: 'add_tradition', tradition: 'not_a_tradition' }],
    /: edits\[0\] \(add_tradition\): Unknown tradition: "not_a_tradition"\. Find its id with search_catalog/
  );
  assert.throws(
    () => E.startRecipe({ traditions: ['not_a_tradition'] }),
    /Unknown tradition: "not_a_tradition"\. Find its id with search_catalog \{query: "<genre name>", types: \["tradition"\]\}/
  );
  // An empty search says what to try next.
  assert.match(
    E.searchCatalog({ query: 'zzqxv' }).hint,
    /^No matches for "zzqxv"\. .*list_options/
  );
  assert.match(
    E.searchPrefaces({ query: 'zzqxv' }).hint,
    /^No matches for "zzqxv"\. .*search_catalog/
  );
  assert.equal(E.searchCatalog({ query: 'banjo' }).hint, undefined);
  refuses(
    [{ action: 'add_tradition', tradition: 'tamil_filmi' }],
    /already in this recipe.*add_instrument/
  );
  refuses(
    [{ action: 'remove_tradition', tradition: 'bluegrass' }],
    /not in this recipe.*tamil_filmi/
  );
  refuses([{ action: 'remove_tradition', tradition: 'tamil_filmi' }], /no cards.*start_recipe/);
  refuses([{ action: 'move_instrument', card: 'nope' }], /No card matching "nope".*voice/);
  refuses(
    [{ action: 'move_instrument', card: 'voice', before: 'nope' }],
    /No card matching "nope"/
  );
  refuses([{ action: 'set_environment', clear: ['rooms'] }], /Cannot clear "rooms".*room, tuning/);
  assert.throws(() => E.startRecipe({ traditions: ['bluegrass', 'bluegrass'] }), /more than once/);
  // A swap that passes through an empty roster is fine.
  const swap = E.editRecipe({
    workspace: ws(),
    edits: [
      { action: 'remove_tradition', tradition: 'tamil_filmi' },
      { action: 'add_tradition', tradition: 'bluegrass' },
    ],
  });
  assert.ok(swap.recipe.startsWith('Bluegrass, '));
});

await check('the seed guidance names real steps, and a batched edit of that shape works', () => {
  // The guide once carried a worked example whose ids named a tradition and an
  // instrument that never existed. The intent-to-edit map now has one copy,
  // the seeded recipe's `guidance` (#671 C7; AGENTS.md and llms.txt point to
  // it), so this pins the steps it names and runs one batched edit of that
  // shape against the engine.
  const doc = readFileSync(new URL('../AGENTS.md', import.meta.url), 'utf8');
  const order = E.startRecipe({ traditions: ['appalachian_folk'] }).guidance;
  for (const named of [
    'set_preface',
    'search_prefaces',
    'set_variant',
    'get_instrument',
    'set_environment once for the whole recording',
  ])
    assert.ok(order.includes(named), `the seed guidance no longer says ${named}`);
  for (const example of ['murder ballad', '"bitter"', '"dreamy"', 'haunted'])
    assert.ok(!doc.includes(example), `AGENTS.md carries the recipe example ${example}`);
  assert.ok(
    E.searchCatalog({ query: 'appalachian ballad' }).items.some((x) => x.id === 'appalachian_folk')
  );
  assert.equal(E.searchPrefaces({ query: 'haunted' }).items[0].id, 'haunting');
  assert.equal(E.searchPrefaces({ query: 'submerged' }).items[0].id, 'drowning');
  const mic = E.searchCatalog({ query: 'underwater' }).items[0];
  assert.deepEqual([mic.id, mic.stage], ['hydrophone_piezo', 'mic']);
  const s = E.startRecipe({ traditions: ['appalachian_folk'] });
  const r = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [
      { action: 'set_preface', card: 'voice', preface: 'haunting' },
      { action: 'set_preface', card: 'banjo_5_string', preface: 'drowning' },
      { action: 'set_environment', chain: { mic: 'hydrophone_piezo' } },
    ],
  });
  assert.match(r.recipe, /haunting voice/);
  assert.match(r.recipe, /drowning five-string-banjo/);
  assert.match(r.recipe, /hydrophone/);
  assert.deepEqual(r.render_warnings, []);
});

await check('`changed` reports what shows: no preface noise, no empty fx on a new card', () => {
  const s = E.startRecipe({ traditions: ['garage_rock'] });
  // A non-material part on an auto-preface card rewrites the stored preface
  // cache; the displayed preface is what `changed` must follow.
  let unchangedShown = 0;
  for (const c of s.workspace.cards) {
    const inst = E.getInstrument({ id: c.instrumentId });
    for (const p of inst.parts) {
      const alt = p.variants.find((v) => !v.default && !v.borrowed);
      if (!alt) continue;
      const r = E.editRecipe({
        workspace: thread(s.workspace),
        edits: [{ action: 'set_variant', card: c.id, part: p.id, variant: alt.id }],
      });
      const before = s.cards.find((x) => x.card === c.id).preface;
      const row = r.cards.find((x) => x.card === c.id);
      if (row.preface === before) {
        unchangedShown++;
        assert.equal(row.changed?.preface, undefined, `${c.instrumentId}.${p.id}: preface noise`);
      } else if (row.preface_locked) {
        assert.equal(row.changed?.preface, row.preface);
      }
    }
  }
  assert.ok(unchangedShown > 5, 'fixture: too few edits kept their preface');
  // set_preface to a preface the card was not showing is reported.
  const p = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [{ action: 'set_preface', card: 'voice', preface: 'satirical' }],
  });
  assert.equal(p.cards.find((x) => x.instrument === 'voice').changed?.preface, 'satirical');
  // A new card is not a changed card.
  const added = E.editRecipe({
    workspace: thread(s.workspace),
    edits: [
      { action: 'add_instrument', instrument: 'theremin' },
      { action: 'add_instrument', instrument: 'banjo_5_string', tradition: 'bluegrass' },
    ],
  });
  for (const row of added.cards.slice(-2)) assert.equal(row.changed, undefined, row.instrument);
});

await check('render_recipe re-renders threaded state', () => {
  const s = E.startRecipe({ traditions: ['bluegrass'] });
  const r = E.renderRecipe({ workspace: thread(s.workspace), max_chars: 250 });
  assert.ok(r.recipe_chars <= 250 && r.recipe.length > 0);
});

await check('search_catalog resolves words → ids', () => {
  const r = E.searchCatalog({ query: 'garage rock', types: ['tradition'] });
  assert.ok(r.items.some((x) => x.id === 'garage_rock'));
});

await check('search_prefaces returns preface ids', () => {
  const r = E.searchPrefaces({ query: 'satirical' });
  assert.ok(r.items.some((x) => x.id === 'satirical'));
});

await check('search_prefaces ranks a preface first for its own id, as search_catalog does', () => {
  // It used to count substring hits, so "keening" put demotic-keening first and
  // 71 of 624 single-word ids were not the top hit for their own name. Both
  // searches now share one scorer; every id in the lexicon is checked.
  const misses = [];
  for (const p of C.PREFACE_LEXICON) {
    if (E.searchPrefaces({ query: p.id }).items[0]?.id !== p.id) misses.push(p.id);
    if (E.searchCatalog({ query: p.id, types: ['preface'] }).items[0]?.id !== p.id)
      misses.push(`catalog:${p.id}`);
  }
  assert.deepEqual(misses, []);
  assert.equal(E.searchPrefaces({ query: 'keening' }).items[0].id, 'keening');
  // An inflected mood word reaches the preface named for its root, and a note
  // outranks a token that dozens of prefaces share.
  assert.equal(E.searchPrefaces({ query: 'haunted' }).items[0].id, 'haunting');
  assert.equal(E.searchPrefaces({ query: 'eerie' }).items[0].id, 'chilling');
  assert.ok(E.searchPrefaces({ query: 'eerie' }).items[0].note);
});

await check('get_instrument exposes variant ids for set_variant', () => {
  const i = E.getInstrument({ id: 'electric_guitar_single_coil' });
  const bw = i.parts.find((p) => p.id === 'body_wood');
  assert.ok(bw && bw.variants.some((v) => v.id === 'mahogany'));
});

await check('list_options enumerates rooms', () => {
  const o = E.listOptions({ kind: 'rooms' });
  assert.ok(o.count > 0 && o.items[0].id);
});

await check('list_options says what takes its ids; chain_sections are stage names only', () => {
  assert.match(E.listOptions({ kind: 'rooms' }).accepted_by, /set_environment room/);
  const stages = E.listOptions({ kind: 'chain_sections' });
  assert.deepEqual(
    stages.items.map((x) => x.id),
    [...E.CHAIN_STAGE_IDS]
  );
  assert.match(stages.accepted_by, /search_catalog types=\["chain"\]/);
  for (const kind of ['archetypes', 'aesthetics', 'arrangements', 'instrument_families', 'axes'])
    assert.match(E.listOptions({ kind }).accepted_by, /no edit takes/, kind);
});

await check('list_traditions: family per its description, and a bounded page', () => {
  const lower = E.listTraditions({ family: 'rock' });
  assert.ok(lower.total > 0);
  assert.equal(
    E.listTraditions({ family: 'Rock' }).total,
    lower.total,
    'family is case-insensitive'
  );
  assert.equal(
    E.listTraditions({ family: 'roc' }).total,
    0,
    'family is an exact id, not a substring'
  );
  const all = E.listTraditions({ limit: Number.MAX_SAFE_INTEGER });
  assert.equal(all.count, E.LIST_TRADITIONS_MAX);
  assert.equal(all.next_offset, E.LIST_TRADITIONS_MAX);
  const last = E.listTraditions({ offset: all.total - 1 });
  assert.equal(last.count, 1);
  assert.equal(last.next_offset, undefined);
});

await check('validation: actionable errors', () => {
  assert.throws(() => E.startRecipe({ traditions: ['nope_not_real'] }), /Unknown tradition/);
  assert.throws(
    () => E.editRecipe({ edits: [{ action: 'set_preface', card: 'voice', preface: 'x' }] }),
    /needs a "workspace"/
  );
  const s = E.startRecipe({ traditions: ['garage_rock'] });
  assert.throws(
    () => E.editRecipe({ workspace: thread(s.workspace), edits: [{ action: 'bogus' }] }),
    /Unknown edit action/
  );
  assert.throws(
    () =>
      E.editRecipe({
        workspace: thread(s.workspace),
        edits: [{ action: 'set_variant', card: 'voice', part: 'nope', variant: 'x' }],
      }),
    /no part/
  );
});

// ── the cost guards on /chat ────────────────────────────────────────────────
//
// chat.js is the only surface here that spends money, and it had no tests at
// all — the audit counted 653 lines of credential-bearing, billable code with
// zero coverage. These assert the four things that stand between an open
// endpoint and a bill, and each one is a defect that was live:
//
//   * the daily cap read `cost || 0`, so an unpriced model contributed nothing
//     to the day's total and the cap silently became infinite;
//   * per-IP limits bucketed on the LEFTMOST X-Forwarded-For entry, the one
//     field a caller writes, so every limit was opt-out;
//   * nothing bounded a single turn in dollars, only in hops, while cost grows
//     with the square of the transcript;
//   * every ceiling depended on the pricing table being right.
//
// These need no API key and make no network call: they exercise the router's
// refusal paths, which is exactly where the money is decided.
{
  const { priceFor, LIMITS, costOf: cost } = await import('./gemini_agent.js');
  const { clientIp } = await import('./ratelimit.js');

  const req = (xff) => ({ headers: { 'x-forwarded-for': xff }, socket: {}, ip: '' });
  await check('clientIp ignores a spoofed leftmost X-Forwarded-For entry', () => {
    assert.equal(clientIp(req('1.2.3.4, 203.0.113.7')), '203.0.113.7');
  });
  await check('clientIp gives one bucket regardless of the spoofed prefix', () => {
    assert.equal(clientIp(req('9.9.9.9, 203.0.113.7')), clientIp(req('8.8.8.8, 203.0.113.7')));
  });
  // ~~'clientIp keeps IPv6 intact' (2001:db8::99)~~ — every limit keys on this
  // value, and an IPv6 client rotates freely through its /64, so the bucket is
  // the /64 (Jony, #519). Parsing still never splits on the colons wrongly.
  await check('clientIp buckets IPv6 by its /64', () => {
    assert.equal(clientIp(req('2001:db8::1, 2001:db8::99')), '2001:db8:0:0::/64');
    assert.equal(
      clientIp(req('2001:db8:0:0:aaaa::1')),
      clientIp(req('2001:0db8:0000:0000:ffff:ffff:ffff:ffff'))
    );
    assert.notEqual(clientIp(req('2001:db8:0:1::1')), clientIp(req('2001:db8:0:2::1')));
  });
  await check('clientIp reads an IPv4-mapped address as its IPv4 address', () => {
    assert.equal(clientIp(req('::ffff:203.0.113.7')), '203.0.113.7');
    assert.equal(clientIp(req('::FFFF:203.0.113.7')), clientIp(req('203.0.113.7')));
    // In hex or in full, too, never the shared all-zero /64 (BB8's review).
    assert.equal(clientIp(req('::ffff:cb00:7107')), '203.0.113.7');
    assert.equal(clientIp(req('0:0:0:0:0:ffff:203.0.113.7')), '203.0.113.7');
  });

  await check('an unpriced model has no price and no cost', () => {
    assert.equal(priceFor('__no_such_model__'), null);
    assert.equal(cost({ promptTokens: 1e6, candidatesTokens: 1e6 }, '__no_such_model__'), null);
  });
  await check('a turn is bounded in dollars, not only in hops', async () => {
    assert.ok(LIMITS.maxTurnUsd > 0, 'maxTurnUsd must be set');
    // ~~`maxTurnUsd < 2`, "a single turn must not be able to spend the daily
    // cap"~~ — the 2 was the daily cap's own DEFAULT, typed as a literal here,
    // so the relation it named could go false the moment either number moved
    // (doctrine 1). The owner raised the turn cap to $2.50 on 2026-09-02 and
    // it did. The relation is READ from both configs now and its consequence
    // is DISCLOSED rather than asserted away: a turn cap above the daily
    // ceiling means one admitted turn can carry the day past it, because the
    // daily check runs before a turn and never interrupts one in flight.
    const { CHAT_LIMITS: _CL, chatCeilings } = await import('./chat.js');
    const c = chatCeilings();
    assert.equal(c.turnUsd, LIMITS.maxTurnUsd);
    assert.equal(c.dailyUsd, _CL.dailyUsd);
    assert.equal(c.turnCapExceedsDay, LIMITS.maxTurnUsd > _CL.dailyUsd);
    assert.equal(
      c.dayOvershootUsd,
      0,
      'every paid request reserves against the day, including in-flight work'
    );
    // Whatever the two numbers are, the day must still be bounded by
    // SOMETHING a turn cannot exceed on its own: either the dollar cap sits
    // under the day, or the turn-count ceiling is finite. That is the
    // invariant the struck literal was reaching for, written so it survives a
    // repin of either figure.
    assert.ok(
      !c.turnCapExceedsDay || _CL.maxTurnsPerDay > 0,
      'a day with a turn cap above its dollar ceiling still needs a turn-count bound'
    );
  });
  await check(
    'the DAY has two ceilings too, and which one an ordinary day reaches is derived',
    async () => {
      // `dailyUsd` bounds the day in dollars, `maxTurnsPerDay` in requests, and
      // they are independent on purpose — the count needs no pricing table. The
      // owner moved the dollar figure $2 -> $25 on 2026-09-02 and the answer
      // INVERTED: 400 turns at the measured ~$0.01 mean is ~$4, so the count
      // became what an ordinary day reached and the dollar ceiling what never
      // fired. The count ceiling is DERIVED from the budget the same day and
      // the inversion is gone. Pinned as the arithmetic, never as the answer.
      const {
        CHAT_LIMITS: _CL,
        chatCeilings,
        MEAN_TURN_USD,
        TURNS_HEADROOM,
      } = await import('./chat.js');
      const c = chatCeilings();
      assert.equal(c.dayByTurnsUsd, _CL.maxTurnsPerDay * MEAN_TURN_USD);
      // THE COUNT CEILING IS DERIVED FROM THE BUDGET IT MUST NOT PRE-EMPT
      // (2026-09-02). Typing a second number is what let the two invert in
      // the first place, so what is pinned is the DERIVATION and the
      // separation it buys, never either figure.
      assert.equal(
        _CL.maxTurnsPerDay,
        Math.ceil((_CL.dailyUsd / MEAN_TURN_USD) * TURNS_HEADROOM),
        'the count ceiling is derived from the dollar budget and the headroom'
      );
      assert.ok(TURNS_HEADROOM > 1, 'at 1.0 the two ceilings tie and noise picks the winner');
      assert.ok(
        c.dayByTurnsUsd > c.dailyUsd,
        `an ordinary day must reach the DOLLAR budget first: ${c.dayByTurnsUsd} vs ${c.dailyUsd}`
      );
      // What this ceiling costs when the dollar arithmetic cannot be trusted —
      // the case it exists for — is REPORTED rather than left to be found, and
      // the bound on any ONE client is the rate limiter's, not this file's.
      assert.equal(c.worstCaseDayUsd, _CL.dailyUsd);
      assert.equal(c.turnsPerDay, Math.floor(_CL.dailyUsd / LIMITS.maxTurnUsd));
      assert.equal(c.perDay, 'perRequestReservation');
      assert.equal(c.perIpPerDay, _CL.perIpPerHour * 24);
      assert.ok(
        c.perIpPerDay < _CL.maxTurnsPerDay,
        'the day ceiling is a FLEET bound: one address cannot reach it alone'
      );
      assert.equal(
        c.estimatedChatDayConstraint,
        c.dayByTurnsUsd < c.dailyUsd ? 'maxTurnsPerDay' : 'dailyUsd',
        'the estimated chat constraint is distinct from shared request admission'
      );
      assert.ok(
        MEAN_TURN_USD > 0,
        'the mean the count ceiling is priced at is declared, not quoted'
      );
    }
  );
  await check('there is a daily ceiling that does not consult the pricing table', async () => {
    const { CHAT_LIMITS } = await import('./chat.js');
    assert.ok(CHAT_LIMITS.maxTurnsPerDay > 0, 'maxTurnsPerDay must be set');
  });

  // Legacy daily counters survive a restart when given a persistent path.
  // render.yaml now mounts /data/lyrics for these counters and the shared paid
  // ledger. An unconfigured local instance still reports ephemeral state.
  await check('the spend counter persists across a restart when it has a file', async () => {
    const { SpendStore } = await import('./spend_store.js');
    const fs = await import('node:fs');
    const os = await import('node:os');
    const path = await import('node:path');
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'spend-test-'));
    const file = path.join(dir, 'nested', 'spend.json');
    try {
      const first = new SpendStore(file);
      assert.equal(first.durable, true, 'a writable path must report durable');
      first.rollDay('2026-01-02');
      first.state.usd = 1.75;
      first.state.turns = 9;
      first.save();

      // A NEW instance is what a restarted process gets.
      const restarted = new SpendStore(file);
      assert.equal(restarted.state.usd, 1.75, 'spend must survive the restart');
      assert.equal(restarted.state.turns, 9, 'turn count must survive the restart');
      assert.equal(restarted.state.day, '2026-01-02', 'the day must survive the restart');

      // A UTC rollover still zeroes, which is the behaviour the cap is named for.
      restarted.rollDay('2026-01-03');
      assert.equal(restarted.state.usd, 0, 'a new UTC day starts from zero');
      assert.equal(restarted.state.turns, 0, 'a new UTC day starts from zero');
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  // The file is the ONLY input that can raise the remaining budget, so it is
  // treated as hostile: invalid counters close admission instead of refunding
  // the day. The prior zero fallback widened the cap on corrupt input.
  await check('a corrupt spend file cannot widen the cap', assertCorruptSpendFailsClosed);

  // A configured unusable path closes paid admission, without pretending that
  // an ephemeral counter satisfies the configured persistence contract.
  await check('an unusable spend path disables paid admission', async () => {
    const { SpendStore } = await import('./spend_store.js');
    let logged = '';
    const s = new SpendStore('/etc/hostname/sub/spend.json', { log: (m) => (logged = m) });
    assert.equal(s.durable, false, 'an unusable path must not report durable');
    assert.match(logged, /unavailable/, 'the failure must be logged, not silent');
    assert.equal(s.healthy, false);
    assert.throws(() => s.save(), /disabled/);
    assert.throws(() => s.rollDay('2026-01-02'), /disabled/);
  });

  // The status endpoint must not present a partial total as the day's total.
  await check('/chat/status discloses whether the cap survives a restart', () => {
    const src = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
    assert.match(
      src,
      /capDurable:\s*paidLedger\.snapshot\(\)\.durable/,
      'status must report capDurable'
    );
    assert.match(src, /countingSince/, 'status must report when the counter last zeroed');
  });

  // The page's maxlength and the server's maxMessageChars are the same bound
  // written twice, and they drift silently in the direction that hurts: raise
  // the server and the field still truncates, so the extra room is invisible
  // and nobody can tell whether the limit moved. (The other direction is merely
  // rude — the field accepts text the server then rejects with a 400.)
  //
  // The template is the source codex.html is built from, so this reads the
  // template rather than the artifact and stays honest between rebuilds.
  await check('the chat field and the server agree on the message ceiling', async () => {
    const { CHAT_LIMITS } = await import('./chat.js');
    const tpl = readFileSync(new URL('../src/index.template.html', import.meta.url), 'utf8');
    const m = tpl.match(/id="chat-input"[^>]*maxlength="(\d+)"/);
    assert.ok(m, 'the chat input must declare a maxlength');
    assert.equal(
      Number(m[1]),
      CHAT_LIMITS.maxMessageChars,
      `chat-input maxlength=${m[1]} but the server accepts ${CHAT_LIMITS.maxMessageChars}`
    );
  });

  // The blueprint names a model; the pricing table must be able to price it.
  //
  // Otherwise the fail-closed guard does its job at DEPLOY time — the chat bar
  // goes dark and the first anyone knows is a dead dock on the live page. This
  // is the same failure caught one step earlier, where a diff is still in front
  // of someone. render.yaml pins GEMINI_MODEL precisely so this check has
  // something to read.
  //
  // Scanned rather than YAML-parsed: mcp/ has no YAML dependency and this is a
  // two-line shape in a file we control. A declaration that stops matching this
  // shape reads as "not declared", which fails loudly below rather than
  // silently passing.
  await check('the model named in render.yaml is one we can price', () => {
    const blueprint = readFileSync(new URL('../render.yaml', import.meta.url), 'utf8');
    const m = blueprint.match(/-\s*key:\s*GEMINI_MODEL\s*\n\s*value:\s*['"]?([\w.-]+)['"]?/);
    assert.ok(m, 'render.yaml must declare GEMINI_MODEL so the deployed model is auditable');
    const declared = m[1];
    assert.ok(
      priceFor(declared),
      `render.yaml declares GEMINI_MODEL=${declared}, which has no price. ` +
        `/chat would refuse to serve on deploy. Add it to PRICING in gemini_agent.js, ` +
        `or declare CHAT_PRICE_INPUT_PER_1M / CHAT_PRICE_OUTPUT_PER_1M alongside it.`
    );
    // The kitchen's cook is declared beside it (round 24's smoke run): a
    // model the pricing table knows, so its bill can be costed, and never
    // silently the chat's model again.
    const k = blueprint.match(
      /-\s*key:\s*LYRIC_PROPOSER_MODEL\s*\n\s*value:\s*['"]?([\w.-]+)['"]?/
    );
    assert.ok(k, 'render.yaml must declare LYRIC_PROPOSER_MODEL so the cook is auditable');
    assert.ok(
      priceFor(k[1]),
      `render.yaml declares LYRIC_PROPOSER_MODEL=${k[1]}, which has no price`
    );
  });
}

// ── the revise state is carried, never typed (2026-08-28) ───────────────────
//
// `lyric_revise`'s state blob measured ~262KB on a real run and the agent's
// maxOutputTokens is 2,048, so a declaration exposing `state` asks the model
// to type an argument no model can type through this adapter. The workspace
// invented the treatment; these checks hold the second family to it: the
// declaration must not expose it, the adapter must recognise the tool, and
// the model-facing view of a result must not contain the blob in either the
// two-block (presentation + verdict) or one-block shape.
{
  const { toGeminiDeclarations } = await import('./gemini_tools.js');
  const fixtureTools = [
    {
      name: 'lyric_revise',
      description: 'revise',
      inputSchema: {
        type: 'object',
        properties: {
          seed: { type: 'integer' },
          draft: { type: 'array', items: { type: 'string' } },
          state: { type: 'string' },
          answer: { type: 'string' },
        },
        required: ['seed', 'draft'],
      },
    },
    {
      name: 'edit_recipe',
      description: 'edit',
      inputSchema: {
        type: 'object',
        properties: { workspace: {}, edits: { type: 'array', items: { type: 'string' } } },
        required: ['workspace', 'edits'],
      },
    },
  ];
  const derived = toGeminiDeclarations(fixtureTools);
  await check('the state-taking tool is recognised for carriage, by derivation not by list', () => {
    assert.deepEqual(derived.stateTools, ['lyric_revise']);
    assert.deepEqual(derived.workspaceTools, ['edit_recipe']);
  });
  const revise = derived.declarations.find((d) => d.name === 'lyric_revise');
  await check('the revise declaration exposes no `state` and keeps every other parameter', () => {
    assert.ok(!revise.parameters.properties.state, 'state must be stripped');
    assert.ok(revise.parameters.properties.answer, 'answer must survive');
    assert.ok(revise.parameters.properties.seed, 'seed must survive');
    assert.ok(revise.parameters.properties.draft, 'draft must survive');
    assert.ok(
      revise.description.includes('carried for you automatically'),
      'the description must say the state is carried, or a model that read the MCP ' +
        'instructions will call the declaration malformed'
    );
  });

  const { _agentInternals } = await import('./gemini_agent.js');
  await check('a two-block verdict reaches the model without the blob', () => {
    const fr = _agentInternals.toFunctionResponse('lyric_revise', 'id1', {
      content: [
        {
          type: 'text',
          text: '[AWAITING PROPOSAL — seed 7 — 0 answer(s) on record — NO SONG YET]\n\nQ',
        },
        {
          type: 'text',
          text: JSON.stringify({
            exit_code: 4,
            status: 'awaiting_proposal',
            state: 'x'.repeat(64),
          }),
        },
      ],
    });
    assert.ok(fr.response.presentation.includes('AWAITING PROPOSAL'), 'the question must survive');
    assert.equal(fr.response.verdict.exit_code, 4, 'the verdict must survive');
    assert.ok(!('state' in fr.response.verdict), 'the blob must not reach the model');
  });
  await check('a one-block payload reaches the model without state or workspace', () => {
    const fr = _agentInternals.toFunctionResponse('lyric_revise', 'id2', {
      content: [
        {
          type: 'text',
          text: JSON.stringify({ exit_code: 2, state: 'blob', workspace: { a: 1 } }),
        },
      ],
    });
    assert.equal(fr.response.exit_code, 2);
    assert.ok(!('state' in fr.response) && !('workspace' in fr.response));
  });

  // ── M-158: the suspended-run reminder ────────────────────────────────────
  // The battery's first model-level finding: the model posted the loop's
  // answer into the CHAT and stalled five turns with the question unanswered
  // in the only channel that reaches the harness. The reminder must exist
  // exactly while a suspended run is carried — both directions pinned, plus
  // the structural half: the request's systemInstruction has ONE builder.
  const { suspendedSeed, buildSystemInstruction, carryState } = _agentInternals;

  // ── M-189: the CLI's globals and the missing fields reach the tools ─────
  {
    const { LYRIC_TOOL_SCHEMAS: S, _argvInternals: AV } = await import('./lyric_tools.js');
    const LB = await import('./lexicon_basis.js');
    await check(
      'a draft line is bounded in code points, as the schema and the harness count',
      () => {
        const emoji = '\u{1F3B5}';
        // The one line limit is 512 code points (issue #851; it was 200).
        AV.checkLines([emoji.repeat(512)]); // 1,024 UTF-16 units, 512 code points
        assert.equal(S.lyric_grade.draft.safeParse([emoji.repeat(512)]).success, true);
        assert.throws(() => AV.checkLines([emoji.repeat(513)]), /line over 512 chars/);
        assert.throws(() => AV.checkLines(['x'.repeat(513)]), /line over 512 chars/);
        // ONE limit, for reading and for writing: every tool that takes
        // lines takes the same longest line, in a draft and in an answer.
        const long = 'x'.repeat(512);
        for (const [tool, field] of [
          ['lyric_grade', 'draft'],
          ['lyric_check', 'lines'],
          ['lyric_recover', 'lines'],
          ['lyric_verify', 'before'],
          ['lyric_verify', 'after'],
          ['lyric_revise', 'draft'],
        ]) {
          assert.equal(S[tool][field].safeParse([long]).success, true, `${tool}.${field} 512`);
          assert.equal(
            S[tool][field].safeParse([long + 'x']).success,
            false,
            `${tool}.${field} 513`
          );
        }
        assert.equal(
          S.lyric_revise.answers.safeParse([{ line: 1, text: long }]).success,
          true,
          'an answered line of 512'
        );
        assert.equal(
          S.lyric_revise.answers.safeParse([{ line: 1, text: long + 'x' }]).success,
          false,
          'an answered line of 513'
        );
      }
    );
    await check(
      'every grading tool can declare --voices and --fallback; screen takes a relation; verify takes structures',
      () => {
        for (const t of ['lyric_grade', 'lyric_revise', 'lyric_verify', 'lyric_check']) {
          assert.ok('voices' in S[t] && 'fallback' in S[t], `${t} lacks voices/fallback`);
        }
        assert.ok(
          'relation' in S.lyric_screen && 'fallback' in S.lyric_screen,
          "screen asks the grade's question"
        );
        assert.ok(
          'structures' in S.lyric_verify,
          'verify is checked under the mandate lyric_check grades under'
        );
        for (const t of ['lyric_plan', 'lyric_grade', 'lyric_revise']) {
          assert.ok('narrative' in S[t], `${t} lacks narrative`);
        }
        assert.ok(
          !('voices' in S.lyric_plan) && !('voices' in S.lyric_sweep),
          'a verb that reads no draft takes no voices'
        );
      }
    );
    await check('the globals stand AHEAD of the verb and only when declared', () => {
      // The supplement is resolved first and always spelled (lexicon_basis.js):
      // new work reads the default version, `none` emits nothing.
      const { LEXICON_MANIFEST } = LB;
      const d = LEXICON_MANIFEST.versions.find((v) => v.id === LEXICON_MANIFEST.default);
      const SUP = [`--lexicon-supplement=${d.id}`, `--lexicon-supplement-sha256=${d.sha256}`];
      const none = { lexicon_supplement: 'none' };
      assert.deepEqual(AV.globalsFor({}), SUP);
      assert.deepEqual(AV.globalsFor({ ...none }), []);
      assert.deepEqual(AV.globalsFor({ ...none, voices: false, fallback: undefined }), []);
      assert.deepEqual(AV.globalsFor({ ...none, voices: true }), ['--voices']);
      assert.deepEqual(AV.globalsFor({ ...none, fallback: 'low' }), ['--fallback=low']);
      assert.deepEqual(AV.globalsFor({ voices: true, fallback: 'high' }), [
        ...SUP,
        '--voices',
        '--fallback=high',
      ]);
      assert.deepEqual(
        AV.globalsFor({ ...none, fallback: 'bogus' }),
        [],
        'an undeclared value is not passed through'
      );
    });
    await check('melody declaration reaches plan, grade and finish argv unchanged', () => {
      const melody = JSON.stringify({
        meter: { beats: 4, unit: 4, groups: [2, 2] },
        bars: 2,
        subdivision: 1,
        notes: [{ pitch_hz: 432.5, ticks: 8 }],
      });
      assert.ok(AV.planArgs({ seed: 3, melody }).includes(`--melody=${melody}`));
    });
    // ~~The form is always sent (2026-10-27, D7). The connector's default is
    // `open`, and so is the raw CLI's since #724.~~ REPINNED 2026-12-07: a
    // call that names no form sends none, and the planner draws a catalog
    // shape by the seed (owner's ruling, "Yes if one is not named pick with
    // a seed"); a named form is still sent as named.
    await check('planArgs carries --narrative= exactly as it carries --title=', () => {
      assert.deepEqual(AV.planArgs({ seed: 7 }), ['--seed=7']);
      assert.deepEqual(AV.planArgs({ seed: 7, form: 'verse-chorus' }), [
        '--seed=7',
        '--form=verse-chorus',
      ]);
      assert.deepEqual(AV.planArgs({ seed: 7, narrative: 'off' }), ['--seed=7', '--narrative=off']);
      assert.deepEqual(
        AV.planArgs({ seed: 7, narrative: '' }),
        ['--seed=7'],
        'an empty string emits no bare flag'
      );
      assert.deepEqual(
        AV.planArgs({ seed: 7, title: TITLES[0], narrative: 'ESTABLISH,TURN/BUT' }),
        ['--seed=7', `--title=${TITLES[0]}`, '--narrative=ESTABLISH,TURN/BUT']
      );
    });
  }

  // ── M-195: the pasted-song door on the connector ─────────────────────────
  {
    const { LYRIC_TOOL_SCHEMAS: S } = await import('./lyric_tools.js');
    const { _agentInternals: AI } = await import('./gemini_agent.js');
    await check(
      'lyric_recover exists; lyric_check and lyric_revise take a blueprint; lyric_revise no longer requires a seed',
      () => {
        assert.ok(
          'lyric_recover' in S && 'lines' in S.lyric_recover && 'placements' in S.lyric_recover
        );
        assert.ok('blueprint' in S.lyric_check && 'subdivision' in S.lyric_check);
        assert.ok(
          'blueprint' in S.lyric_revise && 'groups' in S.lyric_revise && 'scheme' in S.lyric_revise
        );
        assert.ok(S.lyric_revise.seed.isOptional(), 'seed is optional on lyric_revise');
        assert.ok(!S.lyric_grade.seed.isOptional(), 'and still required on lyric_grade');
      }
    );
    // The recover report's prose extractors are gone: lyric_recover reads its
    // sung lines, mandate and refusals (each with its reason) off the verb's
    // authenticated record. The live recover checks in the lyric family and
    // mcp/test_high_report.mjs drive the real verb.
    await check(
      'a recovered mandate fits the check/revise ceiling (M-195, repinned 2026-09-02)',
      () => {
        // MEASURED at the default four places: 10,009 chars over 32 lines
        // (songs/matinee.txt), 5,299 over 25, 4,132 over 19 — every one
        // refused by the old 400-char ceiling, so recover -> check -> revise
        // could not chain. The ceiling is sized to the door now.
        // 670 groups is the MEASURED count over 32 lines; the measured string
        // (10,009 chars) mixes bare and placed members, so both a synthetic
        // cover of that many groups and a literal 10k-char mandate must pass.
        const long = Array.from(
          { length: 670 },
          (_, i) => `${1 + (i % 32)}.endword,${1 + ((i * 7) % 32)}`
        ).join(';');
        const measured = '1,2;'.repeat(2503); // 10,012 chars, the measured length
        assert.equal(
          long.split(';').length,
          670,
          'the synthetic cover has the MEASURED group count'
        );
        assert.ok(S.lyric_check.groups.safeParse(long).success, 'lyric_check takes it');
        assert.ok(S.lyric_revise.groups.safeParse(long).success, 'lyric_revise takes it');
        assert.ok(S.lyric_check.groups.safeParse(measured).success, 'and a 10k-char mandate');
        assert.ok(
          !S.lyric_check.groups.safeParse('x'.repeat(70_000)).success,
          'and a runaway is still refused, never clamped'
        );
      }
    );
    await check("a pasted song's run is carried on its MANDATE, a planned one on its seed", () => {
      const surface = { stateTools: new Set(['lyric_revise']) };
      const seeded = { seed: 7 };
      const pasted = { groups: '1,3;2,4', returns: '5,13' };
      assert.equal(AI.stateKey(seeded), 'seed:7');
      assert.ok(AI.stateKey(pasted).startsWith('mandate:'));
      assert.equal(
        AI.stateKey({ draft: ['x'] }),
        null,
        'no seed and no mandate: nothing to key on'
      );
      const s1 = AI.carryState(
        null,
        'lyric_revise',
        pasted,
        { exit_code: 4, state: 'S1' },
        surface
      );
      assert.equal(s1.key, AI.stateKey(pasted));
      assert.equal(s1.seed, null);
      assert.equal(
        AI.carryState(
          s1,
          'lyric_revise',
          { ...pasted, returns: '6,14' },
          { exit_code: 3, state: 'S2' },
          surface
        ),
        s1,
        'a stop on a DIFFERENT mandate does not clear this run'
      );
      {
        // M-232: exit 3 PARKS the run instead of dropping it.
        const parked = AI.carryState(
          s1,
          'lyric_revise',
          pasted,
          { exit_code: 3, state: 'S2' },
          surface
        );
        assert.equal(parked.parked, true, 'exit 3 on this mandate parks the run');
        assert.equal(parked.key, s1.key);
        assert.equal(parked.seed, null);
        assert.equal('state' in parked, false, 'a parked record carries no state');
      }
      assert.equal(
        AI.carriedKey({ seed: 7, state: 'x' }),
        'seed:7',
        'a pre-M-195 record reads as its seed'
      );
      assert.equal(
        AI.suspendedSeed({
          key: AI.stateKey(pasted),
          seed: null,
          state: encodeState({ pending: { kind: 'propose' } }),
        }),
        'the declared mandate'
      );
    });
  }

  // ── M-186: the verdict carries what the report says, not only the code ──
  {
    const { _verdictInternals: VI } = await import('./lyric_tools.js');
    const { _agentInternals: AGI } = await import('./gemini_agent.js');
    // M-186's status label, three words rather than two (2026-09-02): a
    // whole-only exit 3 used to read `stopped_with_open_lines` with
    // `loop_unresolved` 0 — a cause the verdict itself contradicted.
    await check(
      'draft_text splits the same way in the tool and in the connector (M-234)',
      async () => {
        const { splitDraftText } = await import('./gemini_agent.js');
        const t = `[VERSE — 2 lines]\n ${LINES[16]} \n\n${LINES[17]}\n[CHORUS]\nc\r\n`;
        assert.deepEqual(VI.draftFromText(t), [LINES[16], LINES[17], 'c']);
        assert.deepEqual(
          splitDraftText(t),
          VI.draftFromText(t),
          'one split, two spellings, byte-equal'
        );
        const bat = readFileSync(new URL('../scripts/flash_battery.mjs', import.meta.url), 'utf8');
        assert.ok(
          /turnRetries < 4 && retries < RETRY_ROUND_CAP/.test(bat),
          "the retry budget is a turn's, under a round cap"
        );
      }
    );
    // ── M-235: THE PROPOSAL RECORD ──────────────────────────────────────
    // Round 21 folded 190 answers over three loops and the rows could not say
    // which line any of them answered or whether verify took it. The verdict
    // originally was inferred from the next question. A batched answer may
    // still be unvisited, so only its actual outcome now supplies a verdict.
    // REPINNED 2026-10-02 (LOOP_REDESIGN.md §2.2 option B, owner's ruling):
    // ~~stays unknown~~ — an answer on record with no outcome is now `pending`
    // (source `waiting`), and the fold reads the RETURNED state's journal, so
    // each synthetic state below carries the `answered` row the harness
    // writes. The invariant is unchanged: no next question, attempt budget or
    // stop ever manufactures `accepted` or `rejected`.
    await check(
      'a folded answer without an outcome is pending, never guessed, despite the next question or attempt budget',
      () => {
        const ans3 = {
          answered: { propose: [{ line: 3, attempt: 0, round: 1, text: LINES[0] }] },
        };
        const prompt2 =
          "REVISE ONE LINE — L3 of a 20-line draft.\n\nATTEMPT\n  This is ATTEMPT 2 of this line's retry budget.\n  The PREVIOUS attempt was REJECTED. The grader's reasons, verbatim:\n    - L3 took the modal candidate '" +
          WORD +
          "'\n    - L3 wants six beats, got 7\n  Do not send back something the same reason would reject again.\n\nTHE LINE TO REVISE\n  L3: x\n";
        const prev = JSON.stringify({
          pending: {
            kind: 'propose',
            record: { line: 3, attempt: 0, round: 1 },
            answer: LINES[0],
          },
        });
        // A next-question prompt is not this answer's verification record.
        const rejected = VI.foldedOf(
          prev,
          {
            ...ans3,
            pending: {
              kind: 'propose',
              record: { line: 3, attempt: 1, round: 1 },
              prompt: prompt2,
            },
          },
          3
        );
        assert.equal(rejected.verdict, 'pending'); // was 'unknown' before 2026-10-02
        assert.equal(rejected.line, 3);
        assert.equal(rejected.attempt, 0);
        assert.equal(rejected.answer, LINES[0]);
        assert.deepEqual(rejected.waiting_on, [3]);
        assert.equal(rejected.source, 'waiting'); // was 'unverified' before 2026-10-02
        // Moving to another question while attempts remain proves no outcome.
        const accepted = VI.foldedOf(
          prev,
          {
            ...ans3,
            pending: { kind: 'propose', record: { line: 7, attempt: 0, round: 1 }, prompt: '' },
          },
          3
        );
        assert.equal(accepted.verdict, 'pending'); // was 'unknown'
        assert.deepEqual(accepted.reasons, ['pending: waiting on L7, the question asked now']);
        // Nor can a stop or a larger admitted budget manufacture acceptance.
        for (const budget of [0, 1, 2, 3, 4, 5, 6]) {
          const unvisited = VI.foldedOf(prev, { ...ans3, pending: null }, budget);
          assert.equal(unvisited.verdict, 'pending'); // was 'unknown'
          assert.equal(unvisited.source, 'waiting'); // was 'unverified'
        }
        // The budget's LAST attempt cannot be told from the state: UNKNOWN, never guessed.
        const last = JSON.stringify({
          pending: { kind: 'propose', record: { line: 3, attempt: 2, round: 1 }, answer: 'z' },
        });
        assert.equal(
          VI.foldedOf(
            last,
            {
              answered: { propose: [{ line: 3, attempt: 2, round: 1, text: 'z' }] },
              pending: { kind: 'propose', record: { line: 9, attempt: 0, round: 1 } },
            },
            3
          ).verdict,
          'pending' // was 'unknown'
        );
        // A tier-2 group answer is UNKNOWN (its verify path is not the tier-1 re-ask).
        const grp = JSON.stringify({
          pending: {
            kind: 'propose_group',
            record: { members: [3, 7], round: 2 },
            answer: 'L3: a\nL7: b',
          },
        });
        const g = VI.foldedOf(
          grp,
          {
            answered: { propose_group: [{ members: [3, 7], round: 2, new: ['a', 'b'] }] },
            pending: null,
          },
          3
        );
        assert.equal(g.kind, 'propose_group');
        assert.deepEqual(g.members, [3, 7]);
        assert.equal(g.verdict, 'pending'); // was 'unknown'
        // No answer folded (a fresh call, or an unanswered re-ask): no record.
        assert.equal(
          VI.foldedOf(
            JSON.stringify({
              pending: { kind: 'propose', record: { line: 3, attempt: 0, round: 1 }, answer: null },
            }),
            { pending: null },
            3
          ),
          null
        );
        assert.equal(VI.foldedOf(undefined, { pending: null }, 3), null);
        assert.equal(VI.foldedOf('not json', { pending: null }, 3), null);
        // The open question and the draft fingerprint.
        assert.deepEqual(
          VI.askedOf({ kind: 'propose', record: { line: 3, attempt: 1, round: 2 } }),
          {
            kind: 'propose',
            line: 3,
            attempt: 1,
            round: 2,
          }
        );
        assert.equal(VI.askedOf(null), null);
        assert.equal(VI.draftFp(['a', 'b']).length, 10);
        assert.notEqual(VI.draftFp(['a', 'b']), VI.draftFp(['a', 'c']));
        assert.equal(VI.draftFp('not an array'), null);
      }
    );
    // ── M-237: THE RUN RECORD, KEPT BY THE TOOL ──────────────────────────
    await check(
      'the run store requires an opaque capability and forgets by TTL and cap',
      async () => {
        const { RunStore, newRunId, runKeyOf, declarationsOf } = await import('./run_store.js');
        let t = 0;
        const st = new RunStore({ ttlMs: 1000, cap: 2, now: () => t });
        st.put('seed:1', {
          seed: 1,
          status: 'suspended',
          state: '{}',
          run_id: newRunId('seed:1', () => 'aaaa'),
        });
        st.put('seed:2', {
          seed: 2,
          status: 'parked',
          draft: ['a', 'b'],
          open: ['L1'],
          run_id: 'seed:2#bbbb',
        });
        assert.equal(st.get('seed:1'), null, 'a musical seed cannot retrieve private state');
        assert.equal(st.get('run_aaaa').run_id, 'run_aaaa');
        assert.equal(st.byId('seed:2#bbbb').seed, 2);
        st.put('seed:3', { seed: 3, status: 'suspended', state: '{}', run_id: 'seed:3#cccc' });
        assert.equal(st.size(), 2, 'the cap evicts the least recently used');
        // `get` touched seed:1, then `byId` touched seed:2 — so seed:1 is the
        // coldest when seed:3 arrives.
        assert.equal(st.get('run_aaaa'), null, 'the first capability was the coldest');
        assert.equal(st.get('seed:2#bbbb').seed, 2, 'the last touched record survives');
        t = 2000;
        assert.equal(st.size(), 0, 'the TTL forgets an idle run');
        // THE TEXT BUDGET (#851). The cache keeps a fixed amount of lyric
        // text, and a long draft takes more of it.
        const { RUN_CAP, RUN_TEXT_BUDGET, runTextUnits } = await import('./run_store.js');
        const { ADMISSION_MAX_LINES, ADMISSION_MAX_LINE_CHARS, REQUEST_BUDGET_LINE_CHARS } =
          await import('./meter_admission.js');
        assert.equal(
          RUN_TEXT_BUDGET,
          RUN_CAP * 2 * ADMISSION_MAX_LINES * REQUEST_BUDGET_LINE_CHARS,
          'the budget is what the cache held before the line limit rose'
        );
        const song = (chars) => Array(ADMISSION_MAX_LINES).fill('\u0100'.repeat(chars));
        const filled = (chars, n, store = new RunStore()) => {
          for (let i = 0; i < n; i++)
            store.put(`k${i}`, { draft: song(chars), replay_draft: song(chars), run_id: `r${i}` });
          return store;
        };
        assert.equal(
          runTextUnits({ draft: ['ab', 'c'], replay_draft: ['\u0100'], state: 'xxxx' }),
          4,
          'both drafts are counted in UTF-16 units, and nothing else is'
        );
        const before = filled(REQUEST_BUDGET_LINE_CHARS, RUN_CAP);
        assert.equal(before.size(), RUN_CAP, 'every record that fitted before still fits');
        assert.equal(before.text(), RUN_TEXT_BUDGET, 'and that load is the budget exactly');
        before.put('one more', { draft: ['x'], replay_draft: ['x'], run_id: 'small' });
        assert.equal(before.size(), RUN_CAP);
        assert.equal(before.get('r0'), null, 'the count cap still evicts the coldest');
        const long = filled(ADMISSION_MAX_LINE_CHARS, RUN_CAP);
        const fit = Math.floor(
          RUN_TEXT_BUDGET / (2 * ADMISSION_MAX_LINES * ADMISSION_MAX_LINE_CHARS)
        );
        assert.equal(fit, 25);
        assert.equal(long.size(), fit, 'the longest drafts take more of the same room');
        assert.ok(long.text() <= RUN_TEXT_BUDGET);
        assert.equal(long.get(`r${RUN_CAP - fit - 1}`), null, 'coldest first');
        assert.equal(long.get(`r${RUN_CAP - fit}`).run_id, `r${RUN_CAP - fit}`);
        assert.equal(long.get(`r${RUN_CAP - 1}`).run_id, `r${RUN_CAP - 1}`, 'the newest is kept');
        // A locked run is exempt, as it is from the count cap, and the next
        // coldest goes instead.
        const tight = new RunStore({ textBudget: 10 });
        tight.put('a', { draft: ['12345'], run_id: 'a' });
        const release = tight.acquire('a');
        tight.put('b', { draft: ['12345'], run_id: 'b' });
        tight.put('c', { draft: ['12345'], run_id: 'c' });
        assert.deepEqual(
          [...tight.map.keys()],
          ['a', 'c'],
          'the locked record outlives a colder turn'
        );
        release();
        tight.put('d', { draft: ['12345'], run_id: 'd' });
        assert.deepEqual([...tight.map.keys()], ['c', 'd']);
        // A record measured once is measured again when its draft is replaced.
        const again = new RunStore({ textBudget: 10 });
        again.put('a', { draft: ['12345'], run_id: 'a' });
        again.put('a', { draft: ['1234567890'], run_id: 'a' });
        assert.equal(again.text(), 10);
        again.put('b', { draft: ['1'], run_id: 'b' });
        assert.deepEqual([...again.map.keys()], ['b']);
        assert.equal(runKeyOf({ seed: 7 }), 'seed:7');
        assert.equal(runKeyOf({ scheme: 'ABAB' }), 'mandate:["ABAB",null,null,null,null]');
        assert.equal(runKeyOf({}), null);
        assert.deepEqual(
          declarationsOf({
            seed: 1,
            draft: ['x'],
            draft_text: 'x',
            answer: 'y',
            state: '{}',
            run_id: 'r',
            new_run: true,
            lines: 20,
          }),
          // REPINNED 2026-12-08: a run that names no shape records none
          // (run_store.js declarationsOf); ~~`form: 'open'`~~ made every
          // continuation re-plan the built-in shape instead of the drawn one.
          { seed: 1, lines: 20, voices: false, writer: 'interview' }
        );
      }
    );
    await check(
      "the tool's own refusals on a parked run, and a moved declaration refused by name (M-237)",
      async () => {
        const { runRefusal, movedDeclarations, movedRefusal } = await import('./run_store.js');
        const rec = {
          seed: 2,
          status: 'parked',
          revision: 1,
          draft: ['a', 'b'],
          open: ['L1'],
          run_id: 'seed:2#bbbb',
          decl: { seed: 2, run_revision: 1, lines: 20 },
        };
        assert.ok(
          /PARKED.*sends `answer`\/`state`/.test(
            runRefusal(rec, { seed: 2, run_revision: 1, answer: 'x' })
          )
        );
        assert.ok(/omits the draft/.test(runRefusal(rec, { seed: 2, run_revision: 1 })));
        assert.ok(
          /SAME draft/.test(runRefusal(rec, { seed: 2, run_revision: 1, draft: ['a', 'b'] }))
        );
        assert.ok(
          /new_run: true/.test(runRefusal(rec, { seed: 2, run_revision: 1, draft: ['a', 'b'] })),
          'every refusal names the way out'
        );
        assert.equal(
          runRefusal(rec, { seed: 2, run_revision: 1, draft: ['a', 'c'] }),
          null,
          'a rewritten draft goes through'
        );
        assert.equal(
          runRefusal(
            { ...rec, status: 'suspended', state: '{}' },
            { seed: 2, run_revision: 1, answer: 'x' }
          ),
          null,
          'a suspended run refuses nothing here — the carry handles it'
        );
        assert.equal(runRefusal(null, { seed: 2, answer: 'x' }), null);
        assert.deepEqual(movedDeclarations({ seed: 2, lines: 20 }, { seed: 2, lines: 22 }), [
          { field: 'lines', run: 20, call: 22 },
        ]);
        assert.deepEqual(
          movedDeclarations({ seed: 2, lines: 20 }, { seed: 2 }),
          [],
          'an omitted declaration is not a moved one — it is carried'
        );
        const why = movedRefusal(rec, [{ field: 'lines', run: 20, call: 22 }]);
        assert.ok(/the run says 20, this call says 22/.test(why) && /new_run: true/.test(why));
      }
    );
    await check(
      'the run fields ride loopFields, chat.js tools[] and the tool source (M-237)',
      async () => {
        const { _agentInternals: AI } = await import('./gemini_agent.js');
        const st = AI.loopFields({
          run_id: 'seed:1#aaaa',
          run_state_carried: true,
          run_draft_carried: false,
          run_decl_carried: true,
        });
        assert.equal(st.run_id, 'seed:1#aaaa');
        assert.equal(st.run_state_carried, true);
        assert.equal(st.run_draft_carried, false);
        assert.equal(st.run_decl_carried, true);
        assert.equal(AI.loopFields(null).run_id, null);
        const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
        for (const f of ['run_id', 'run_state_carried', 'run_draft_carried', 'run_decl_carried'])
          assert.ok(
            new RegExp(`^\\s+${f}: c\\.${f} \\?\\? (null|false),`, 'm').test(chat),
            `chat.js tools[] carries ${f}`
          );
        const src = readFileSync(new URL('./lyric_tools.js', import.meta.url), 'utf8');
        assert.ok(
          // The run ledger's mark joins the call (#519 C1): still the first
          // thing judged, before anything is carried.
          /const runWander = runRefusal\(runRec, a, ledgerMark\);/.test(src),
          "the tool's refusals run before anything is carried"
        );
        assert.ok(
          /if \(moved\.length\) throw refuse\(movedRefusal\(runRec, moved\)\);/.test(src),
          'a moved declaration is refused, not replaced'
        );
        assert.ok(
          /status: r\.code === 2 \? 'uncertified' : 'parked',/.test(src) &&
            // ~~RUNS.del(runRec.run_id)~~: exit 0 forgets the record and the
            // run ledger remembers that it finished (#519 C1).
            /RUNS\.finish\(runRec \|\| ledgerMark \? runId : null, inputWires/.test(src),
          'exit 2 stays uncertified, exit 3 parks the record, and exit 0 forgets it'
        );
        assert.ok(
          !/openRunNote/.test(src),
          'planning cannot reveal another caller’s run from a public seed'
        );
      }
    );
    // ── M-236: THE BATCH DOOR ON THE ROW, AND THE VERDICT OFF THE RECORD ──
    await check(
      'a batch question and its folded answers ride the row, one record per member, judged off `outcomes` (M-236)',
      () => {
        const pend = {
          kind: 'propose_batch',
          record: {
            records: [
              { line: 2, attempt: 0, round: 1 },
              { line: 4, attempt: 0, round: 1 },
            ],
            round: 1,
          },
          prompt: 'REVISE 2 LINES AT ONCE',
        };
        assert.deepEqual(VI.askedOf(pend), {
          kind: 'propose_batch',
          lines: [2, 4],
          attempt: 0,
          round: 1,
        });
        const st = {
          pending: null,
          outcomes: [
            {
              line: 2,
              attempt: 0,
              round: 1,
              accepted: false,
              reasons: ['L2 took the modal candidate'],
            },
            { line: 4, attempt: 0, round: 1, accepted: true, reasons: [] },
          ],
          answered: {
            propose: [
              { line: 2, attempt: 0, round: 1, text: 'two' },
              { line: 4, attempt: 0, round: 1, text: 'four' },
            ],
          },
        };
        const folded = VI.foldedOf(
          JSON.stringify({ pending: { ...pend, answer: 'L2: two\nL4: four' } }),
          st,
          1
        );
        assert.ok(Array.isArray(folded) && folded.length === 2, 'one record per member');
        assert.equal(folded[0].line, 2);
        assert.equal(folded[0].answer, 'two', "the member's own row, off the replay file");
        assert.equal(folded[0].verdict, 'rejected');
        assert.equal(folded[0].source, 'outcome');
        assert.deepEqual(folded[0].reasons, ['L2 took the modal candidate']);
        assert.equal(folded[1].verdict, 'accepted');
        const partial = { ...st, outcomes: st.outcomes.slice(0, 1) };
        for (const budget of [1, 2, 3, 4, 5, 6]) {
          const waiting = VI.foldedOf(
            JSON.stringify({ pending: { ...pend, answer: 'L2: two\nL4: four' } }),
            partial,
            budget
          );
          assert.equal(waiting[0].verdict, 'rejected');
          assert.equal(waiting[0].source, 'outcome');
          // REPINNED 2026-10-02 (option B): ~~'unknown' / 'unverified', no reasons~~
          assert.equal(waiting[1].verdict, 'pending');
          assert.equal(waiting[1].source, 'waiting');
          assert.deepEqual(waiting[1].reasons, [
            'pending: the run stopped before reaching it; continue with no answer',
          ]);
        }
        // The record wins over the derivation on a single question too: the
        // budget's last attempt is no longer unknown when the harness wrote it.
        const last = JSON.stringify({
          pending: { kind: 'propose', record: { line: 3, attempt: 0, round: 1 }, answer: 'z' },
        });
        const one = VI.foldedOf(
          last,
          {
            pending: null,
            outcomes: [
              { line: 3, attempt: 0, round: 1, accepted: false, reasons: ['nothing was fixed'] },
            ],
          },
          1
        );
        assert.equal(one.verdict, 'rejected');
        assert.equal(one.source, 'outcome');
        assert.equal(
          VI.foldedOf(
            last,
            {
              answered: { propose: [{ line: 3, attempt: 0, round: 1, text: 'z' }] },
              pending: null,
            },
            1
          ).verdict,
          'pending',
          'without the record, the last attempt of a budget of one is pending (~~unknown~~ until 2026-10-02), never guessed, as M-235 pinned'
        );
        assert.equal(VI.outcomeAt({ outcomes: [] }, 3, 0, 1), null);
      }
    );
    // ── M-253: THE GROUP VERDICT, OFF ITS OWN RECORD ─────────────────────
    await check(
      'a tier-2 group answer folds off `group_outcomes` — verdict, reasons, source — and stays unknown without it (M-253)',
      () => {
        const pend = {
          kind: 'propose_group',
          record: { members: [3, 7, 9], round: 2 },
          answer: 'L3: a\nL7: b\nL9: c',
        };
        // The [3,7] row predates this call, so it is in the state the call
        // was handed too; the fold publishes what THIS call wrote (2026-10-02).
        const earlier = { members: [3, 7], round: 2, accepted: true, reasons: [] };
        const st = {
          pending: null,
          group_outcomes: [
            earlier,
            {
              members: [3, 7, 9],
              round: 2,
              accepted: false,
              reasons: ['nothing was fixed'],
              text: 'L3: a\nL7: b\nL9: c',
            },
          ],
        };
        const g = VI.foldedOf(JSON.stringify({ pending: pend, group_outcomes: [earlier] }), st, 1);
        assert.equal(g.kind, 'propose_group');
        assert.deepEqual(g.members, [3, 7, 9]);
        assert.equal(g.verdict, 'rejected', 'the record wins');
        assert.equal(g.source, 'outcome');
        assert.deepEqual(g.reasons, ['nothing was fixed']);
        // The exact members AND the round: a row for [3,7] or for another
        // round is not this question's verdict.
        assert.equal(VI.groupOutcomeAt(st, [3, 7, 9], 1), null, 'another round is not it');
        assert.equal(
          VI.groupOutcomeAt(st, [3, 9, 7], 2),
          null,
          'members are ordered, as the mandate orders them'
        );
        // Without a row the answer is PENDING (~~UNKNOWN~~ until 2026-10-02,
        // LOOP_REDESIGN.md §2.2) — never guessed, as M-235 pinned.
        const none = VI.foldedOf(
          JSON.stringify({ pending: pend }),
          {
            answered: { propose_group: [{ members: [3, 7, 9], round: 2, new: ['a', 'b', 'c'] }] },
            pending: null,
          },
          1
        );
        assert.equal(none.verdict, 'pending');
        assert.equal(none.source, 'waiting');
      }
    );
    await check(
      "the connector's revise budget is one attempt, ONE group rewrite per stuck line (backtrack 1, on since M-247), no round limit, and the driver uses the verifier receipt ledger",
      async () => {
        const LT = await import('./lyric_tools.js');
        assert.equal(LT.CONNECTOR_ATTEMPTS, 1);
        // M-257: the cook is re-asked at once; the chat model is not.
        assert.equal(LT.KITCHEN_ATTEMPTS, 3);
        assert.equal(LT.CONNECTOR_BACKTRACK, 1);
        assert.equal(LT.CONNECTOR_MAX_ROUNDS, undefined, 'no connector round limit');
        const rounds = LT.LYRIC_TOOL_SCHEMAS.lyric_revise.max_rounds;
        assert.equal(rounds.safeParse(500).success, true, 'a declared budget has no ceiling');
        assert.equal(rounds.safeParse(undefined).success, true, 'omitting it is no limit');
        const src = readFileSync(new URL('./lyric_tools.js', import.meta.url), 'utf8');
        const attempts = LT.LYRIC_TOOL_SCHEMAS.lyric_revise.attempts;
        assert.equal(attempts.safeParse(0).success, true, 'the schema preserves explicit zero');
        assert.equal(attempts.safeParse(-1).success, false, 'negative attempts refuse');
        assert.equal(attempts.safeParse(0.5).success, false, 'fractional attempts refuse');
        // The actual MCP section below checks default declarations on the
        // suspended native journal and contrasts explicit-zero termination.
        assert.ok(
          /BATCH: answer \$\{askedNow\.lines/.test(src),
          'the suspended head names the batch and its answer shape'
        );
        const bat = readFileSync(new URL('../scripts/flash_battery.mjs', import.meta.url), 'utf8');
        assert.ok(
          /recordRepairs\(repairLedger, c\)/.test(bat),
          'the driver uses the shared verifier receipt ledger'
        );
        assert.ok(
          /from '\.\/battery_repairs\.mjs'/.test(bat),
          'summary and qualification consume one outcome contract'
        );
        // M-249 (round 23): a rate limit no affordable wait clears is a STOP,
        // and the counter that reports it has to be able to move. Round 23 sat
        // in a paced-429 loop printing `retry 0/4` on every line because a
        // paced 429 deliberately does not spend the retry budget (M-229).
        assert.ok(
          /const RATE_PACED_MAX = /.test(bat),
          'the paced-429 bound is a declared coordinate'
        );
        assert.ok(
          /pacedRetries < RATE_PACED_MAX/.test(bat),
          'and it bounds the retry loop, so a spent quota cannot spin'
        );
        assert.ok(
          /rateLimited\s*\n?\s*\? 'rate_limited'/.test(bat),
          "and 'rate_limited' is its own verdict, never folded into transport"
        );
        assert.ok(
          /paced \$\{pacedRetries\}\/\$\{RATE_PACED_MAX\}/.test(bat),
          'the warning prints the counter that actually moves on a paced 429'
        );
        // M-249 (round 24): `answers` is an answer, not a declaration. Missing
        // from RUN_ANSWER_FIELDS it became one, and the moved-declaration
        // guard refused the next answer for differing from the last.
        const { RUN_ANSWER_FIELDS, declarationsOf } = await import('./run_store.js');
        assert.ok(RUN_ANSWER_FIELDS.has('answers'), '`answers` is an answer field');
        assert.deepEqual(
          declarationsOf({
            seed: 7,
            answers: [{ line: 1, text: 'a' }],
            relation: 'type:pararhyme',
          }),
          {
            seed: 7,
            relation: 'type:pararhyme',
            // REPINNED 2026-12-08: no shape named, none recorded (~~`form: 'open'`~~).
            voices: false,
            writer: 'interview',
          },
          "so it never lands in a run's declarations"
        );
        const ga = readFileSync(new URL('./gemini_agent.js', import.meta.url), 'utf8');
        assert.ok(
          /one \{line, text\} object per asked line, every one required/.test(ga),
          'the suspended-run reminder says the batch answer shape (M-248: `answers`)'
        );
      }
    );
    await check(
      'a batch or group answer is STRUCTURE — `answers` joins into the harness row format here, and every line-taking tool has a one-string twin (M-248, round 22)',
      async () => {
        const LT = await import('./lyric_tools.js');
        // The join is the harness's own `L<n>: <line>` rows, in the order sent.
        assert.equal(
          LT.answerFromRows(
            [
              { line: 1, text: ' a ' },
              { line: 3, text: 'b' },
            ],
            { kind: 'propose_batch', record: { records: [{ line: 1 }, { line: 3 }] } }
          ),
          'L1: a\nL3: b'
        );
        assert.equal(
          LT.answerFromRows(
            [
              { line: 7, text: 'x' },
              { line: 9, text: 'y' },
            ],
            { kind: 'propose_group', record: { members: [7, 9] } }
          ),
          'L7: x\nL9: y'
        );
        // A single-line question takes the one row's text bare.
        assert.equal(
          LT.answerFromRows([{ line: 4, text: LINES[5] }], {
            kind: 'propose',
            record: { line: 4 },
          }),
          LINES[5]
        );
        // ...and a single-line question sent two rows gets the rows, which the
        // harness's strict single-line parser then refuses by name.
        assert.throws(
          () =>
            LT.answerFromRows(
              [
                { line: 4, text: 'p' },
                { line: 5, text: 'q' },
              ],
              { kind: 'propose', record: { line: 4 } }
            ),
          /every asked line exactly once/
        );
        // The schema: `answers` beside `answer`, and the twins beside every array.
        const S = LT.LYRIC_TOOL_SCHEMAS;
        assert.ok(S.lyric_revise.answers, 'lyric_revise takes `answers`');
        assert.ok(
          S.lyric_grade.draft_text && S.lyric_grade.draft.isOptional(),
          'lyric_grade: draft_text, draft optional'
        );
        assert.ok(
          S.lyric_check.lines_text && S.lyric_check.lines.isOptional(),
          'lyric_check: lines_text'
        );
        assert.ok(
          S.lyric_recover.lines_text && S.lyric_recover.lines.isOptional(),
          'lyric_recover: lines_text'
        );
        assert.ok(
          S.lyric_verify.before_text &&
            S.lyric_verify.after_text &&
            S.lyric_verify.before.isOptional(),
          'lyric_verify: before_text / after_text'
        );
        // takeLines fills a missing array and refuses contradictory representations.
        assert.ok(
          LINES[1] !== LINES[2] && LINES[3] !== LINES[4],
          `PREMISE: the drawn lines used as two rows and as two conflicting representations differ (seed ${DRAWN.lines.seed})`
        );
        const a1 = { draft_text: `${LINES[1]}\n[VERSE]\n\n ${LINES[2]} ` };
        LT.takeLines(a1, 'draft', 'draft_text');
        assert.deepEqual(a1.draft, [LINES[1], LINES[2]]);
        const a2 = { draft: [LINES[3]], draft_text: LINES[4] };
        assert.throws(() => LT.takeLines(a2, 'draft', 'draft_text'), /Conflicting/);
        assert.deepEqual(a2.draft, [LINES[3]]);
        assert.throws(() => LT.takeLines({}, 'lines', 'lines_text'), /`lines` \(or `lines_text`/);
        // The suspended declaration keeps BOTH answer shapes beside the key;
        // the parked one keeps neither.
        const { declarationsFor } = await import('./gemini_agent.js');
        const surface = {
          stateTools: new Set(['lyric_revise']),
          declarations: [
            {
              name: 'lyric_revise',
              parameters: {
                type: 'object',
                properties: {
                  seed: {},
                  draft: {},
                  draft_text: {},
                  answer: {},
                  answers: {},
                  lines: {},
                  max_rounds: {},
                },
                required: ['seed'],
              },
            },
          ],
        };
        const susp = declarationsFor(surface, {
          key: 'seed:5',
          seed: 5,
          state: '{}',
          draft: ['x'],
        });
        assert.deepEqual(Object.keys(susp[0].parameters.properties).sort(), [
          'answer',
          'answers',
          'seed',
        ]);
        const parked = declarationsFor(surface, {
          key: 'seed:5',
          seed: 5,
          parked: true,
          draft: ['x'],
        });
        assert.deepEqual(Object.keys(parked[0].parameters.properties).sort(), [
          'draft_text',
          'seed',
        ]);
        // The suspended head and the tool's own description name `answers`.
        const src = readFileSync(new URL('./lyric_tools.js', import.meta.url), 'utf8');
        assert.ok(
          /BATCH: answer \$\{askedNow\.lines.*?with \\`answers\\`/.test(src),
          'the head names `answers`'
        );
        assert.ok(
          /const answer = answerFromRows\(a\.answers, st\?\.pending\)/.test(src),
          'the join is keyed on the question kind'
        );
        for (const t of ['lyric_grade', 'lyric_check', 'lyric_recover'])
          assert.ok(
            new RegExp(`takeLines\\(a, '(draft|lines)', '(draft|lines)_text'\\)`).test(src),
            t
          );
        assert.ok(
          /takeLines\(a, 'before', 'before_text'\);\s*takeLines\(a, 'after', 'after_text'\)/.test(
            src
          ),
          'verify reads both twins'
        );
      }
    );
    await check(
      'the proposal record rides loopFields, chat.js tools[] and the battery rows (M-235)',
      async () => {
        const { _agentInternals: AI } = await import('./gemini_agent.js');
        const stamped = AI.loopFields({
          asked: { kind: 'propose', line: 3, attempt: 0, round: 1 },
          folded: {
            kind: 'propose',
            line: 2,
            attempt: 0,
            round: 1,
            verdict: 'accepted',
            reasons: [],
          },
          answer_sent: LINES.at(-1),
          draft_fp: 'abcdef0123',
          song_at_stop: 'x\ny',
        });
        assert.equal(stamped.asked.line, 3);
        assert.equal(stamped.folded.verdict, 'accepted');
        assert.equal(stamped.answer_sent, LINES.at(-1));
        assert.equal(stamped.draft_fp, 'abcdef0123');
        assert.equal(stamped.song_at_stop, 'x\ny');
        const bare = AI.loopFields(null);
        for (const f of ['asked', 'folded', 'answer_sent', 'draft_fp', 'song_at_stop'])
          assert.equal(bare[f], null, `${f} is null where the verb stamped none`);
        const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
        for (const f of ['asked', 'folded', 'answer_sent', 'draft_fp', 'song_at_stop'])
          assert.ok(
            new RegExp(`^\\s+${f}: c\\.${f} \\?\\? null,`, 'm').test(chat),
            `chat.js tools[] carries ${f}`
          );
        const bat = readFileSync(new URL('../scripts/flash_battery.mjs', import.meta.url), 'utf8');
        assert.ok(
          /foldInto\(cycle, c\);/.test(bat),
          'the driver tallies every revise call into the cycle'
        );
        assert.ok(/title=battery cycle::/.test(bat), 'and prints one cycle line per stop');
        assert.ok(
          /proposals=\$\{repairEvidenceError \? 'unavailable'/.test(bat) &&
            /countVerdict\(reviseCalls, 'accepted'\)/.test(bat),
          'the per-turn counts distinguish unavailable evidence from zero repairs'
        );
      }
    );
    await check('a whole-only exit 3 is labelled by its cause, not as open lines', () => {
      const coverage = {
        scope: 'requested_layers',
        certified: true,
        pairs_mandated: 1,
        pairs_judged: 1,
        pairs_refused: 0,
        refused_obligations: [],
        obligations: [
          ...[1, 2].flatMap((line) =>
            ['density', 'prominence'].map((layer) => ({
              id: `${layer}:L${line}`,
              layer,
              line,
              status: 'answered',
            }))
          ),
          ...['sentencehood', 'floor'].map((layer) => ({
            id: `${layer}:draft`,
            layer,
            status: 'answered',
          })),
          ...['meter', 'slot_grid', 'setting'].map((layer) => ({
            id: `${layer}:draft`,
            layer,
            status: 'not_requested',
          })),
          { id: 'rhyme:1:2:0', layer: 'rhyme', status: 'answered' },
        ],
      };
      for (const reason of ['SUCCESS', 'ROUND_LIMIT']) {
        const result = VI.verdictOf({
          code: 0,
          lyric_result: machine([], {
            status: 'finished',
            stop_reason: reason,
            coverage,
            final_draft: [LINES[1], LINES[2]],
          }),
        });
        assert.equal(VI.loopStatusOf(0, result), 'finished_clean');
        assert.equal(
          result.loop_stop_reason,
          reason,
          'the final grade does not rewrite the walk stop'
        );
        for (const change of [
          { certified: false },
          { findings_measured: false },
          { measurement_status: 'verified' },
          { flags: 1 },
          { whole_flags: 1 },
          { loop_unresolved: 1 },
          { loop_whole_flags: 1 },
          // A display count alone does not override the authenticated findings;
          // mandatory writing bans reach this gate as flags.
          { final_draft: null },
          { coverage: { certified: true } },
          { coverage: { ...coverage, certified: false } },
          { coverage: { ...coverage, obligations: [] } },
          {
            coverage: {
              ...coverage,
              pairs_judged: 0,
              pairs_refused: 1,
              certified: false,
              refused_obligations: ['rhyme:1:2:0'],
              obligations: coverage.obligations.map((row) =>
                row.layer === 'rhyme' ? { ...row, status: 'refused' } : row
              ),
            },
          },
        ])
          assert.equal(VI.loopStatusOf(0, { ...result, ...change }), 'uncertified');
        assert.equal(
          VI.loopStatusOf(0, { ...result, banned_pairs: 3 }),
          'finished_clean',
          'a display-only ban count cannot replace the authenticated flag inventory'
        );
      }
      assert.equal(
        VI.loopStatusOf(0, { certified: true, loop_stop_reason: 'SUCCESS' }),
        'uncertified',
        'a success label alone is not an authenticated final grade'
      );
      assert.equal(
        VI.loopStatusOf(3, { loop_unresolved: 2, loop_whole_flag_codes: ['HOOK_ABSENT'] }),
        'stopped_with_open_lines'
      );
      assert.equal(
        VI.loopStatusOf(3, { loop_unresolved: 0, loop_whole_flag_codes: ['TITLE_NOT_IN_HOOK'] }),
        'stopped_with_whole_draft_flags'
      );
      assert.equal(VI.loopStatusOf(3, { loop_unresolved: 0 }), 'stopped_with_open_lines');
      // The transcript record is a VALUE pin: `loopFields` is what runTurn
      // spreads into every call record. chat.js and flash_battery.mjs copy
      // the field off that record in an inline map, so for those two the
      // pin is the weaker source-includes and says so.
      const rec = AGI.loopFields({
        exit_code: 3,
        loop_stop_reason: 'success',
        loop_rounds: 0,
        loop_unresolved: 0,
        loop_whole_flag_codes: ['TITLE_NOT_IN_HOOK'],
        answers_on_record: 0,
      });
      assert.deepEqual(rec.loop_whole_flag_codes, ['TITLE_NOT_IN_HOOK']);
      assert.equal(rec.loop_unresolved, 0);
      assert.equal(AGI.loopFields({ exit_code: 0 }).loop_whole_flag_codes, null);
      assert.equal(AGI.loopFields(null).exit_code, null);
      for (const f of ['chat.js', '../scripts/flash_battery.mjs']) {
        const src = readFileSync(new URL(f, import.meta.url), 'utf8');
        assert.ok(
          src.includes('loop_whole_flag_codes: c.loop_whole_flag_codes ?? null') ||
            src.includes('whole_flags: c.loop_whole_flag_codes ?? null'),
          `${f} copies the whole-flag codes off the record (source pin)`
        );
      }
    });
    await check('exit 1 is CRASHED, never read as a verdict', () => {
      const v = VI.verdictOf({ code: 1, stdout: '', stderr: 'Traceback (most recent call last)' });
      assert.equal(v.exit_code, 1);
      assert.ok(v.meaning.startsWith('CRASHED'), v.meaning);
      assert.ok(!('flags' in v), 'no REPORT line, no counts invented');
    });
    await check('partial or unmeasured responses cannot invent zero whole-draft findings', () => {
      for (const status of [
        'verified',
        'planned',
        'screened',
        'recovered',
        'suspended',
        'refused',
        'journal_capacity',
      ]) {
        const v = VI.verdictOf({ code: 0, lyric_result: machine([], { status }) });
        assert.equal(v.findings_measured, false);
        assert.equal(v.certified, false);
        for (const key of [
          'flags',
          'whole_flags',
          'notes',
          'banned_pairs',
          'banned',
          'findings',
          'standing',
          'unreadable',
        ])
          assert.ok(!Object.hasOwn(v, key), `${status} must not invent ${key}`);
        assert.ok(v.meaning.includes('whole-draft findings were not measured'));
      }
      const incomplete = VI.verdictOf({
        code: 0,
        lyric_result: { version: 1, status: 'finished', coverage: { certified: true } },
      });
      assert.equal(incomplete.certified, false);
      assert.equal(incomplete.findings_measured, false);
      assert.equal(VI.loopStatusOf(0, incomplete), 'uncertified');
      const absent = VI.verdictOf({ code: 0, stdout: 'no flag stands' });
      assert.equal(absent.certified, false);
      assert.ok(absent.meaning.includes('findings are unknown'));
      const measured = VI.verdictOf({ code: 0, lyric_result: machine([]) });
      assert.equal(measured.findings_measured, true);
      assert.equal(measured.banned_pairs, 0);
    });
    await check(
      'a flagged brief at exit 0 says the flags STAND instead of "no flag stands"',
      () => {
        const stdout =
          '  REPORT: 3 line(s) briefed — 2 FLAG, 1 NOTE (two counts, never summed: doctrine 79); 1 WHOLE-DRAFT finding(s), 1 of them FLAG(S), below\n';
        const v = VI.verdictOf({
          code: 0,
          stdout,
          stderr: '',
          lyric_result: machine([
            finding('METER', 'flag', [1]),
            finding('SLOP', 'flag', [2]),
            finding('NOTE', 'note', [3]),
            finding('HOOK', 'flag'),
          ]),
        });
        assert.equal(v.flags, 2);
        assert.equal(v.notes, 1);
        assert.equal(v.whole_flags, 1);
        assert.ok(
          v.meaning.toLowerCase().includes('stand') && !v.meaning.includes('no flag stands'),
          v.meaning
        );
        const clean = VI.verdictOf({
          code: 0,
          lyric_result: machine([finding('INFO', 'note', [1]), finding('INFO', 'note', [2])]),
          stdout:
            '  REPORT: 2 line(s) briefed — 0 FLAG, 2 NOTE (two counts, never summed: doctrine 79)\n',
          stderr: '',
        });
        assert.equal(clean.flags, 0);
        assert.equal(clean.whole_flags, 0, 'no whole-draft clause reads as zero, not as absent');
        assert.equal(clean.meaning, VI.EXIT_MEANING[0], 'notes alone keep the plain meaning');
      }
    );
    await check('unreadable end words surface as refusals with their lines', () => {
      const stdout = [
        '  L4: the word was xqzt',
        '      FINDING [FLAG] UNREADABLE_END_WORD: L4 ends on a word the lexicon cannot read (lines 4)',
        '         xqzt is not in CMUdict',
        '      FINDING [NOTE] SCHEME_UNREADABLE: L2/L4 were NOT judged — the pair has an unreadable end (lines 2, 4)',
        '         refusal, not a verdict',
      ].join('\n');
      const v = VI.verdictOf({
        code: 0,
        stdout,
        stderr: '',
        lyric_result: machine([
          finding('UNREADABLE_END_WORD', 'flag', [4]),
          finding('SCHEME_UNREADABLE', 'note', [2, 4]),
        ]),
      });
      assert.equal(v.unreadable, 2);
      assert.deepEqual(v.unreadable_findings[0].locations, [4]);
      assert.deepEqual(v.unreadable_findings[1].locations, [2, 4]);
      assert.equal(v.unreadable_findings[1].code, 'SCHEME_UNREADABLE');
      const none = VI.verdictOf({ code: 0, stdout: '  nothing flagged\n', stderr: '' });
      assert.ok(!('unreadable' in none), 'absent means none found, never zero invented');
    });
    await check('the pursued findings printed at the stop reach banned_pairs', () => {
      const stdout = [
        "  STANDING AT THE STOP — the findings the open lines and the whole draft still carry, in the report's own spelling:",
        `    L3: FINDING [NOTE] HOMEOTELEUTON: L1/L3 rhyme on the SAME SPELLED ENDING ('${SPELLED[0]}'/'${SPELLED[1]}', both -${SPELLED_END}) — the laziest class, banned before any frequency judgment (lines 1, 3)`,
        `         spelled rime '${SPELLED_END}' on both sides.`,
        '  [FINISHED — seed 16 — exit 3 — NO_PROGRESS after 1 round(s) — UNRESOLVED: L3]',
      ].join('\n');
      const v = VI.verdictOf({
        code: 3,
        stdout,
        stderr: '',
        lyric_result: machine([finding('HOMEOTELEUTON', 'note', [1, 3])], {
          status: 'finished',
          stop_reason: 'NO_PROGRESS',
          rounds: 1,
          unresolved_lines: [3],
          whole_flags: [],
        }),
      });
      assert.equal(v.banned_pairs, 1, 'the ban chip can fire on the finishing verb');
      assert.equal(v.loop_unresolved, 1);
    });
  }
  // ── M-183: a COMPLETE run is not carried into the next call ─────────────
  // The harvest used to keep whatever state the verdict carried, so a run
  // that had reached a stop condition (exit 0/3) was re-injected on the next
  // lyric_revise call for the seed, the harness replayed every answer and
  // stopped identically, and no parked-continue push ever asked the writer a
  // second question. Pinned in every direction the function decides.
  await check('only a SUSPENDED verdict (exit 4) is carried; a stop (0/3) clears the seed', () => {
    const surface = { stateTools: new Set(['lyric_revise']) };
    const args = { seed: 7 };
    const suspended = carryState(
      null,
      'lyric_revise',
      args,
      { exit_code: 4, state: 'S1' },
      surface
    );
    // M-195: the carry is keyed on `seed:N` for a planned song and `mandate:…`
    // for a pasted one, so the record carries its key beside the seed.
    // M-229: the record also pins the run's declarations (everything but
    // draft, answer and state) — here the seed alone.
    assert.deepEqual(
      suspended,
      { key: 'seed:7', seed: 7, state: 'S1', decl: { seed: 7 } },
      'exit 4 carries the record'
    );
    assert.deepEqual(
      carryState(
        suspended,
        'lyric_revise',
        args,
        {
          exit_code: 3,
          state: 'S2',
          loop_stop_reason: 'NO_PROGRESS',
          loop_unresolved_lines: ['L2'],
          loop_whole_flag_codes: [],
        },
        surface
      ),
      {
        key: 'seed:7',
        seed: 7,
        parked: true,
        exit_code: 3,
        coverage: null,
        uncertified: false,
        decl: { seed: 7 },
        stop: 'NO_PROGRESS',
        open: ['L2'],
        whole: [],
        standing: [],
      },
      'exit 3 is COMPLETE as a loop and PARKED as a record (M-232): no state, the open lines named'
    );
    assert.equal(
      carryState(suspended, 'lyric_revise', args, { exit_code: 0, state: 'S2' }, surface),
      null,
      'exit 0 is COMPLETE too'
    );
    assert.deepEqual(
      carryState(suspended, 'lyric_revise', args, { exit_code: 2 }, surface),
      suspended,
      'a refusal leaves the pending question carried'
    );
    assert.deepEqual(
      carryState(suspended, 'lyric_revise', { seed: 8 }, { exit_code: 3, state: 'S3' }, surface),
      suspended,
      "a stop on ANOTHER seed does not touch this seed's suspended run"
    );
    assert.deepEqual(
      carryState(suspended, 'lyric_grade', args, { exit_code: 3, state: 'S3' }, surface),
      suspended,
      'a tool that carries no state never moves the record'
    );
    assert.equal(
      carryState(null, 'lyric_revise', args, { exit_code: 4 }, surface),
      null,
      'exit 4 with no state string carries nothing rather than a broken record'
    );
  });
  await check('a carried state with a pending question names its seed', () => {
    assert.equal(
      suspendedSeed({ seed: 7, state: encodeState({ pending: { kind: 'propose' } }) }),
      7
    );
    assert.equal(
      suspendedSeed({ seed: 7, state: encodeState({ answered: {} }) }),
      null,
      'no pending → no reminder'
    );
    assert.equal(
      suspendedSeed({ seed: 7, state: 'not json' }),
      null,
      'garbage state → no reminder, never a throw'
    );
    assert.equal(suspendedSeed(null), null);
  });
  await check('the reminder rides the systemInstruction only while a run is suspended', () => {
    const surface = { instructions: 'BASE INSTRUCTIONS' };
    const withRun = buildSystemInstruction(surface, {
      seed: 7,
      state: encodeState({ pending: { kind: 'propose' } }),
    });
    const text = withRun.parts[0].text;
    assert.ok(text.startsWith('BASE INSTRUCTIONS'), 'the base instructions must survive in front');
    assert.ok(text.includes('seed 7'), 'the reminder names the suspended seed');
    assert.ok(
      text.includes('lyric_revise'),
      'the reminder names the only channel that advances the run'
    );
    const without = buildSystemInstruction(surface, null);
    assert.equal(
      without.parts[0].text,
      'BASE INSTRUCTIONS',
      'no suspended run → the base bytes, exactly'
    );
    assert.equal(
      buildSystemInstruction({ instructions: undefined }, null),
      null,
      'nothing to say → no block at all'
    );
  });
  // ── #671 B16: the skipped-steps note is gone; the host's creation gate
  // refuses an out-of-order call, so no task carries a WORKING ORDER note ──
  await check('no task, create or edit, carries a WORKING ORDER note', () => {
    const surface = { instructions: '=== LYRICS TASK ===\nBASE INSTRUCTIONS' };
    for (const task of [
      null,
      { domain: 'lyrics', phase: 'create' },
      { domain: 'lyrics', phase: 'edit' },
    ]) {
      const text = buildSystemInstruction(surface, null, task).parts[0].text;
      assert.ok(!/WORKING ORDER/.test(text), JSON.stringify(task));
      assert.ok(!/remain authoritative|Stay in this domain/.test(text), JSON.stringify(task));
    }
  });
  // ── M-254: kitchen cooks — the chat surface never answers a revise question ──
  await check(
    'the chat surface sends every lyric_revise call as writer:kitchen and strips the interview fields',
    async () => {
      const { chatWriter } = _agentInternals;
      const {
        runTurn: _runTurn,
        LIMITS: _LIMITS,
        declarationsFor,
        RETRY_TRANSIENT,
      } = await import('./gemini_agent.js');
      const { _verdictInternals } = await import('./lyric_tools.js');
      // The declared default, read synchronously — set, read, restore with
      // no await between, because this suite runs its checks concurrently
      // and a mutated environment leaks into every other async check.
      {
        const saved = process.env.LYRIC_CHAT_WRITER;
        delete process.env.LYRIC_CHAT_WRITER;
        const unset = chatWriter();
        process.env.LYRIC_CHAT_WRITER = 'interview';

        const declared = chatWriter();
        if (saved === undefined) delete process.env.LYRIC_CHAT_WRITER;
        else process.env.LYRIC_CHAT_WRITER = saved;
        assert.equal(unset, 'kitchen', 'unset → kitchen (the default surface)');
        assert.equal(declared, 'interview', 'the declared switch restores the interview');
      }
      const surface = {
        instructions: 'BASE',
        declarations: [
          {
            name: 'lyric_revise',
            parameters: {
              type: 'object',
              properties: {
                seed: { type: 'integer' },
                draft_text: { type: 'string' },
                state: { type: 'string' },
                answer: { type: 'string' },
                answers: { type: 'array' },
                writer: { type: 'string' },
                run_id: { type: 'string' },
              },
              required: ['seed', 'answer'],
            },
          },
          {
            name: 'lyric_screen',
            parameters: { type: 'object', properties: { pairs: { type: 'array' } } },
          },
        ],
        workspaceTools: new Set(),
        stateTools: new Set(['lyric_revise']),
      };
      const decl = declarationsFor(surface, null, 'kitchen');
      const rev = decl.find((d) => d.name === 'lyric_revise');
      assert.deepEqual(
        Object.keys(rev.parameters.properties).sort(),
        ['draft_text', 'seed'],
        "state/answer/answers/writer are gone from the chat model's view"
      );
      assert.deepEqual(
        rev.parameters.required,
        ['seed'],
        'a required interview field is dropped with it'
      );
      assert.deepEqual(
        decl.find((d) => d.name === 'lyric_screen'),
        surface.declarations[1],
        'a non-state tool is untouched'
      );
      assert.deepEqual(
        declarationsFor(surface, null, 'interview'),
        surface.declarations,
        'the interview surface shows the full schema'
      );
      // runTurn: whatever the model put in the interview fields, the call
      // the tool receives is writer:kitchen with them removed.
      const seen = [];
      const realFetch = globalThis.fetch;
      let hop = 0;
      const script = [
        () =>
          new Response(
            JSON.stringify({
              candidates: [
                {
                  content: {
                    parts: [
                      {
                        functionCall: {
                          name: 'lyric_revise',
                          args: {
                            seed: 5,
                            draft_text: 'a\nb',
                            state: 'x',
                            answer: 'y',
                            answers: [],
                          },
                        },
                      },
                    ],
                  },
                  finishReason: 'STOP',
                },
              ],
              usageMetadata: {},
            }),
            { status: 200 }
          ),
        () =>
          new Response(
            JSON.stringify({
              candidates: [{ content: { parts: [{ text: 'done' }] }, finishReason: 'STOP' }],
              usageMetadata: {},
            }),
            { status: 200 }
          ),
      ];
      globalThis.fetch = async () => script[Math.min(hop++, script.length - 1)]();
      try {
        await _runTurn({
          apiKey: 'k',
          surface,
          lyric: null,
          writer: 'kitchen',
          callTool: async (name, args) => {
            seen.push({ name, args: { ...args } });
            return {
              content: [
                { type: 'text', text: JSON.stringify({ exit_code: 0, writer: 'kitchen' }) },
              ],
            };
          },
          userText: 'hi',
          limits: { ..._LIMITS, maxTurnUsd: 0 },
          retries: 0,
        });
      } finally {
        globalThis.fetch = realFetch;
      }
      assert.equal(seen.length, 1);
      assert.equal(seen[0].args.writer, 'kitchen', 'writer:kitchen is set by the connector');
      assert.equal(seen[0].args.state, undefined, 'state stripped');
      assert.equal(seen[0].args.answer, undefined, 'answer stripped');
      assert.equal(seen[0].args.answers, undefined, 'answers stripped');
      assert.deepEqual(seen[0].args.draft, ['a', 'b'], 'the draft still goes through');
      // THE KITCHEN'S BILL, and its 429 policy inside the tool budget (M-255)
      const { extractProposerRecord, WRITERS, KITCHEN_PROPOSE, KITCHEN_WAIT_SHARE, harnessEnv } =
        _verdictInternals;
      assert.deepEqual(WRITERS, ['interview', 'kitchen']);
      assert.equal(KITCHEN_PROPOSE, 'call:gemini_proposer:make');
      assert.deepEqual(extractProposerRecord('no proposer lines here'), { proposer_calls: 0 });
      const out =
        '  PROPOSER CALL 1: ok 900 ms in=800 out=10 | kitchen model=m calls=1 ms=900 in=800 out=10 empty=0 retries=0\n' +
        '  PROPOSER CALL 2: empty 1500 ms in=820 out=0 finish=MAX_TOKENS | kitchen model=m calls=2 ms=2400 in=1620 out=10 empty=1 retries=1\n' +
        'THE SONG, PERFORMANCE ORDER:\n';
      assert.deepEqual(extractProposerRecord(out), {
        proposer_model: 'm',
        proposer_calls: 2,
        proposer_ms: 2400,
        proposer_tokens_in: 1620,
        proposer_tokens_out: 10,
        proposer_empty: 1,
        proposer_retries: 1,
        proposer_ms_max: 1500,
        proposer_wait_s: 0,
      });
      // M-255: the seconds the cook slept on 429s ride the record line as
      // `wait=`; a line without it (an older image) reads as 0, not absent.
      assert.equal(
        extractProposerRecord(
          out +
            '  PROPOSER CALL 3: ok 700 ms in=900 out=9 | kitchen model=m calls=3 ms=3100 in=2520 out=19 empty=1 retries=4 wait=32\n'
        ).proposer_wait_s,
        32
      );
      // DOCTRINE 1 ACROSS TWO LANGUAGES: the Python proposer restates
      // RETRY_TRANSIENT for the transient statuses, and its 429 policy is the
      // kitchen's own (M-255): a per-run wait budget the connector hands it
      // as a share of the one tool budget, and a cap on the Retry-After hint
      // it will honour. Hold every coordinate equal by reading it.
      const py = readFileSync(new URL('./gemini_proposer.py', import.meta.url), 'utf8');
      const num = (name) => Number(new RegExp(`^\\s*${name} = ([\\d.]+)`, 'm').exec(py)?.[1]);
      const tup = (name) =>
        (new RegExp(`^\\s*${name} = \\(([^)]*)\\)`, 'm').exec(py)?.[1] || '')
          .split(',')
          .map((x) => Number(x.trim()))
          .filter((x) => !Number.isNaN(x));
      const budgetS = Math.floor((TOOL_BUDGET_MS / 1000) * KITCHEN_WAIT_SHARE);
      assert.equal(KITCHEN_WAIT_SHARE, 0.4, 'the kitchen may sleep 40% of the tool budget');
      assert.equal(
        harnessEnv().LYRIC_PROPOSER_WAIT_BUDGET_S,
        String(budgetS),
        'the connector hands the cook its wait budget on every spawn'
      );
      assert.equal(
        num('WAIT_BUDGET_DEFAULT_S'),
        budgetS,
        "the proposer's own default restates the share (a CLI run without the connector)"
      );
      assert.equal(num('HINT_CAP_S'), 120, 'a Retry-After past two minutes is a stopping place');
      assert.ok(num('HINT_CAP_S') <= budgetS, 'the hint cap fits inside the budget');
      assert.ok(
        tup('RATE_BACKOFF_S').every((x, i, a) => i === 0 || x > a[i - 1]),
        'the hintless backoff ladder rises'
      );
      assert.ok(
        tup('RATE_BACKOFF_S').reduce((a, b) => a + b, 0) <= budgetS,
        'one full ladder fits inside the budget'
      );
      assert.deepEqual(tup('TRANSIENT_STATUSES'), RETRY_TRANSIENT);
      assert.equal(num('TRANSIENT_RETRIES'), 3, "the chat driver's `retries: 3` (chat.js)");
      // THE PROPOSER ITSELF, against a stub Gemini: its own Python suite,
      // spawned here so `npm test` is the one door to every connector check.
      const { spawnSync } = await import('node:child_process');
      const pyRun = spawnSync(
        process.env.LYRIC_PYTHON || 'python3',
        [fileURLToPath(new URL('./test_gemini_proposer.py', import.meta.url))],
        { encoding: 'utf8', timeout: 120000 }
      );
      assert.equal(
        pyRun.status,
        0,
        `test_gemini_proposer.py: ${
          (pyRun.stdout || '')
            .split('\n')
            .filter((l) => /FAIL/.test(l))
            .join(' | ') || pyRun.stderr
        }`
      );
      assert.ok(
        /all kitchen-proposer checks pass/.test(pyRun.stdout),
        'the Python suite reached its own summary'
      );
    }
  );
  // ── M-197: a throw mid-turn carries the hops already spent ─────────────
  // `generate()` throws on a 429 (retries 0), and the hop loop used to let
  // that throw discard `usage` — every billed hop before it was uncounted by
  // the daily cap. The stubbed model answers ONE function-calling hop, then
  // a 429; the error must carry exactly that one hop's usage.
  await (async () => {
    const { runTurn: _runTurn, LIMITS: _LIMITS } = await import('./gemini_agent.js');
    const realFetch = globalThis.fetch;
    let hop = 0;
    globalThis.fetch = async () => {
      hop += 1;
      if (hop === 1) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            candidates: [
              { content: { parts: [{ functionCall: { name: 'lyric_types', args: { a: 'x' } } }] } },
            ],
            usageMetadata: { promptTokenCount: 10, candidatesTokenCount: 5, thoughtsTokenCount: 0 },
          }),
        };
      }
      return { ok: false, status: 429, json: async () => ({ error: { message: 'quota' } }) };
    };
    try {
      const result = await _runTurn({
        apiKey: 'k',
        surface: {
          instructions: '',
          declarations: [],
          workspaceTools: new Set(),
          stateTools: new Set(),
        },
        callTool: async () => ({ content: [{ type: 'text', text: 'ok' }] }),
        userText: 'hi',
        limits: { ..._LIMITS, maxTurnUsd: 0 },
        retries: 0,
      });
      await check("a second-hop 429 preserves the first hop's usage and continuation", () => {
        assert.equal(result.stopped, 'UPSTREAM_429');
        assert.equal(result.usage.requests, 1);
        assert.equal(result.usage.promptTokens, 10);
        assert.equal(result.usage.candidatesTokens, 5);
        assert.equal(result.calls.length, 1);
        assert.ok(result.history.some((c) => c.parts?.some((p) => p.functionResponse)));
      });
    } finally {
      globalThis.fetch = realFetch;
    }
  })();
  // ── M-258: THE TURN'S WALL CLOCK ──────────────────────────────────────
  // Round 25's turn 1 ran fourteen hops of kitchen runs toward a 140-minute
  // deadline and the edge cut it at 100 with every call lost. The wall now
  // covers every phase. This case advances the injected clock after a tool
  // finishes: its completed result remains on record, and no next hop starts.
  // A one-millisecond real timer raced initial admission on a busy CI runner.
  // Real timer/cancellation behavior is covered by test_turn_lifecycle.mjs.
  await (async () => {
    const { runTurn: _runTurn, LIMITS: _LIMITS } = await import('./gemini_agent.js');
    const realFetch = globalThis.fetch;
    let hops = 0;
    let tools = 0;
    let now = 0;
    const wall = 60_000;
    globalThis.fetch = async () => {
      hops += 1;
      return {
        ok: true,
        status: 200,
        json: async () => ({
          candidates: [
            { content: { parts: [{ functionCall: { name: 'lyric_types', args: { a: 'x' } } }] } },
          ],
          usageMetadata: { promptTokenCount: 10, candidatesTokenCount: 5, thoughtsTokenCount: 0 },
        }),
      };
    };
    let out;
    try {
      out = await _runTurn({
        apiKey: 'k',
        surface: {
          instructions: '',
          declarations: [],
          workspaceTools: new Set(),
          stateTools: new Set(),
        },
        callTool: async () => {
          tools += 1;
          now = wall + 1;
          return { content: [{ type: 'text', text: 'ok' }] };
        },
        userText: 'hi',
        clock: () => now,
        limits: { ..._LIMITS, maxTurnUsd: 0, maxTurnMs: wall },
        retries: 0,
      });
    } finally {
      globalThis.fetch = realFetch;
    }
    await check(
      'a turn past its wall clock ends after the hop in flight, calls kept (M-258)',
      () => {
        assert.equal(out.stopped, 'MAX_TURN_MS');
        assert.equal(hops, 1, 'the second hop never started');
        assert.equal(tools, 1, 'the admitted first tool completed');
        assert.equal(out.calls.length, 1, "the first hop's call is on the record");
        assert.ok(
          out.history.some((row) =>
            row.parts?.some(
              (part) =>
                part.functionResponse?.name === 'lyric_types' &&
                part.functionResponse?.response?.text === 'ok'
            )
          ),
          'the completed tool result survives the elapsed wall'
        );
        assert.equal(out.stoppedDetail.hops, 1);
        assert.equal(out.stoppedDetail.cap, wall);
        assert.equal(out.stoppedDetail.ms, wall + 1, 'with the controlled elapsed time');
        assert.equal(_LIMITS.maxTurnMs, 2_400_000, 'the deployed wall is forty minutes');
      }
    );
  })();
  await check(
    'chat.js retries a transient upstream three times and puts the seed on every row (M-232)',
    () => {
      const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
      assert.ok(
        /retries: 3,\s*\n\s*retryStatuses: RETRY_TRANSIENT/.test(chat),
        'three retries on RETRY_TRANSIENT'
      );
      assert.ok(
        /seed: typeof c\.args\?\.seed === 'number' \? c\.args\.seed : null/.test(chat),
        'the seed rides the row'
      );
    }
  );
  await check(
    'chat.js charges the partial usage in its catch and puts the cost on the reply',
    () => {
      const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
      assert.ok(/err\?\.usage\?\.requests > 0/.test(chat), 'the catch reads the partial usage');
      assert.ok(
        /const chargedUsd = budget\?\.snapshot\(\)\.usd/.test(chat),
        'the error reports the shared ledger charge, including uncertain requests'
      );
      assert.ok(
        /hopsBeforeFailure/.test(chat) && /chargedUsd: Number/.test(chat),
        'and says so on the error body'
      );
      assert.ok(
        /cost: run\.cost,[\s\S]*accounted_cost: run\.accounted_cost,[\s\S]*usage: run\.usage,/.test(
          chat
        ),
        'the success body carries cost and usage (C11)'
      );
      const ga = readFileSync(new URL('./gemini_agent.js', import.meta.url), 'utf8');
      assert.ok(
        /err\.usage = usage;\s*\n\s*err\.calls = calls;/.test(ga),
        'the agent attaches both on the way out'
      );
    }
  );
  // ── M-168 (2026-09-02): a 429 on the chat path is retried inside a budget ──
  // Round 10 ended on a hard 429 the chat path threw at once. RATE_LIMIT_RETRY
  // retries at most twice, honours Retry-After when it fits the budget,
  // refuses it at once when it does not, and counts every retried request in
  // `usage` so M-197's accounting sees the quota it spent. The stubbed 429s
  // carry `Retry-After: 0` so the pin runs in milliseconds; the budget's own
  // 2 s / 4 s backoff is pinned by shape, not slept.
  await (async () => {
    const {
      runTurn: _runTurn,
      LIMITS: _LIMITS,
      RATE_LIMIT_RETRY: _RL,
      RETRY_TRANSIENT: _TRANSIENT,
    } = await import('./gemini_agent.js');
    const realFetch = globalThis.fetch;
    const surface = {
      instructions: '',
      declarations: [],
      workspaceTools: new Set(),
      stateTools: new Set(),
    };
    const ok = () => ({
      ok: true,
      status: 200,
      json: async () => ({
        candidates: [{ content: { parts: [{ text: 'done' }] } }],
        usageMetadata: { promptTokenCount: 10, candidatesTokenCount: 5, thoughtsTokenCount: 0 },
      }),
    });
    const busy = (retryAfter) => () => ({
      ok: false,
      status: 429,
      headers: { get: (k) => (k.toLowerCase() === 'retry-after' ? retryAfter : null) },
      json: async () => ({ error: { message: 'quota' } }),
    });
    const drive = async (script) => {
      let i = 0;
      globalThis.fetch = async () => script[Math.min(i, script.length - 1)](i++);
      try {
        return await _runTurn({
          apiKey: 'k',
          surface,
          callTool: async () => ({ content: [{ type: 'text', text: 'ok' }] }),
          userText: 'hi',
          limits: { ..._LIMITS, maxTurnUsd: 0 },
          // chat.js's own configuration: 429 is NOT among the statuses waited
          // out unbounded, so the budget is what applies to it.
          retries: 0,
          retryStatuses: _TRANSIENT,
          rateLimit: _RL,
        });
      } finally {
        globalThis.fetch = realFetch;
      }
    };
    const thrown = async (script) => {
      try {
        await drive(script);
      } catch (e) {
        return e;
      }
      return null;
    };
    await check('RATE_LIMIT_RETRY is two retries whose backoffs fit its own total wait', () => {
      assert.equal(_RL.retries, 2);
      assert.deepEqual(_RL.backoffMs, [2000, 4000]);
      assert.ok(
        _RL.backoffMs.reduce((a, b) => a + b, 0) <= _RL.maxTotalWaitMs,
        'the declared backoffs never exceed the declared total'
      );
      assert.ok(
        _RL.maxTotalWaitMs < 38_000,
        'and the total is under the 38 s stall chat.js refuses'
      );
    });
    const run = await drive([busy('0'), ok]);
    await check(
      'a 429 then a 200 is ONE retry: the reply lands and usage counts both requests',
      () => {
        assert.equal(run.reply, 'done');
        assert.equal(run.usage.requests, 2, 'the retried 429 and the 200');
        assert.equal(run.usage.retries, 1);
        assert.equal(run.stopped, null);
      }
    );
    const past = await thrown([busy('60'), ok]);
    await check(
      'a Retry-After past the budget is refused AT ONCE with the wait on the error',
      () => {
        assert.ok(past, 'threw');
        assert.equal(past.status, 429);
        assert.equal(past.retryAfterMs, 60_000, 'the hint, in ms');
        assert.equal(past.rateLimitRetries, 0, 'no retry was spent on it');
        assert.equal(past.usage.requests, 0, 'and nothing was billed');
      }
    );
    const exhausted = await thrown([busy('0'), busy('0'), busy('0'), ok]);
    await check(
      'three 429s exhaust the two retries: the throw carries the two requests spent',
      () => {
        assert.ok(exhausted, 'threw');
        assert.equal(exhausted.status, 429);
        assert.equal(exhausted.rateLimitRetries, 2);
        assert.equal(
          exhausted.usage.requests,
          2,
          'two retried requests, the final throw uncounted'
        );
        assert.equal(exhausted.usage.retries, 2);
      }
    );
  })();
  await check('chat.js hands runTurn the bounded 429 budget beside its transient list', () => {
    const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
    assert.ok(
      /retryStatuses: RETRY_TRANSIENT,\s*\n\s*rateLimit: RATE_LIMIT_RETRY,/.test(chat),
      'rateLimit: RATE_LIMIT_RETRY rides beside retryStatuses: RETRY_TRANSIENT'
    );
    assert.ok(
      /res\.set\('Retry-After', String\(Math\.ceil\(err\.retryAfterMs \/ 1000\)\)\)/.test(chat),
      'a refused hint reaches the client as the standard header'
    );
    assert.ok(/refusal: c\.refusal \?\? null,/.test(chat), 'tools[] carries the refusal headline');
  });
  // ── M-219 (2026-09-03, round 11): a malformed function call is RE-ASKED ──
  // Round 11 ended 8 of 9 turns on Gemini's MALFORMED_FUNCTION_CALL, two of
  // them before any call was made; the hop loop treated every non-STOP finish
  // as the end of the turn, so the loop's next question waited a whole
  // battery pace. The re-ask is bounded (MALFORMED_CALL_RETRY), spends a hop
  // and a request, keeps NOTHING of the broken hop in the transcript, and a
  // turn that exhausts it stops with the count on stoppedDetail.
  await (async () => {
    const {
      runTurn: _runTurn,
      LIMITS: _LIMITS,
      MALFORMED_CALL_RETRY: _MCR,
    } = await import('./gemini_agent.js');
    const surface = {
      instructions: '',
      declarations: [],
      workspaceTools: new Set(),
      stateTools: new Set(),
    };
    const usageMeta = { promptTokenCount: 10, candidatesTokenCount: 5, thoughtsTokenCount: 0 };
    const MALFORMED_TEXT = `Malformed function call: lyric_revise(draft=['${LINES[3]}', ...`;
    const malformed = () => ({
      ok: true,
      status: 200,
      json: async () => ({
        candidates: [
          {
            content: { parts: [] },
            finishReason: 'MALFORMED_FUNCTION_CALL',
            finishMessage: MALFORMED_TEXT,
          },
        ],
        usageMetadata: usageMeta,
      }),
    });
    const call = () => ({
      ok: true,
      status: 200,
      json: async () => ({
        candidates: [
          { content: { parts: [{ functionCall: { name: 'lyric_types', args: { a: 'x' } } }] } },
        ],
        usageMetadata: usageMeta,
      }),
    });
    const done = () => ({
      ok: true,
      status: 200,
      json: async () => ({
        candidates: [{ content: { parts: [{ text: 'done' }] }, finishReason: 'STOP' }],
        usageMetadata: usageMeta,
      }),
    });
    const realFetch = globalThis.fetch;
    const drive = async (script) => {
      let hop = 0;
      globalThis.fetch = async () => script[Math.min(hop++, script.length - 1)]();
      try {
        return await _runTurn({
          apiKey: 'k',
          surface,
          callTool: async () => ({ content: [{ type: 'text', text: 'ok' }] }),
          userText: 'hi',
          limits: { ..._LIMITS, maxTurnUsd: 0 },
          retries: 0,
        });
      } finally {
        globalThis.fetch = realFetch;
      }
    };
    await check('MALFORMED_CALL_RETRY is two re-asks, stated once', () => {
      assert.equal(_MCR.retries, 2);
    });
    const recovered = await drive([malformed, call, done]);
    await check(
      'a malformed hop is re-asked in the same turn: the call lands, the turn ends on STOP, and the broken hop left nothing in the transcript',
      () => {
        assert.equal(recovered.stopped, null, 'the turn did not stop on the malformed hop');
        assert.equal(recovered.calls.length, 1, 'the re-asked hop produced the call');
        assert.equal(recovered.usage.malformedRetries, 1);
        assert.equal(recovered.usage.requests, 3, 'three requests: malformed, call, done');
        // history: user, model(call), user(functionResponse), model(done) — no
        // model turn for the malformed hop.
        const modelTurns = recovered.history.filter((c) => c.role === 'model');
        assert.equal(modelTurns.length, 2, 'the malformed hop appended no model turn');
        assert.ok(
          modelTurns.every((c) => c.parts.length > 0),
          'no empty model turn survives'
        );
      }
    );
    // M-221: the re-ask keeps nothing of the broken hop in the TRANSCRIPT and
    // keeps its text in the RECORD — round 11 banked nine malformed turns and
    // could quote none of them.
    await check(
      "the malformed hop's finishMessage is recorded even when the re-ask then lands the call (M-221)",
      () => {
        assert.equal(recovered.malformed.length, 1);
        assert.deepEqual(
          {
            hop: recovered.malformed[0].hop,
            attempt: recovered.malformed[0].attempt,
            reasked: recovered.malformed[0].reasked,
          },
          { hop: 1, attempt: 1, reasked: true }
        );
        assert.equal(recovered.malformed[0].finishMessage, MALFORMED_TEXT);
      }
    );
    const exhausted = await drive([malformed, malformed, malformed]);
    await check(
      'three malformed hops in a row exhaust the two re-asks: the turn stops as MALFORMED_FUNCTION_CALL with the count on stoppedDetail',
      () => {
        assert.equal(exhausted.stopped, 'MALFORMED_FUNCTION_CALL');
        assert.equal(exhausted.usage.malformedRetries, 2);
        assert.equal(exhausted.stoppedDetail.malformedRetries, 2);
        assert.equal(exhausted.stoppedDetail.retriesAllowed, 2);
        assert.equal(exhausted.stoppedDetail.hops, 3);
        assert.equal(exhausted.calls.length, 0);
      }
    );
    await check(
      'an exhausted turn records all three malformed hops and puts the last text on stoppedDetail (M-221)',
      () => {
        assert.equal(
          exhausted.malformed.length,
          3,
          'two re-asked hops and the one that stopped the turn'
        );
        assert.deepEqual(
          exhausted.malformed.map((m) => m.reasked),
          [true, true, false]
        );
        assert.deepEqual(
          exhausted.malformed.map((m) => m.hop),
          [1, 2, 3]
        );
        assert.equal(exhausted.stoppedDetail.finishMessage, MALFORMED_TEXT);
      }
    );
    await check(
      'a malformed hop with no finishMessage records null, not a fabricated text (M-221)',
      async () => {
        const { malformedText: mt, MALFORMED_TEXT_HEAD } = await import('./gemini_agent.js');
        assert.equal(mt({ finishReason: 'MALFORMED_FUNCTION_CALL' }), null);
        assert.equal(mt({ finishMessage: '' }), null);
        const long = 'x'.repeat(MALFORMED_TEXT_HEAD + 50);
        const head = mt({ finishMessage: long });
        assert.equal(head.length, MALFORMED_TEXT_HEAD + 1, 'head-truncated with one ellipsis');
        assert.ok(head.endsWith('…'));
      }
    );

    // ── M-221: THE DRAFT IS CARRIED BESIDE THE STATE ──────────────────────
    // The model re-emitted every quoted line of the draft on every fold. After
    // a suspended call the connector carries the draft with the record, an
    // OMITTED draft on the continuing call is filled from it, a SENT draft
    // stands, and a different seed carries nothing.
    const stateSurface = {
      instructions: '',
      declarations: [
        {
          name: 'lyric_revise',
          description: 'revise',
          parameters: {
            type: 'object',
            properties: {
              seed: { type: 'integer' },
              draft: { type: 'array', items: { type: 'string' } },
              answer: { type: 'string' },
            },
            required: ['seed', 'draft'],
          },
        },
        {
          name: 'lyric_plan',
          description: 'plan',
          parameters: { type: 'object', properties: { seed: { type: 'integer' } } },
        },
      ],
      workspaceTools: new Set(),
      stateTools: new Set(['lyric_revise']),
    };
    const callWith = (args) => () => ({
      ok: true,
      status: 200,
      json: async () => ({
        candidates: [{ content: { parts: [{ functionCall: { name: 'lyric_revise', args } }] } }],
        usageMetadata: usageMeta,
      }),
    });
    const suspended = (n) => ({
      content: [
        {
          type: 'text',
          text: `[AWAITING PROPOSAL — seed 5 — ${n} answer(s) on record — NO SONG YET]`,
        },
        {
          type: 'text',
          text: JSON.stringify({
            exit_code: 4,
            status: 'awaiting_proposal',
            answers_on_record: n,
            state: encodeState({ pending: { kind: 'propose' }, n }),
          }),
        },
      ],
    });
    const seen = [];
    const requests = []; // M-226: every request body the mocked model saw
    const driveState = async (script, lyric = null) => {
      let hop = 0;
      globalThis.fetch = async (_url, init) => {
        try {
          requests.push(JSON.parse(init?.body ?? '{}'));
        } catch {
          requests.push(null);
        }
        return script[Math.min(hop++, script.length - 1)]();
      };
      try {
        return await _runTurn({
          apiKey: 'k',
          surface: stateSurface,
          lyric,
          callTool: async (name, args) => {
            seen.push({ name, args: { ...args } });
            return suspended(seen.length - 1);
          },
          userText: 'hi',
          limits: { ..._LIMITS, maxTurnUsd: 0 },
          retries: 0,
        });
      } finally {
        globalThis.fetch = realFetch;
      }
    };
    const DRAFT = [LINES[4], LINES[5]];
    const carried = await driveState([
      callWith({ seed: 5, draft: DRAFT }),
      callWith({ seed: 5, answer: LINES[6] }),
      callWith({ seed: 5, answer: LINES[7], draft: [LINES[8]] }),
      callWith({ seed: 6, answer: LINES[9] }),
      done,
    ]);
    await check(
      'an omitted draft on a continuing call is filled from the carried record, a sent draft stands, a different seed gets nothing (M-221)',
      () => {
        // M-229: the fourth call named a different seed while this run was
        // suspended, so the connector refused it and the harness never saw it.
        assert.equal(seen.length, 3);
        assert.deepEqual(seen[0].args.draft, DRAFT, 'the first call sends its own draft');
        assert.equal(seen[0].args.state, undefined, 'and carries no state yet');
        assert.deepEqual(
          seen[1].args.draft,
          DRAFT,
          'the second call omitted draft and got the carried one'
        );
        assert.equal(
          seen[1].args.state,
          encodeState({ pending: { kind: 'propose' }, n: 0 }),
          'beside the carried state'
        );
        assert.deepEqual(
          seen[2].args.draft,
          [LINES[8]],
          'a draft the model sent is not overwritten'
        );
        assert.equal(
          carried.calls[3].refused_by_connector,
          true,
          'a different seed is refused while this run is suspended (M-229)'
        );
        assert.ok(/names a different run \(seed:6\)/.test(carried.calls[3].error));
        assert.deepEqual(
          carried.calls.map((c) => c.draft_carried),
          [false, true, false, false],
          'the row says which call the connector filled'
        );
        assert.equal(
          carried.calls[1].args.draft,
          '<carried>',
          'the logged args name the fill rather than repeat the lines'
        );
        // The record carries the draft the LAST suspended call ran on: the
        // third call sent its own, so that is the draft its state was produced
        // against and the one the next fold must replay onto.
        assert.deepEqual(
          carried.lyric.draft,
          [LINES[8]],
          'the envelope hands the next turn the draft the last suspended call ran on'
        );
      }
    );
    // M-226: the declaration the model saw on the hop AFTER the first
    // suspended result has no `draft`; the first hop's did. Round 14's turn 7
    // recorded the first malformed call ever captured, and it broke inside
    // the draft array the model re-sent against a declaration that offered it.
    await check(
      "while a run is suspended the lyric_revise declaration has no draft to re-emit; the first call's did (M-226)",
      async () => {
        const decl = (req) =>
          req.tools[0].functionDeclarations.find((d) => d.name === 'lyric_revise');
        assert.ok(requests.length >= 2);
        assert.ok(
          'draft' in decl(requests[0]).parameters.properties,
          'first hop: no record yet, draft offered'
        );
        assert.deepEqual(decl(requests[0]).parameters.required, ['seed', 'draft']);
        assert.ok(
          !('draft' in decl(requests[1]).parameters.properties),
          'second hop: record carried, draft gone'
        );
        assert.deepEqual(decl(requests[1]).parameters.required, ['seed'], 'and not required');
        assert.ok('answer' in decl(requests[1]).parameters.properties, 'answer stays');
        const plan = requests[1].tools[0].functionDeclarations.find((d) => d.name === 'lyric_plan');
        assert.deepEqual(
          plan,
          stateSurface.declarations[1],
          'a tool that carries no state is untouched'
        );
        assert.ok(
          /the draft\s+and the state are carried/.test(requests[1].systemInstruction.parts[0].text),
          'the suspended-run reminder says the draft is carried'
        );
        assert.ok(
          !/same arguments/.test(requests[1].systemInstruction.parts[0].text),
          'and no longer says "the same arguments"'
        );
        const { declarationsFor } = await import('./gemini_agent.js');
        assert.equal(
          declarationsFor(stateSurface, null),
          stateSurface.declarations,
          'no record: the declarations themselves'
        );
        assert.equal(
          declarationsFor(stateSurface, { key: 'seed:5', seed: 5, state: '{}' }),
          stateSurface.declarations,
          'a pre-M-221 record with no draft: nothing to fill from, so the full schema stays'
        );
      }
    );
    seen.length = 0;
    requests.length = 0;
    const nextTurn = await driveState([callWith({ seed: 5, answer: LINES[10] }), done], {
      key: 'seed:5',
      seed: 5,
      state: '{"n":2}',
      draft: DRAFT,
    });
    await check('the carried draft survives the turn boundary through the envelope (M-221)', () => {
      assert.deepEqual(seen[0].args.draft, DRAFT);
      assert.equal(seen[0].args.state, '{"n":2}');
      assert.equal(nextTurn.calls[0].draft_carried, true);
    });
    seen.length = 0;
    await driveState([callWith({ seed: 5, answer: LINES.at(-1) }), done], {
      key: 'seed:5',
      seed: 5,
      state: '{"n":1}',
    });
    await check(
      'an envelope written before M-221 carries a state and no draft: nothing is invented, the tool refuses in its own words (M-221)',
      () => {
        assert.equal(seen[0].args.draft, undefined);
        assert.equal(seen[0].args.state, '{"n":1}');
      }
    );
  })();
  await check(
    'chat.js tools[] carries the M-216 fields and the kitchen bill loopFields stamps (M-219, M-255)',
    () => {
      // Round 11's rows had none of them: loopFields put them on every call and
      // chat.js's hand-spelled row projection never learned them.
      const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
      for (const f of [
        'path',
        'ms',
        'memo_state',
        'memo_hit',
        'memo_asked',
        'stale_answers',
        'plan_lines',
        // M-254/M-255: the kitchen's bill rides the same hand-spelled map.
        'writer',
        'proposer_model',
        'proposer_calls',
        'proposer_ms',
        'proposer_ms_max',
        'proposer_tokens_in',
        'proposer_tokens_out',
        'proposer_empty',
        'proposer_retries',
        'proposer_wait_s',
        // Round 24's smoke run: WHY a run parked, not only that it did.
        'standing',
        'flags',
        'whole_flags',
        // The lyrics page's Rhymes and Pronunciation option cards.
        'pairs',
        'pronunciation_options',
        // The sweep's own record (P3 F1/F3).
        'meaning',
        'measurement_status',
        'sweep_outcome',
        'swept',
        'planned',
        'planner_refused',
        'accepted_count',
        'accepted_shown',
        'window',
        'window_meaning',
        'held_by',
        'planner_refusals',
      ]) {
        assert.ok(
          new RegExp(`^\\s+${f}: c\\.${f} \\?\\? null,`, 'm').test(chat),
          `tools[] carries ${f}`
        );
      }
    }
  );
  // ── M-228: THE IN-TURN STUB ─────────────────────────────────────────────
  // Inside one turn every fold's brief rode every later hop (round 12: 328 KB
  // after one turn). Once a later result of the same lyric tool exists, the
  // earlier result's body is stubbed between hops; the newest stays whole.
  await (async () => {
    const { runTurn: _rt, LIMITS: _L, _agentInternals: AI } = await import('./gemini_agent.js');
    const surface = {
      instructions: '',
      declarations: [
        {
          name: 'lyric_revise',
          parameters: {
            type: 'object',
            properties: {
              seed: { type: 'integer' },
              draft: { type: 'array' },
              answer: { type: 'string' },
            },
            required: ['seed', 'draft'],
          },
        },
      ],
      workspaceTools: new Set(),
      stateTools: new Set(['lyric_revise']),
    };
    const usageMeta = { promptTokenCount: 10, candidatesTokenCount: 5, thoughtsTokenCount: 0 };
    const BRIEF = 'B'.repeat(2000);
    const requests = [];
    const realFetch = globalThis.fetch;
    const script = [
      { functionCall: { name: 'lyric_revise', args: { seed: 9, draft: ['a', 'b'] } } },
      { functionCall: { name: 'lyric_revise', args: { seed: 9, answer: 'one' } } },
      { functionCall: { name: 'lyric_revise', args: { seed: 9, answer: 'two' } } },
      { text: 'done' },
    ];
    let hop = 0;
    globalThis.fetch = async (_url, init) => {
      requests.push(JSON.parse(init.body));
      const part = script[Math.min(hop++, script.length - 1)];
      return {
        ok: true,
        status: 200,
        json: async () => ({
          candidates: [
            { content: { parts: [part] }, finishReason: part.text ? 'STOP' : undefined },
          ],
          usageMetadata: usageMeta,
        }),
      };
    };
    let n = 0;
    let run;
    try {
      run = await _rt({
        apiKey: 'k',
        surface,
        callTool: async () => {
          n += 1;
          return {
            content: [
              {
                type: 'text',
                text: `[AWAITING PROPOSAL — seed 9 — ${n} answer(s) on record — NO SONG YET]\n${BRIEF}`,
              },
              {
                type: 'text',
                text: JSON.stringify({
                  exit_code: 4,
                  status: 'awaiting_proposal',
                  answers_on_record: n,
                  state: encodeState({ pending: { kind: 'propose' }, n }),
                }),
              },
            ],
          };
        },
        userText: 'go',
        limits: { ..._L, maxTurnUsd: 0 },
        retries: 0,
      });
    } finally {
      globalThis.fetch = realFetch;
    }
    const responsesIn = (req) =>
      req.contents.flatMap((c) => (c.parts || []).map((p) => p.functionResponse).filter(Boolean));
    await check(
      'between hops, a lyric result a later result of the same tool superseded is stubbed and the newest stays whole (M-228)',
      () => {
        assert.equal(requests.length, 4, 'four requests: three calls, then the reply');
        const r3 = responsesIn(requests[2]);
        assert.equal(r3.length, 2, 'request 3 carries two revise results');
        assert.ok(
          typeof r3[0].response.pruned === 'string' && /pruned/.test(r3[0].response.pruned),
          'the first carries the pruned note'
        );
        assert.equal(r3[0].response.answers_on_record, 1, 'and keeps its verdict fields');
        assert.ok(!('presentation' in r3[0].response), 'its brief is gone');
        assert.ok(r3[1].response.presentation.includes(BRIEF), 'the newest result keeps its brief');
        const r4 = responsesIn(requests[3]);
        assert.deepEqual(
          r4.map((fr) => 'presentation' in fr.response),
          [false, false, true],
          'on the next hop the second is stubbed too and the third stays whole'
        );
        const bytes2 = JSON.stringify(requests[1].contents).length;
        const bytes4 = JSON.stringify(requests[3].contents).length;
        assert.ok(
          bytes4 < bytes2 + 2 * BRIEF.length,
          `the transcript does not grow by a brief per hop (${bytes2} -> ${bytes4})`
        );
      }
    );
    await check(
      'the handed-back history is the stubbed one, and stubbing it again changes nothing (M-228)',
      () => {
        const hist = run.history;
        const frs = hist.flatMap((c) =>
          (c.parts || []).map((p) => p.functionResponse).filter(Boolean)
        );
        assert.deepEqual(
          frs.map((fr) => 'presentation' in fr.response),
          [false, false, true]
        );
        const copy = JSON.parse(JSON.stringify(hist));
        assert.equal(AI.stubSupersededInPlace(copy), 0, 'idempotent');
        assert.deepEqual(copy, hist);
        assert.equal(hist.filter((c) => c.role === 'model').length, 4, 'model parts untouched');
      }
    );
    await check(
      'stubSupersededInPlace leaves a recipe result and a lone lyric result alone (M-228)',
      () => {
        const c = [
          { role: 'user', parts: [{ text: 'hi' }] },
          { role: 'model', parts: [{ functionCall: { name: 'start_recipe', args: {} } }] },
          {
            role: 'user',
            parts: [{ functionResponse: { name: 'start_recipe', response: { cards: 3 } } }],
          },
          { role: 'model', parts: [{ functionCall: { name: 'lyric_plan', args: {} } }] },
          {
            role: 'user',
            parts: [
              {
                functionResponse: {
                  name: 'lyric_plan',
                  response: { presentation: 'P', verdict: { exit_code: 0 } },
                },
              },
            ],
          },
        ];
        const before = JSON.stringify(c);
        assert.equal(AI.stubSupersededInPlace(c), 0);
        assert.equal(JSON.stringify(c), before);
      }
    );
  })();
  // ── M-229: THE RUN'S DECLARATIONS ARE CARRIED, THE CALL IS ANSWER+KEY, AND
  // A CALL THAT WANDERS OFF A SUSPENDED RUN IS REFUSED ─────────────────────
  await (async () => {
    const {
      runTurn: _rt,
      LIMITS: _L,
      declarationsFor: _df,
      declarationArgs: _da,
      wanderRefusal: _wr,
    } = await import('./gemini_agent.js');
    const reviseDecl = {
      name: 'lyric_revise',
      parameters: {
        type: 'object',
        properties: {
          seed: { type: 'integer' },
          draft: { type: 'array' },
          answer: { type: 'string' },
          lines: { type: 'integer' },
          form: { type: 'string' },
          max_rounds: { type: 'integer' },
        },
        required: ['seed', 'draft'],
      },
    };
    const planDecl = {
      name: 'lyric_plan',
      parameters: { type: 'object', properties: { seed: { type: 'integer' } } },
    };
    const surface = {
      instructions: '',
      declarations: [
        reviseDecl,
        planDecl,
        { name: 'lyric_screen' },
        {
          name: 'lyric_grade',
          parameters: { type: 'object', properties: { seed: { type: 'integer' } } },
        },
      ],
      workspaceTools: new Set(),
      stateTools: new Set(['lyric_revise']),
    };
    const usageMeta = { promptTokenCount: 10, candidatesTokenCount: 5, thoughtsTokenCount: 0 };
    const suspended = (n) => ({
      content: [
        {
          type: 'text',
          text: `[AWAITING PROPOSAL — seed 5 — ${n} answer(s) on record — NO SONG YET]`,
        },
        {
          type: 'text',
          text: JSON.stringify({
            exit_code: 4,
            status: 'awaiting_proposal',
            answers_on_record: n,
            state: encodeState({
              pending: { kind: 'propose' },
              answered: { propose: Array(n).fill('x'), propose_group: [] },
            }),
          }),
        },
      ],
    });
    const script = [
      {
        functionCall: {
          name: 'lyric_revise',
          args: { seed: 5, draft: ['a', 'b'], lines: 20, form: 'verse-chorus', max_rounds: 4 },
        },
      },
      { functionCall: { name: 'lyric_revise', args: { seed: 5, answer: 'one', lines: 39 } } },
      { functionCall: { name: 'lyric_plan', args: { seed: 6 } } },
      { functionCall: { name: 'lyric_grade', args: { seed: 6 } } },
      { functionCall: { name: 'lyric_screen', args: { pairs: 'a--b' } } },
      { functionCall: { name: 'lyric_grade', args: { seed: 5 } } },
      { text: 'done' },
    ];
    const requests = [];
    const seen = [];
    let hop = 0;
    const realFetch = globalThis.fetch;
    globalThis.fetch = async (_url, init) => {
      requests.push(JSON.parse(init.body));
      const part = script[Math.min(hop++, script.length - 1)];
      return {
        ok: true,
        status: 200,
        json: async () => ({
          candidates: [
            { content: { parts: [part] }, finishReason: part.text ? 'STOP' : undefined },
          ],
          usageMetadata: usageMeta,
        }),
      };
    };
    let n = 0;
    let run;
    try {
      run = await _rt({
        apiKey: 'k',
        surface,
        callTool: async (name, args) => {
          seen.push({ name, args: { ...args } });
          if (name === 'lyric_revise') return suspended(++n);
          return { content: [{ type: 'text', text: JSON.stringify({ exit_code: 0 }) }] };
        },
        userText: 'go',
        limits: { ..._L, maxTurnUsd: 0 },
        retries: 0,
      });
    } finally {
      globalThis.fetch = realFetch;
    }
    await check(
      "the run's declarations are carried and re-applied over a continuing call that moved one (M-229)",
      () => {
        assert.deepEqual(_da({ seed: 5, draft: ['a'], answer: 'x', state: 's', lines: 20 }), {
          seed: 5,
          lines: 20,
        });
        assert.deepEqual(run.lyric.decl, {
          seed: 5,
          lines: 20,
          form: 'verse-chorus',
          max_rounds: 4,
        });
        const second = seen[1];
        assert.equal(second.name, 'lyric_revise');
        assert.equal(second.args.lines, 20, 'the moved declaration is put back');
        assert.equal(second.args.form, 'verse-chorus');
        assert.equal(second.args.max_rounds, 4);
        assert.equal(second.args.answer, 'one', "the answer is the model's");
        assert.deepEqual(second.args.draft, ['a', 'b'], 'the draft is carried');
        assert.equal(run.calls[1].declarations_carried, true);
        assert.equal(run.calls[0].declarations_carried, false);
      }
    );
    await check(
      'while a run is suspended the lyric_revise declaration is answer plus the run key, nothing else (M-229)',
      () => {
        const d = (req) => req.tools[0].functionDeclarations.find((x) => x.name === 'lyric_revise');
        assert.deepEqual(Object.keys(d(requests[0]).parameters.properties).sort(), [
          'answer',
          'draft',
          'form',
          'lines',
          'max_rounds',
          'seed',
        ]);
        assert.deepEqual(Object.keys(d(requests[1]).parameters.properties).sort(), [
          'answer',
          'seed',
        ]);
        assert.deepEqual(d(requests[1]).parameters.required, ['seed']);
        assert.deepEqual(_df(surface, null), surface.declarations);
      }
    );
    await check(
      'a call that wanders off a suspended run is refused by the connector and never reaches the harness (M-229)',
      () => {
        const names = seen.map((c) => c.name);
        assert.deepEqual(
          names,
          ['lyric_revise', 'lyric_revise', 'lyric_screen', 'lyric_grade'],
          "plan and the other seed's grade never ran"
        );
        const refused = run.calls.filter((c) => c.refused_by_connector);
        assert.deepEqual(
          refused.map((c) => c.name),
          ['lyric_plan', 'lyric_grade']
        );
        assert.ok(
          /SUSPENDED with 2 answer\(s\) on record/.test(refused[0].error),
          refused[0].error
        );
        assert.ok(/lyric_plan starts another song/.test(refused[0].error));
        assert.ok(/lyric_grade names a different run \(seed:6\)/.test(refused[1].error));
        assert.ok(/call lyric_revise with `answer`/.test(refused[0].error));
        assert.equal(seen[3].args.seed, 5, "the same run's grade went through");
        // The refusal is a functionResponse the model can read.
        const frs = run.history.flatMap((c) =>
          (c.parts || []).map((p) => p.functionResponse).filter(Boolean)
        );
        assert.ok(
          frs.some(
            (fr) => fr.name === 'lyric_plan' && /REFUSED by the connector/.test(fr.response.error)
          )
        );
        assert.equal(_wr(null, 'lyric_plan', {}), null, 'no suspended run, nothing refused');
        assert.equal(
          _wr(run.lyric, 'lyric_types', {}),
          null,
          'asking about rhyme types is not wandering'
        );
      }
    );
  })();

  // ── M-232: A PARKED RUN IS CARRIED, ITS CONTINUING CALL IS THE REWRITTEN
  // DRAFT PLUS THE KEY, AND A TURN THE ENGINE KILLS MID-WAY KEEPS ITS CALLS ──
  await (async () => {
    const {
      runTurn: _rt,
      LIMITS: _L,
      declarationsFor: _df,
      wanderRefusal: _wr,
      isParked: _ip,
      _agentInternals: _AI,
    } = await import('./gemini_agent.js');
    const reviseDecl = {
      name: 'lyric_revise',
      parameters: {
        type: 'object',
        properties: {
          seed: { type: 'integer' },
          draft: { type: 'array' },
          draft_text: { type: 'string' },
          answer: { type: 'string' },
          lines: { type: 'integer' },
        },
        required: ['seed', 'draft'],
      },
    };
    const surface = {
      instructions: 'BASE',
      declarations: [
        reviseDecl,
        {
          name: 'lyric_plan',
          parameters: { type: 'object', properties: { seed: { type: 'integer' } } },
        },
        { name: 'lyric_screen' },
      ],
      workspaceTools: new Set(),
      stateTools: new Set(['lyric_revise']),
    };
    const usageMeta = { promptTokenCount: 10, candidatesTokenCount: 5, thoughtsTokenCount: 0 };
    const parkedResult = {
      content: [
        {
          type: 'text',
          text: 'a\nb\n\n[FINISHED — seed 5 — exit 3 — NO_PROGRESS after 2 round(s) — UNRESOLVED: L1 — WHOLE-DRAFT FLAG: TITLE_NOT_IN_HOOK]',
        },
        {
          type: 'text',
          text: JSON.stringify({
            exit_code: 3,
            status: 'stopped_with_open_lines',
            loop_stop_reason: 'NO_PROGRESS',
            loop_rounds: 2,
            loop_unresolved: 1,
            loop_unresolved_lines: ['L1'],
            loop_whole_flag_codes: ['TITLE_NOT_IN_HOOK'],
            standing: [
              'L1: FINDING [FLAG] METER: L1 wants six beats',
              'WHOLE-DRAFT: FINDING [FLAG] TITLE_NOT_IN_HOOK: no title in the hook',
            ],
            answers_on_record: 1,
          }),
        },
      ],
    };
    const cleanResult = {
      content: [
        {
          type: 'text',
          text: 'c\nb\n\n[FINISHED — seed 5 — exit 0 — SUCCESS after 1 round(s) — no flag stands]',
        },
        {
          type: 'text',
          text: JSON.stringify({
            exit_code: 0,
            status: 'finished_clean',
            loop_stop_reason: 'SUCCESS',
            loop_rounds: 1,
            loop_unresolved: 0,
            loop_unresolved_lines: [],
            loop_whole_flag_codes: [],
          }),
        },
      ],
    };
    const script = [
      { functionCall: { name: 'lyric_revise', args: { seed: 5, draft: ['a', 'b'], lines: 20 } } },
      { functionCall: { name: 'lyric_revise', args: { seed: 5, answer: 'L1: something' } } },
      { functionCall: { name: 'lyric_revise', args: { seed: 5, draft: ['a', 'b'] } } },
      { functionCall: { name: 'lyric_plan', args: { seed: 6 } } },
      { functionCall: { name: 'lyric_revise', args: { seed: 5, draft: ['c', 'b'], lines: 39 } } },
      { text: 'done' },
    ];
    const requests = [];
    const seen = [];
    let hop = 0;
    const realFetch = globalThis.fetch;
    globalThis.fetch = async (_url, init) => {
      requests.push(JSON.parse(init.body));
      const part = script[Math.min(hop++, script.length - 1)];
      return {
        ok: true,
        status: 200,
        json: async () => ({
          candidates: [
            { content: { parts: [part] }, finishReason: part.text ? 'STOP' : undefined },
          ],
          usageMetadata: usageMeta,
        }),
      };
    };
    let run;
    try {
      run = await _rt({
        apiKey: 'k',
        surface,
        callTool: async (name, args) => {
          seen.push({ name, args: { ...args } });
          if (name === 'lyric_revise') return seen.length === 1 ? parkedResult : cleanResult;
          return { content: [{ type: 'text', text: JSON.stringify({ exit_code: 0 }) }] };
        },
        userText: 'go',
        limits: { ..._L, maxTurnUsd: 0 },
        retries: 0,
      });
    } finally {
      globalThis.fetch = realFetch;
    }
    await check(
      'a run that parks at exit 3 is carried as PARKED, and its continuing call is the rewritten draft plus the key (M-232)',
      () => {
        assert.deepEqual(
          seen.map((c) => c.name),
          ['lyric_revise', 'lyric_revise'],
          'the answer, the same draft and the plan never reached the harness'
        );
        const refused = run.calls.filter((c) => c.refused_by_connector).map((c) => c.error);
        assert.equal(refused.length, 3);
        assert.ok(
          /PARKED at exit 3/.test(refused[0]) && /sends `answer`/.test(refused[0]),
          refused[0]
        );
        assert.ok(/re-sends the SAME draft/.test(refused[1]), refused[1]);
        assert.ok(/lyric_plan starts another song/.test(refused[2]), refused[2]);
        assert.ok(
          /rewrite the open line\(s\) \(L1\)/.test(refused[0]),
          'the refusal names the open line'
        );
        const cont = seen[1];
        assert.deepEqual(cont.args.draft, ['c', 'b'], "the rewritten draft is the model's");
        assert.equal(cont.args.lines, 20, "the run's declarations are put back (39 was moved)");
        assert.equal('answer' in cont.args, false);
        assert.equal('state' in cont.args, false);
        assert.equal(run.calls[4].declarations_carried, true);
        assert.equal(run.calls[4].draft_carried, false, 'a parked run never injects the draft');
        assert.equal(run.lyric, null, 'exit 0 clears the record');
        // The declaration the model saw while parked: draft plus the key.
        const d = (req) => req.tools[0].functionDeclarations.find((x) => x.name === 'lyric_revise');
        // M-234: the parked call is `draft_text` (one string) plus the key —
        // the array property leaves the declaration.
        assert.deepEqual(Object.keys(d(requests[1]).parameters.properties).sort(), [
          'draft_text',
          'seed',
        ]);
        assert.deepEqual(d(requests[1]).parameters.required, ['seed', 'draft_text']);
        assert.deepEqual(Object.keys(d(requests[0]).parameters.properties).sort(), [
          'answer',
          'draft',
          'draft_text',
          'lines',
          'seed',
        ]);
        // The reminder rode the parked hops and names the lines, the flag and the findings.
        const si = requests[1].systemInstruction.parts[0].text;
        assert.ok(/PARKED at exit 3 \(NO_PROGRESS\)/.test(si), si);
        assert.ok(/line\(s\) L1 are still flagged/.test(si));
        assert.ok(/TITLE_NOT_IN_HOOK/.test(si));
        assert.ok(/METER: L1 wants six beats/.test(si), 'the standing findings ride the reminder');
        assert.ok(/all 2 lines, in order/.test(si));
        assert.ok(/send the rewritten draft and the seed only/.test(si));
        assert.ok(
          !/`answer`|`state`/.test(si),
          'the reminder names no field the model cannot send'
        );
        assert.ok(!/SUSPENDED/.test(si), 'a parked run is not a suspended one');
        // exit 0: no RUN reminder on the last hop, and no skipped-steps note
        // (removed, #671 B16).
        const last = requests[5].systemInstruction.parts[0].text;
        assert.ok(last.startsWith('BASE'), 'the base instructions lead');
        assert.ok(!/PARKED|SUSPENDED/.test(last), 'exit 0: no run reminder on the last hop');
        assert.ok(!/WORKING ORDER/.test(last), 'no skipped-steps note');
        // Pure helpers.
        assert.equal(_ip(null), false);
        assert.equal(
          _ip({ parked: true, state: 'x' }),
          false,
          'a record with state is suspended, not parked'
        );
        assert.equal(
          _wr({ parked: true, key: 'seed:5', seed: 5, draft: ['a'] }, 'lyric_screen', {}),
          null
        );
        assert.equal(
          _wr({ parked: true, key: 'seed:5', seed: 5, draft: ['a'] }, 'lyric_revise', {
            seed: 5,
          }) != null,
          true,
          'a call with no draft is refused'
        );
        assert.deepEqual(
          _df(surface, { parked: true, key: 'seed:5', seed: 5 }).find(
            (x) => x.name === 'lyric_plan'
          ),
          surface.declarations[1],
          'a tool without state is untouched'
        );
        assert.ok(typeof _AI.PARKED_RUN_NOTE({ seed: 5, open: [], whole: [] }) === 'string');
      }
    );
    // M-233: THE TURN BOUNDARY. A parked record arrives from the previous
    // turn's envelope (no state string) and must be carried in — round 19
    // dropped it here and the model planned again.
    const parkedIn = {
      key: 'seed:5',
      seed: 5,
      parked: true,
      draft: ['a', 'b'],
      decl: { seed: 5, lines: 20 },
      stop: 'NO_PROGRESS',
      open: ['L1'],
      whole: [],
      standing: ['L1: FINDING [FLAG] METER: L1 wants six beats'],
    };
    const script3 = [
      { functionCall: { name: 'lyric_revise', args: { seed: 5 } } },
      {
        functionCall: {
          name: 'lyric_revise',
          args: { seed: 5, draft_text: '[VERSE]\nc\n\nb\n', lines: 39 },
        },
      },
      { text: 'done' },
    ];
    const seen3 = [];
    let hop3 = 0;
    globalThis.fetch = async () => {
      const part = script3[Math.min(hop3++, script3.length - 1)];
      return {
        ok: true,
        status: 200,
        json: async () => ({
          candidates: [
            { content: { parts: [part] }, finishReason: part.text ? 'STOP' : undefined },
          ],
          usageMetadata: usageMeta,
        }),
      };
    };
    let run3;
    try {
      run3 = await _rt({
        apiKey: 'k',
        surface,
        lyric: parkedIn,
        callTool: async (name, args) => {
          seen3.push({ name, args: { ...args } });
          return cleanResult;
        },
        userText: 'continue',
        limits: { ..._L, maxTurnUsd: 0 },
        retries: 0,
      });
    } finally {
      globalThis.fetch = realFetch;
    }
    await check(
      'a parked record is carried INTO the next turn: the draft-less call is refused by the connector and the rewrite goes through (M-233)',
      () => {
        assert.equal(run3.calls[0].refused_by_connector, true, 'the connector, not the harness');
        assert.ok(/omits the draft/.test(run3.calls[0].error), run3.calls[0].error);
        assert.equal(seen3.length, 1, 'only the rewrite reached the harness');
        assert.deepEqual(seen3[0].args.draft, ['c', 'b'], 'draft_text became the array (M-234)');
        assert.equal(
          'draft_text' in seen3[0].args,
          false,
          'and the string does not reach the tool'
        );
        assert.equal(
          seen3[0].args.lines,
          20,
          'the declarations are put back at the turn boundary too'
        );
        assert.equal(run3.calls[1].declarations_carried, true);
        assert.equal(run3.lyric, null, 'exit 0 clears the record');
      }
    );
    // THE PARTIAL TURN: the engine dies on hop 2 after hop 1 made a call.
    const script2 = [{ functionCall: { name: 'lyric_plan', args: { seed: 5 } } }];
    let hop2 = 0;
    globalThis.fetch = async () => {
      const i = hop2++;
      if (i === 0)
        return {
          ok: true,
          status: 200,
          json: async () => ({
            candidates: [{ content: { parts: [script2[0]] } }],
            usageMetadata: usageMeta,
          }),
        };
      return {
        ok: false,
        status: 503,
        headers: { get: () => null },
        json: async () => ({
          error: { message: 'This model is currently experiencing high demand.' },
        }),
      };
    };
    let partial;
    let hop1Err = null;
    try {
      partial = await _rt({
        apiKey: 'k',
        surface,
        callTool: async () => ({
          content: [{ type: 'text', text: JSON.stringify({ exit_code: 0 }) }],
        }),
        userText: 'go',
        limits: { ..._L, maxTurnUsd: 0 },
        retries: 0,
      });
      hop2 = 1; // every fetch from here is a 503: the FIRST hop dies
      try {
        await _rt({
          apiKey: 'k',
          surface,
          callTool: async () => ({ content: [] }),
          userText: 'go',
          limits: { ..._L, maxTurnUsd: 0 },
          retries: 0,
        });
      } catch (e) {
        hop1Err = e;
      }
    } finally {
      globalThis.fetch = realFetch;
    }
    await check(
      'a turn the engine kills after a call is returned with its calls kept, not thrown (M-232)',
      () => {
        assert.equal(partial.stopped, 'UPSTREAM_503');
        assert.equal(partial.stoppedDetail.status, 503);
        assert.equal(partial.stoppedDetail.hops, 2);
        assert.equal(partial.stoppedDetail.calls, 1);
        assert.ok(/high demand/.test(partial.stoppedDetail.detail));
        assert.equal(partial.calls.length, 1);
        assert.equal(partial.calls[0].name, 'lyric_plan');
        const last = partial.history[partial.history.length - 1];
        assert.equal(last.role, 'model', 'the transcript is closed with a model-role note');
        assert.ok(/interrupted here — upstream 503/.test(last.parts[0].text));
        const prev = partial.history[partial.history.length - 2];
        assert.ok(
          prev.parts.some((p) => p.functionResponse),
          'after the kept function response'
        );
        assert.ok(
          hop1Err && hop1Err.status === 503,
          'a first-hop failure still throws, with its status'
        );
      }
    );
  })();
  await check(
    'chat.js hands the malformed hops and draft_carried out, and the battery rows bank them (M-221)',
    () => {
      const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
      assert.ok(
        /^\s+malformed: run\.malformed \?\? \[\],/m.test(chat),
        'the response carries malformed[]'
      );
      assert.ok(
        /^\s+draft_carried: c\.draft_carried \?\? false,/m.test(chat),
        'tools[] carries draft_carried'
      );
      const battery = readFileSync(
        new URL('../scripts/flash_battery.mjs', import.meta.url),
        'utf8'
      );
      assert.ok(
        /stopped_detail: p\.stopped_detail \?\? null,/.test(battery),
        'the row banks stopped_detail'
      );
      assert.ok(
        /malformed: Array\.isArray\(p\.malformed\) \? p\.malformed : null,/.test(battery),
        'the row banks the malformed hops'
      );
      assert.ok(/battery malformed hop/.test(battery), 'and prints each as an annotation');
      assert.ok(
        !/after the connector re-asks'/.test(battery),
        'the fail-fast reason no longer asserts a re-ask the deploy may not have'
      );
    }
  );
  // ── M-168's swerve (2026-09-02): an exit 2 carries the harness's own reason ──
  // Round 10's record holds two lyric_sweep calls and one lyric_plan call at
  // exit 2 with `error: null` and nothing else. The extractor reads the
  // harness's own `REFUSED — …` headline, and this pin reads that print
  // statement out of lyric_harness.py rather than trusting a fixture.
  await (async () => {
    let VI = null;
    try {
      ({ _verdictInternals: VI } = await import('./lyric_tools.js'));
    } catch {
      console.log('  --  refusal-headline check skipped (SDK not installed in-container)');
      return;
    }
    const { _agentInternals: AI } = await import('./gemini_agent.js');
    const harness = readFileSync(
      new URL('../lyric-harness/lyric_harness.py', import.meta.url),
      'utf8'
    );
    await check("the harness's refusal headline is the shape the connector extracts", () => {
      assert.ok(
        harness.includes('print(f"  REFUSED — {msg}")'),
        '`_refuse` prints `  REFUSED — {msg}` (the extractor is pinned to this line)'
      );
      const sweep =
        '  SWEEP: seeds 0..99 (100), form=song\n' +
        '    swept 100  planned 100  REFUSED by the planner 0  accepted 0 (0.0% of the planned)\n' +
        '  REFUSED — no seed in 0..99 satisfies every declared predicate\n' +
        '    100 seed(s) planned and none was kept, so the declaration is unreachable\n';
      assert.equal(
        VI.extractRefusal(sweep),
        'no seed in 0..99 satisfies every declared predicate',
        'the headline, not the counts line that also says REFUSED'
      );
      assert.equal(VI.extractRefusal('  PLAN: seed 31\n  fine\n'), null, 'a clean report has none');
      const v = VI.verdictOf({
        code: 2,
        stdout: sweep,
        stderr: '',
        lyric_result: machine([], {
          status: 'refused',
          refusal: 'no seed in 0..99 satisfies every declared predicate',
        }),
      });
      assert.equal(v.refusal, 'no seed in 0..99 satisfies every declared predicate');
      assert.ok(
        !('refusal' in VI.verdictOf({ code: 0, stdout: sweep, stderr: '' })),
        'only an exit 2 carries one — absent is not zero'
      );
      assert.equal(AI.loopFields(v).refusal, v.refusal, 'and the call record carries it');
      assert.equal(AI.loopFields({ exit_code: 0 }).refusal, null);
    });
  })();
  await check('runTurn reaches the model through the one systemInstruction builder', () => {
    // The classic defect is built-but-unreachable: a helper both halves above
    // pass while runTurn keeps a second, reminder-less spelling. Pin the
    // source: exactly one assignment, fed only by buildSystemInstruction.
    const src = readFileSync(new URL('./gemini_agent.js', import.meta.url), 'utf8');
    const assigns = src.match(/body\.systemInstruction\s*=\s*(\w+)/g) || [];
    assert.equal(assigns.length, 1, 'exactly one assignment site');
    assert.ok(
      /const si = buildSystemInstruction\(\s*surface,\s*lyr,\s*task,\s*limits\.maxSteps\s*\)/.test(
        src
      ),
      'and it is fed by the builder, per hop, from the live carried state'
    );
  });

  // ── M-197's open half: stale-brief pruning ───────────────────────────────
  // Every hop re-sends the transcript, and the transcript is mostly folded
  // lyric results the model already acted on (~20 KB a brief, ~45 KB a
  // grade report on the record; 395 KB by turn 4 of the battery, where the
  // $0.10 cap buys four hops). Pinned BY VALUE on a synthetic history: the
  // newest prior turn intact, an older folded lyric_revise brief stubbed to
  // its verdict fields, the recipe result untouched (the two families do
  // not touch), the newest result per lyric tool kept, every functionCall
  // still paired, bytes under the bound, and the pass idempotent.
  const { pruneHistory } = _agentInternals;
  const fold = (name, id, response) => ({
    role: 'user',
    parts: [{ functionResponse: { name, id, response } }],
  });
  const ask = (name, id) => ({ role: 'model', parts: [{ functionCall: { name, id } }] });
  const brief = (n) => ({
    presentation: `[AWAITING PROPOSAL — seed 16 — ${n} answer(s) on record]\n` + 'B'.repeat(20_000),
    verdict: {
      exit_code: 4,
      status: 'awaiting_proposal',
      kind: 'propose',
      loop_whole_flag_codes: ['TITLE_NOT_IN_HOOK'],
      answers_on_record: n,
    },
  });
  const history = [
    { role: 'user', parts: [{ text: `a song called ${TITLES[1]}, seed 16` }] },
    ask('start_recipe', 'c1'),
    fold('start_recipe', 'c1', { recipe: 'W'.repeat(3000), cards: [] }),
    ask('lyric_revise', 'c2'),
    fold('lyric_revise', 'c2', brief(0)),
    { role: 'model', parts: [{ text: LINES[11] }] },
    { role: 'user', parts: [{ text: 'CONTINUE' }] },
    ask('lyric_revise', 'c3'),
    fold('lyric_revise', 'c3', brief(1)),
    { role: 'model', parts: [{ text: LINES[12] }] },
  ];
  await check('pruning stubs an older folded brief and touches nothing it must not', () => {
    const before = JSON.stringify(history).length;
    const pruned = pruneHistory(history, { keepTurns: 1, maxBytes: 200_000 });
    assert.equal(pruned.length, history.length, 'no turn dropped under the bound');
    for (let i = 6; i < history.length; i++)
      assert.equal(pruned[i], history[i], `newest prior turn entry ${i} is the same object`);
    assert.equal(pruned[2], history[2], 'the recipe result is untouched');
    assert.equal(pruned[0], history[0], 'user text untouched');
    assert.equal(pruned[3], history[3], 'the functionCall untouched');
    const stub = pruned[4].parts[0].functionResponse;
    assert.equal(stub.name, 'lyric_revise');
    assert.equal(stub.id, 'c2', 'the call/response pairing survives');
    assert.deepEqual(stub.response, {
      pruned: stub.response.pruned,
      exit_code: 4,
      status: 'awaiting_proposal',
      kind: 'propose',
      loop_whole_flag_codes: ['TITLE_NOT_IN_HOOK'],
      answers_on_record: 0,
    });
    assert.ok(!('presentation' in stub.response), 'the answered brief is gone');
    assert.ok(
      pruned[8].parts[0].functionResponse.response.presentation.includes('AWAITING PROPOSAL'),
      'the pending question is verbatim'
    );
    const after = JSON.stringify(pruned).length;
    assert.ok(after < before - 19_000 && after < 200_000, `bytes ${before} -> ${after}`);
    assert.deepEqual(
      pruneHistory(pruned, { keepTurns: 1, maxBytes: 200_000 }),
      pruned,
      'idempotent: a stub stays a stub'
    );
    assert.equal(pruneHistory(history, { keepTurns: 2 }).length, history.length);
    assert.equal(pruneHistory(history, { keepTurns: 2 })[4], history[4], 'keepTurns=2 keeps both');
  });
  await check('the byte ceiling drops whole oldest turns, never the newest kept one', () => {
    const tight = pruneHistory(history, { keepTurns: 1, maxBytes: 1000 });
    assert.equal(tight[0].parts[0].text, 'CONTINUE', 'the oldest turn went first');
    assert.equal(tight.length, 4, 'the newest turn survives whole even over the bound');
    const src = readFileSync(new URL('./gemini_agent.js', import.meta.url), 'utf8');
    assert.ok(
      /const prior = limits\.pruneFolded\s*\?\s*pruneHistory\(history/.test(src),
      'wired at the one assembly site, behind the CHAT_PRUNE_FOLDED switch'
    );
    assert.ok(/CHAT_PRUNE_FOLDED'?\)? !== '0'/.test(src) || /CHAT_PRUNE_FOLDED !== '0'/.test(src));
  });
}

{
  // ── C11: what the per-turn spending limit buys ───────────────────────────
  // The live chat has no step limit, so the spending limit is the per-turn
  // ceiling. `turnBudget` derives what it buys from LIMITS + PRICING, with no
  // literal of its own. Pinned as a RELATION, not as a dollar figure: the cap
  // is the owner's to set, and this must keep holding when they set it.
  const {
    turnBudget,
    LIMITS: _L,
    PRICING,
    DEFAULT_MODEL,
    BYTES_PER_TOKEN,
    runTurn: _rt,
  } = await import('./gemini_agent.js');
  await check('turnBudget derives the per-hop cost from the declared coordinates alone', () => {
    const b = turnBudget();
    const price = PRICING[DEFAULT_MODEL];
    const expected =
      ((_L.pruneMaxBytes / BYTES_PER_TOKEN) * price.input + _L.maxOutputTokens * price.output) /
      1e6;
    assert.ok(Math.abs(b.perHopUsd - expected) < 1e-12, `${b.perHopUsd} vs ${expected}`);
    assert.equal(b.hopsAffordable, Math.floor(_L.maxTurnUsd / b.perHopUsd));
    assert.equal(_L.maxSteps, undefined, 'the live chat declares no step limit');
  });
  await check('an unpriced model refuses the arithmetic rather than returning a number', () => {
    assert.equal(turnBudget(_L, 'no-such-model'), null);
  });
  await check(
    'with no step limit, the spending limit is the per-turn ceiling it reports',
    async () => {
      const { chatCeilings } = await import('./chat.js');
      const c = chatCeilings().outerModelEstimate;
      assert.equal(c.perTurn, 'maxTurnUsd');
      for (const [name, bound] of Object.entries(c.perTurnBySurface ?? {}))
        assert.equal(bound, 'maxTurnUsd', `${name} surface`);
    }
  );
  await (async () => {
    // Drive a real turn into the cap in ONE hop. The prompt size is DERIVED
    // from the cap and the model's own input price, never typed: a literal
    // here is a fixture that depends on a number the owner sets, and this
    // check went red the moment they set it (`hops` came back 3 against a
    // typed 1 when the cap went $0.10 -> $2.50). Twice the cap's worth of
    // prompt trips it on the first hop whatever the cap is, so the check
    // keeps asking its own question — what the STOP carries — instead of
    // re-deriving the cap's arithmetic, which the checks above already pin.
    const _oneHopTokens = Math.ceil((2 * _L.maxTurnUsd * 1e6) / PRICING[DEFAULT_MODEL].input);
    const realFetch = globalThis.fetch;
    globalThis.fetch = async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        candidates: [
          { content: { parts: [{ functionCall: { name: 'lyric_types', args: { a: 'x' } } }] } },
        ],
        usageMetadata: {
          promptTokenCount: _oneHopTokens,
          candidatesTokenCount: 1,
          thoughtsTokenCount: 0,
        },
      }),
    });
    let run = null;
    try {
      run = await _rt({
        apiKey: 'k',
        surface: {
          instructions: '',
          declarations: [],
          workspaceTools: new Set(),
          stateTools: new Set(),
        },
        callTool: async () => ({ content: [{ type: 'text', text: 'ok' }] }),
        userText: 'hi',
      });
    } finally {
      globalThis.fetch = realFetch;
    }
    await check(
      'a turn stopped by the cap carries what it spent, the cap and the hops it took',
      () => {
        assert.equal(run.stopped, 'MAX_TURN_COST');
        const d = run.stoppedDetail;
        assert.ok(d, 'the stop is not a bare label');
        assert.ok(d.usd >= d.cap, `spent ${d.usd} against cap ${d.cap}`);
        assert.equal(d.cap, _L.maxTurnUsd);
        assert.equal(d.hops, 1, 'it bought one hop, the prompt being twice the cap');
        assert.equal(d.usd, run.cost, 'the tool admission stop reports total spending');
      }
    );
  })();
  await check('chat.js publishes the stop detail beside the stop reason', () => {
    const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
    assert.ok(
      /stopped_detail: run\.stoppedDetail \?\? null,/.test(chat),
      'the reply carries stopped_detail'
    );
  });
}

{
  // ── A RECIPE TURN ALWAYS ENDS WITH A RECIPE (owner report, 2026-09-26) ────
  // "Folk gospel with deep delta blues … brush-played snare" drew fourteen
  // tool chips — one search per descriptor, one hop each — and then "No
  // customized Rich recipe has been produced yet" beside "Stopped after the
  // maximum number of tool calls". Three repairs, each driven here against the
  // REAL recipe engine with a scripted model: the last hops of a recipe turn
  // may only finish it (mode ANY over start/edit/render, a STEP LIMIT note);
  // a turn a limit still ends without a recipe is finished by the server; and
  // several calls in one response are one hop. The owner then raised the
  // ceiling to 50 hops, and on 2026-09-28 removed it: the live chat declares
  // no step limit, so the finishing hops went with it. The server still
  // finishes a recipe turn that a limit ends — time, money, or a step count a
  // caller declares, as the scripted models below do, since they never stop.
  const {
    runTurn: _rt,
    LIMITS: _L,
    turnBudget: _tb,
    PRICING: _P,
    DEFAULT_MODEL: _DM,
    BYTES_PER_TOKEN: _BPT,
  } = await import('./gemini_agent.js');
  const { chatCeilings } = await import('./chat.js');
  const ENGINE = {
    start_recipe: E.startRecipe,
    edit_recipe: E.editRecipe,
    render_recipe: E.renderRecipe,
    search_catalog: E.searchCatalog,
    search_prefaces: E.searchPrefaces,
    get_instrument: E.getInstrument,
  };
  const recipeSurface = {
    instructions:
      '=== RECIPE TASK === Recording recipe instructions. === LYRICS TASK === Lyric instructions.',
    declarations: [...Object.keys(ENGINE), 'lyric_types'].map((name) => ({
      name,
      parameters: { type: 'object', properties: {} },
    })),
    workspaceTools: new Set(['edit_recipe', 'render_recipe']),
    stateTools: new Set(),
  };
  const ran = [];
  const engineTool = async (name, args) => {
    ran.push({ name, args });
    if (name === 'lyric_types') return { content: [{ type: 'text', text: 'types' }] };
    try {
      return { content: [{ type: 'text', text: JSON.stringify(ENGINE[name](args)) }] };
    } catch (err) {
      return { isError: true, content: [{ type: 'text', text: `Error: ${err.message}` }] };
    }
  };
  const BRIEF =
    'Folk gospel with deep delta blues and Appalachian bluegrass touches, emphasized pick and ' +
    'string transients, unhurried 7/8 sway, intimate low male voice with preacher-like hush, ' +
    'fingerpicked acoustic guitar, fiddle, and brush-played snare';
  const WORDS = [
    'folk gospel',
    'delta blues',
    'appalachian bluegrass',
    'preacher hush',
    'fingerpicked',
    'fiddle',
    'brush snare',
  ];
  const taskFor = (domain) => ({
    version: 2,
    domain,
    format: 'rich',
    maxChars: 1000,
    phase: domain === 'recipe' ? 'create' : 'edit',
    requiresCustomization: domain === 'recipe',
    brief: BRIEF,
    completedSteps: [],
    turns: 0,
  });
  const fcall = (name, args = {}, id) => ({ functionCall: { name, args, ...(id ? { id } : {}) } });
  // The step count these turns declare: a scripted model never stops calling
  // tools on its own, and the live chat declares none.
  const TURN_STEPS = 12;
  // A script returns the hop's parts, or `{ parts, finishReason }` for a hop
  // that ends on something other than STOP.
  const drive = async (script, { task = taskFor('recipe'), limits = {}, extra = {} } = {}) => {
    const requests = [];
    const realFetch = globalThis.fetch;
    globalThis.fetch = async (_url, init) => {
      const body = JSON.parse(init.body);
      requests.push(body);
      const said = script(body, requests.length - 1);
      const { parts, finishReason = 'STOP' } = Array.isArray(said) ? { parts: said } : said;
      return {
        ok: true,
        status: 200,
        json: async () => ({
          candidates: [{ content: { parts }, finishReason }],
          usageMetadata: { promptTokenCount: 10, candidatesTokenCount: 5, thoughtsTokenCount: 0 },
        }),
      };
    };
    ran.length = 0;
    try {
      const out = await _rt({
        apiKey: 'k',
        surface: recipeSurface,
        callTool: engineTool,
        userText: BRIEF,
        task,
        limits: { ..._L, maxTurnUsd: 0, maxSteps: TURN_STEPS, ...limits },
        ...extra,
      });
      return { out, requests, ran: [...ran] };
    } finally {
      globalThis.fetch = realFetch;
    }
  };
  const mode = (body) => body.toolConfig?.functionCallingConfig?.mode;
  const allowed = (body) => body.toolConfig?.functionCallingConfig?.allowedFunctionNames;
  const siText = (body) => body.systemInstruction?.parts?.[0]?.text || '';
  // The reported model's shape: one lookup a hop, never a start or an edit.
  const oneSearchAHop = (_body, hop) => [
    hop % 2
      ? fcall('search_prefaces', { query: WORDS[hop % WORDS.length] })
      : fcall('search_catalog', { query: WORDS[hop % WORDS.length] }),
  ];

  await check(
    'the live chat declares no tool-call limit on either surface (owner, 2026-09-28)',
    () => {
      assert.equal(_L.maxSteps, undefined, 'no step limit');
      assert.equal(_L.recipeFinishHops, undefined, 'and no finishing hops, which only served it');
    }
  );

  await check('turnBudget reports each surface on its own output budget', () => {
    const b = _tb();
    const price = _P[_DM];
    const hop = (tokens) => ((_L.pruneMaxBytes / _BPT) * price.input + tokens * price.output) / 1e6;
    const r = b.surfaces.recipe;
    const l = b.surfaces.lyrics;
    assert.equal(r.maxOutputTokens, _L.maxOutputTokens, 'a recipe hop requests the base budget');
    assert.equal(l.maxOutputTokens, _L.maxLyricOutputTokens, 'a lyric hop requests its own');
    assert.ok(Math.abs(r.perHopUsd - b.perHopUsd) < 1e-12, 'the base figures ARE the recipe hop');
    assert.ok(Math.abs(l.perHopUsd - hop(_L.maxLyricOutputTokens)) < 1e-12);
    for (const s of [r, l]) assert.equal(s.hopsAffordable, Math.floor(_L.maxTurnUsd / s.perHopUsd));
    const est = chatCeilings().outerModelEstimate;
    assert.deepEqual(
      est.perTurnBySurface,
      { recipe: 'maxTurnUsd', lyrics: 'maxTurnUsd' },
      '/chat/status names the spending limit as the per-turn ceiling on both surfaces'
    );
  });

  {
    // (a) THE REPORTED SHAPE: a model that only ever searches, to the cap.
    const { out, requests, ran: tools } = await drive(oneSearchAHop);
    await check('a search-only recipe turn still ends with a rendered recipe', () => {
      assert.equal(requests.length, TURN_STEPS, 'every declared hop was taken');
      assert.equal(out.stopped, 'MAX_STEPS');
      assert.notEqual(out.reply, 'No customized Rich recipe has been produced yet.');
      assert.equal(typeof out.reply, 'string');
      assert.ok(out.reply.length > 0 && out.reply.length <= 1000, `${out.reply.length} chars`);
      const last = out.calls.at(-1);
      assert.equal(last.name, 'start_recipe', 'no workspace existed, so the server seeded one');
      assert.equal(last.by_server, true, 'and the record says the server made that call');
      assert.equal(last.isError, false);
      assert.equal(last.recipe, out.reply, 'the reply IS the rendered recipe');
      assert.ok(Array.isArray(out.workspace?.cards) && out.workspace.cards.length > 0);
      assert.equal(out.task.customized, false, 'a seeded recipe is never reported as customized');
    });
    await check('the server seeds from the best tradition this turn’s own searches found', () => {
      const d = out.stoppedDetail;
      assert.equal(d.surface, 'recipe');
      assert.equal(d.hops, TURN_STEPS);
      assert.equal(d.maxSteps, TURN_STEPS);
      assert.equal(d.finish.by, 'server');
      assert.equal(d.finish.action, 'seed');
      assert.equal(d.finish.applied, false);
      const hits = out.calls
        .filter((c) => c.name === 'search_catalog' && !c.not_run && !c.by_server)
        .flatMap((c) => E.searchCatalog(c.args).items.filter((i) => i.type === 'tradition'));
      const top = Math.max(...hits.map((h) => h.matched));
      const chosen = hits.filter((h) => h.id === d.finish.tradition);
      assert.ok(chosen.length, `${d.finish.tradition} came from this turn's own results`);
      assert.equal(Math.max(...chosen.map((h) => h.matched)), top, 'and no hit ranked higher');
      assert.equal(
        out.reply,
        E.startRecipe({ traditions: [d.finish.tradition], format: 'rich', max_chars: 1000 }).recipe,
        'the same engine, format and ceiling a model call would have used'
      );
    });
    await check('the stop note says the recipe is what the limit reached, not "no recipe"', () => {
      const note = out.stoppedDetail.note;
      assert.match(note, /^Reached the step limit/);
      assert.match(note, /starting recipe/);
      assert.ok(note.includes(out.stoppedDetail.finish.tradition), 'it names what it seeded');
      assert.doesNotMatch(note, /no (customized )?recipe/i);
      const tail = out.history.at(-1);
      assert.equal(tail.role, 'model', 'the next turn’s model is told what the user received');
      assert.ok(tail.parts.some((p) => p.text?.includes(out.reply)));
    });
    await check('no hop is restricted: every hop is AUTO and every search ran', () => {
      requests.forEach((body, hop) => {
        assert.equal(mode(body), 'AUTO', `hop ${hop + 1}`);
        assert.equal(allowed(body), undefined);
        assert.doesNotMatch(siText(body), /STEP LIMIT/);
        const names = body.tools[0].functionDeclarations.map((d) => d.name);
        assert.ok(names.includes('search_catalog'), 'the declarations never shrink');
        assert.ok(!names.includes('lyric_types'), 'and stay inside the recipe task');
      });
      assert.ok(!out.calls.some((c) => c.not_run), 'no call was refused');
      const searches = tools.filter((t) => t.name.startsWith('search_')).length;
      assert.equal(searches, TURN_STEPS, "every hop's search reached the engine");
    });
  }

  {
    // (a2) A recipe was started, then the model only searched: the server
    // renders the workspace it reached and says no change was applied.
    const { out } = await drive((body, hop) =>
      hop === 0
        ? [fcall('start_recipe', { traditions: ['delta_blues'] })]
        : oneSearchAHop(body, hop)
    );
    await check(
      'a started-but-unedited turn is rendered as reached, and said to be unedited',
      () => {
        assert.equal(out.stopped, 'MAX_STEPS');
        const last = out.calls.at(-1);
        assert.equal(last.name, 'render_recipe');
        assert.equal(last.by_server, true);
        assert.equal(out.reply, last.recipe);
        assert.equal(
          out.reply,
          E.renderRecipe({ workspace: out.workspace, format: 'rich', max_chars: 1000 }).recipe
        );
        assert.equal(out.stoppedDetail.finish.action, 'render');
        assert.equal(out.stoppedDetail.finish.applied, false);
        assert.match(
          out.stoppedDetail.note,
          /^Reached the step limit before any change was applied/
        );
      }
    );
  }

  {
    // (b) SEVERAL CALLS IN ONE RESPONSE ARE ONE HOP, all of them executed.
    const brooding = E.searchPrefaces({ query: 'brooding' }).items[0].id;
    const {
      out,
      requests,
      ran: tools,
    } = await drive(
      (_body, hop) =>
        [
          [
            fcall('search_catalog', { query: 'delta blues' }, 'a'),
            fcall('search_catalog', { query: 'folk gospel' }, 'b'),
            fcall('search_prefaces', { query: 'brooding' }, 'c'),
            fcall('get_instrument', { id: 'fiddle', query: 'gut' }, 'd'),
          ],
          [fcall('start_recipe', { traditions: ['delta_blues'] })],
          [
            fcall('edit_recipe', {
              edits: [
                { action: 'set_preface', card: 'voice', preface: brooding },
                { action: 'add_instrument', instrument: 'fiddle' },
              ],
            }),
          ],
          [{ text: 'Here is your recipe.' }],
        ][hop]
    );
    await check('every call in one model response is executed in that one hop', () => {
      assert.equal(requests.length, 4, 'four lookups, a seed, an edit and the answer: 4 hops');
      assert.deepEqual(
        tools.slice(0, 4).map((t) => t.name),
        ['search_catalog', 'search_catalog', 'search_prefaces', 'get_instrument'],
        'all four lookups ran before the second request'
      );
      const answered = requests[1].contents.at(-1);
      assert.equal(answered.role, 'user');
      assert.deepEqual(
        answered.parts.map((p) => [p.functionResponse?.name, p.functionResponse?.id]),
        [
          ['search_catalog', 'a'],
          ['search_catalog', 'b'],
          ['search_prefaces', 'c'],
          ['get_instrument', 'd'],
        ],
        'and the next request carries all four answers in one turn, paired by id'
      );
      assert.ok(out.calls.slice(0, 4).every((c) => !c.isError && !c.not_run));
      assert.equal(out.stopped, null, 'a turn that finished on its own carries no stop');
      assert.equal(out.stoppedDetail, null);
      assert.equal(out.task.customized, true);
      assert.equal(out.reply, out.calls.at(-1).recipe);
    });
    await check('the recipe instructions state the hop budget the turn declares', () => {
      const text = siText(requests[0]);
      assert.match(
        text,
        /Hop budget: 12 \(limits\.maxSteps\); every call in one response runs in one hop\./
      );
      assert.ok(
        requests.every((b) => mode(b) === 'AUTO'),
        'every hop is AUTO'
      );
    });
  }

  {
    // OWNER-DIRECTED CONTRACT CHANGE (2026-09-26, "always return a recipe"):
    // a model that CHOSE to end in text without customizing used to get
    // "No customized Rich recipe has been produced yet." — that was pinned
    // here. It now gets the recipe the turn reached, with its own words kept
    // beside it and a stop that still says RECIPE_UNFINISHED.
    const { out } = await drive((_b, hop) =>
      hop === 0
        ? [fcall('start_recipe', { traditions: ['delta_blues'] })]
        : [{ text: 'Use the stock answer.' }]
    );
    await check('a voluntary end without an edit returns the starting recipe and its words', () => {
      assert.equal(out.stopped, 'RECIPE_UNFINISHED', 'still not a customized recipe');
      assert.notEqual(out.reply, 'No customized Rich recipe has been produced yet.');
      const last = out.calls.at(-1);
      assert.equal(last.name, 'render_recipe');
      assert.equal(last.by_server, true);
      assert.equal(out.reply, `Use the stock answer.\n\n${last.recipe}`);
      assert.equal(
        last.recipe,
        E.renderRecipe({ workspace: out.workspace, format: 'rich', max_chars: 1000 }).recipe
      );
      assert.deepEqual(out.stoppedDetail.finish, {
        by: 'server',
        action: 'render',
        applied: false,
        customized: false,
      });
      assert.match(out.stoppedDetail.note, /^The model answered before any change was applied/);
    });
  }

  {
    // (2) A model that asks a question before any recipe exists: the turn's
    // own search hit seeds the recipe so far, and the question is kept.
    const { out, requests } = await drive((_b, hop) =>
      hop === 0
        ? [fcall('search_catalog', { query: 'delta blues' })]
        : [{ text: 'Which fiddle — Appalachian or Cajun?' }]
    );
    await check(
      'a question before any recipe keeps the question and seeds the recipe so far',
      () => {
        assert.equal(out.stopped, 'RECIPE_UNFINISHED');
        const last = out.calls.at(-1);
        assert.equal(last.name, 'start_recipe');
        assert.equal(last.by_server, true);
        // Assert against the executed search, since new catalog labels can
        // change which equally scored tradition is returned first.
        const search = requests[1].contents
          .flatMap((c) => c.parts)
          .find((part) => part.functionResponse?.name === 'search_catalog')
          ?.functionResponse.response;
        const hits = search?.items?.filter((item) => item.type === 'tradition') ?? [];
        assert.ok(hits.length > 0, 'the executed search returned traditions to seed');
        const best = hits.reduce((first, hit) => (hit.matched > first.matched ? hit : first));
        assert.equal(out.stoppedDetail.finish.tradition, best.id);
        assert.deepEqual(last.args.traditions, [best.id]);
        assert.equal(out.reply, `Which fiddle — Appalachian or Cajun?\n\n${last.recipe}`);
        assert.match(out.stoppedDetail.note, /^The model answered before a recipe was started/);
        assert.ok(Array.isArray(out.workspace?.cards) && out.workspace.cards.length > 0);
      }
    );
  }

  {
    // (3) A FOLLOW-UP turn over a workspace an earlier turn customized: a text
    // answer returns that customized recipe with the words, and is complete.
    const brooding = E.searchPrefaces({ query: 'brooding' }).items[0].id;
    const seeded = E.startRecipe({ traditions: ['delta_blues'] });
    const edited = E.editRecipe({
      workspace: seeded.workspace,
      edits: [{ action: 'set_preface', card: 'voice', preface: brooding }],
    });
    const followUp = { ...taskFor('recipe'), customized: true, turns: 1 };
    const { out } = await drive(() => [{ text: 'Want more room on the fiddle?' }], {
      task: followUp,
      extra: { workspace: edited.workspace },
    });
    await check('a follow-up text answer returns the customized recipe beside the words', () => {
      assert.equal(out.stopped, null, 'a customized recipe plus an answer is a finished turn');
      assert.equal(out.stoppedDetail, null);
      assert.equal(out.reply, `Want more room on the fiddle?\n\n${edited.recipe}`);
      assert.equal(out.calls.at(-1).by_server, true);
      assert.equal(out.task.customized, true);
    });
    // …and the same workspace driven to the step limit with no edit THIS turn
    // says "no change this turn", not "the recipe so far" as if it had one.
    const { out: capped } = await drive(oneSearchAHop, {
      task: { ...followUp },
      limits: { maxSteps: 4 },
      extra: { workspace: edited.workspace },
    });
    await check('applied reflects this turn’s edits, not an earlier turn’s', () => {
      assert.equal(capped.stopped, 'MAX_STEPS');
      assert.equal(capped.reply, edited.recipe);
      assert.equal(capped.stoppedDetail.finish.applied, false);
      assert.equal(capped.stoppedDetail.finish.customized, true);
      assert.equal(
        capped.stoppedDetail.note,
        'Reached the step limit — no change was applied this turn; this is the recipe so far; ask again for the changes you want.'
      );
    });
  }

  {
    // Only a turn with NO workspace and NO search hit ends without a recipe,
    // and then the model's own words are the reply, never the stock string.
    const { out } = await drive(() => [{ text: 'What style should it be?' }]);
    await check('nothing to make: the model’s words stand and no recipe is invented', () => {
      assert.equal(out.stopped, 'RECIPE_UNFINISHED');
      assert.equal(out.reply, 'What style should it be?');
      assert.ok(!out.calls.some((c) => c.by_server));
      assert.equal(out.workspace, null);
    });
  }

  {
    // The wall clock and the day's budget end a turn too; the render is local
    // and unbilled, so both are finished like the step limit.
    let now = 0;
    const wall = 60_000;
    const walled = await drive(
      (_body, hop) => {
        if (hop > 0) throw new Error('no second hop may start past the wall');
        return [fcall('search_catalog', { query: 'delta blues' })];
      },
      {
        limits: { maxTurnMs: wall },
        extra: {
          clock: () => now,
          callTool: async (name, args, options) => {
            const r = await engineTool(name, args);
            if (name === 'search_catalog') now = wall + 1;
            else assert.equal(options.signal.aborted, false, 'the finish has a live signal');
            return r;
          },
        },
      }
    );
    await check('a turn the wall clock ended still returns the recipe it can make', () => {
      const { out } = walled;
      assert.equal(out.stopped, 'MAX_TURN_MS');
      assert.equal(out.calls.at(-1).by_server, true);
      assert.equal(out.calls.at(-1).name, 'start_recipe');
      assert.equal(out.reply, out.calls.at(-1).recipe);
      assert.match(out.stoppedDetail.note, /^Reached this turn's time limit before a recipe/);
    });
    let reserved = 0;
    const budgeted = await drive(
      (body, hop) =>
        hop === 0
          ? [fcall('start_recipe', { traditions: ['delta_blues'] })]
          : oneSearchAHop(body, hop),
      {
        extra: {
          budget: {
            reserve() {
              if (++reserved > 2)
                throw Object.assign(new Error('day spent'), { code: 'DAILY_BUDGET' });
              return 'r';
            },
            settle() {},
            snapshot: () => ({ usd: 0, reservedUsd: 0, unknownUsd: 0 }),
          },
        },
      }
    );
    await check('a turn the day’s budget ended still returns the recipe so far', () => {
      const { out, requests } = budgeted;
      assert.equal(requests.length, 2);
      assert.equal(out.stopped, 'DAILY_BUDGET');
      assert.equal(out.calls.at(-1).name, 'render_recipe');
      assert.equal(out.calls.at(-1).by_server, true);
      assert.equal(out.reply, out.calls.at(-1).recipe);
      assert.match(out.stoppedDetail.note, /^Reached today's spending limit before any change/);
    });
  }

  {
    // (c) THE LYRICS SURFACE: a declared step count ends the turn, and none of
    // the recipe finish applies — no restricted hop, no note, no server call.
    for (const task of [taskFor('lyrics'), null]) {
      const { out, requests } = await drive(() => [fcall('lyric_types', { a: 'x' })], { task });
      await check(
        `${task ? 'a lyrics' : 'an untasked'} turn stops at a declared ${TURN_STEPS} with MAX_STEPS`,
        () => {
          assert.equal(requests.length, TURN_STEPS);
          assert.equal(out.stopped, 'MAX_STEPS');
          assert.equal(out.stoppedDetail, null, 'the lyric stop carries no recipe finish');
          assert.ok(requests.every((b) => mode(b) === 'AUTO' && allowed(b) === undefined));
          assert.ok(requests.every((b) => !/STEP LIMIT/.test(siText(b))));
          assert.ok(!out.calls.some((c) => c.by_server || c.not_run));
          assert.equal(out.calls.length, TURN_STEPS);
          if (task) assert.equal(out.reply, 'This song has no certified final deliverable yet.');
        }
      );
    }
  }
}

{
  // M-159: battery round 4 died in ITS OWN CLIENT. Node's fetch() carries
  // undici's default 300s headers timeout, which nothing declared; a
  // legitimate /chat turn (grade ~90s + revise ~80-205s in one response)
  // outlived it, and the unhandled rejection crashed the run with zero rows
  // recorded. Two properties pinned: the driver's patience DERIVES from the
  // server's own declared budget, and a transport failure is a RECORDED
  // outcome, never a crash.
  const bat = readFileSync(new URL('../scripts/flash_battery.mjs', import.meta.url), 'utf8');
  await check(
    'the battery client derives its deadline instead of inheriting a fetch default',
    async () => {
      // Comments are stripped first: the file's own account of the defect says
      // "fetch()", and a pin defeated by its documentation is the
      // test_declared_inputs lesson repeated.
      const code = bat.replace(/^\s*\/\/.*$/gm, '');
      assert.ok(
        !/\bfetch\s*\(/.test(code),
        'no call to global fetch — its undeclared 300s headers default is the defect'
      );
      // M-258: the wall plus ONE tool budget, under the edge's hundred minutes.
      assert.ok(
        /TURN_DEADLINE_MS = MAX_TURN_MS \+ TOOL_TIMEOUT_MS/.test(code),
        "the deadline is the server's turn wall plus one tool budget in flight"
      );
      assert.ok(
        /CHAT_TOOL_TIMEOUT_MS/.test(code) && /maxTurnMs/.test(code),
        'and both factors are read from where they are declared, never respelled'
      );
      {
        const { LIMITS: L } = await import('./gemini_agent.js');
        const toolMs = Number(
          JSON.parse(readFileSync(new URL('./production-config.json', import.meta.url), 'utf8'))
            .environment.CHAT_TOOL_TIMEOUT_MS
        );
        assert.ok(
          L.maxTurnMs + toolMs < 6_000_000,
          'wall + one budget sits under the 524 at 100 min'
        );
        assert.ok(L.maxTurnMs >= 4 * toolMs, 'and the wall still holds several full kitchen runs');
      }
      assert.ok(
        /production-config\.json/.test(code),
        'the per-call factor comes from the production configuration consumed by deployment'
      );
    }
  );
  await check('the battery socket keeps the NAT awake while the server computes', () => {
    // M-160: round 5's turn 0 was RESET at 272.7s where round 3's answered at
    // 214s — the bracket contains the 240s idle-flow timeout of the runners'
    // own NAT, and a /chat turn moves no bytes while the server grades. The
    // probes are the fix the CLIENT can make; the pin is that they exist and
    // ride the request socket.
    assert.ok(
      /req\.on\('socket', \(socket\) => socket\.setKeepAlive\(true, KEEPALIVE_PROBE_MS\)\)/.test(
        bat
      ),
      'keep-alive probes are armed on the request socket'
    );
    assert.ok(
      /KEEPALIVE_PROBE_MS = NAT_IDLE_FLOOR_MS \/ 10/.test(bat),
      'and the cadence derives from the documented idle floor, not a bare number'
    );
  });
  await check(
    'the battery finishes only on exit 0 — a parked exit 3 is declined and continued',
    () => {
      // M-163 (owner's order): round 6 parked at exit 3 — NO_PROGRESS, twelve
      // lines still flagged — and the driver hung up as if the song were done.
      // Only exit 0 finishes a song now; the driver's user-role reply declines
      // the parked draft and asks the loop to keep revising. Comments stripped
      // for the same reason as the fetch pin above.
      const code = bat.replace(/^\s*\/\/.*$/gm, '');
      assert.ok(
        /completion = completedArtifact\(p, r.status\)/.test(code),
        'only the latest exact delivered artifact certifies completion'
      );
      assert.ok(
        !/sawStop = c\.exit_code/.test(code),
        'the old exit-0-or-3 finish assignment is gone'
      );
      assert.ok(
        /parkedLastTurn\s*\?\s*PARKED_CONTINUE\s*:\s*CONTINUE/.test(code),
        'a parked turn is answered with the decline-and-continue message'
      );
    }
  );
  await check("the deployment's transient answers earn the bounded logged backoff", () => {
    // M-164: round 7's turn 0 got chat.js's catch-all 502 ("The engine could
    // not answer that one") at 236s — the turn's upstream died past the
    // server's own single 5xx retry, the turn's work was thrown away, and the
    // driver treated it as fatal. The carried envelope is intact on a 502, so
    // it takes the same bounded, logged retry 429/503 always did.
    assert.ok(
      /r\.status === 429 \|\| r\.status === 502 \|\| r\.status === 503/.test(bat),
      '429, 502 and 503 all take the bounded retry path'
    );
  });
  await check(
    "the spend pins state the owner's ruling, and the day derives its own turn count (M-215)",
    () => {
      // Round 10's turns 0 and 4 stopped MAX_TURN_COST under a $0.10 pin while
      // mcp/gemini_agent.js's default and BACKLOG's OWNER rows said $2.50 and
      // $25 (M-197, 2026-09-02). Env wins over a default, so what deploys is
      // the pin — and no test read the pin. Three reviewers found it the same
      // afternoon from the same evidence. Pinned like CHAT_TOOL_TIMEOUT_MS:
      // the yaml value equals the code's default, so the two cannot drift.
      const yaml = readFileSync(new URL('../render.yaml', import.meta.url), 'utf8');
      const agent = readFileSync(new URL('./gemini_agent.js', import.meta.url), 'utf8');
      const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
      const turn = /key: CHAT_MAX_TURN_USD\s+value: '([\d.]+)'/.exec(yaml);
      const day = /key: CHAT_DAILY_USD\s+value: '([\d.]+)'/.exec(yaml);
      assert.ok(turn && day, 'render.yaml pins both dollar ceilings');
      const turnDefault =
        /maxTurnUsd:[\s\S]*?\? Number\(process\.env\.CHAT_MAX_TURN_USD\)\s*:\s*([\d.]+)/.exec(
          agent
        );
      const dayDefault = /const DAILY_USD = num\('CHAT_DAILY_USD', ([\d.]+)\)/.exec(chat);
      assert.ok(turnDefault && dayDefault, 'the code declares a default for each');
      assert.equal(
        Number(turn[1]),
        Number(turnDefault[1]),
        "the turn pin is the code's $2.50, not the old $0.10"
      );
      assert.equal(
        Number(day[1]),
        Number(dayDefault[1]),
        "the day pin is the code's $25, not the old $2"
      );
      assert.ok(
        !/^\s+- key: CHAT_MAX_TURNS_PER_DAY/m.test(yaml),
        "the turn-count ceiling is DERIVED from the day (chat.js) and not pinned to the old day's 400"
      );
    }
  );
  await check(
    'every lyric verdict says which path answered, how long it took, and what the run disclosed (M-216)',
    async () => {
      // Ten battery rounds could not say whether the deployed box answered
      // warm or cold, and a turn's harness time was never separable from the
      // model's (M-170). `runVerb` stamps path and ms on the result, verdictOf
      // carries them with the replay memo's tally, the stale-answer count and
      // the plan's line count, and loopFields puts all of them in the tool row.
      const { _workerInternals: WK, _verdictInternals: VI } = await import('./lyric_tools.js');
      const { verdictOf } = VI;
      const { _agentInternals: AG } = await import('./gemini_agent.js');
      const v = verdictOf({
        code: 0,
        stdout: '  REPLAY MEMO: cold — 0 of 2 grading call(s) answered',
        stderr: '',
        path: 'warm',
        ms: 1234,
        lyric_result: machine([], {
          memo_state: 'cold',
          memo_hit: 0,
          memo_asked: 2,
          stale_answers: 0,
        }),
      });
      assert.equal(v.path, 'warm');
      assert.equal(v.ms, 1234);
      assert.equal(v.memo_state, 'cold');
      const row = AG.loopFields(v);
      assert.equal(row.path, 'warm');
      assert.equal(row.ms, 1234);
      assert.equal(row.memo_hit, 0);
      assert.equal(row.stale_answers, 0);
      assert.equal(row.plan_lines, null);
      const cold = await WK.runCold(SCREEN_A);
      assert.ok(typeof cold.stdout === 'string', 'the cold path still answers');
      const src = readFileSync(new URL('./python_bridge.js', import.meta.url), 'utf8');
      assert.ok(
        /stamp\(await warm\(args, options\), 'warm'\)/.test(src) &&
          /stamp\(await cold\(args, options\), 'cold-fallback'\)/.test(src) &&
          /stamp\(await cold\(args, options\), 'cold'\)/.test(src) &&
          /stamp\(failure\(args, error\), 'killed'\)/.test(src),
        'runVerb names all four paths'
      );
      assert.ok(
        /console\.error\([\s\S]*warm worker unavailable/.test(src),
        'a fallback to cold is LOGGED, never silent'
      );
      assert.ok(/console\.error\([\s\S]*warm worker exited/.test(src), 'a worker death is LOGGED');
    }
  );
  await check(
    'one tool budget, five readers — the pin, the default, the client clock, the kill, the live test clock',
    () => {
      // M-165: round 8's turn 8 was EIGHT consecutive lyric_revise exit -1,
      // 25.6 minutes, MAX_TURN_COST — the 180s subprocess kill sat UNDER the
      // 240s the chat client was still willing to wait, and the deferred
      // replay (~34s base, ~15s per folded answer, measured) legitimately
      // outlives 180s past ~10 answers. One definition now: budget.js derives
      // the default, render.yaml pins what deploys, and both clocks read it.
      const budget = readFileSync(new URL('./budget.js', import.meta.url), 'utf8');
      const m = /DEFAULT_TOOL_BUDGET_MS = ([\d_]+)/.exec(budget);
      assert.ok(m, 'budget.js declares the derived default');
      const def = Number(m[1].replace(/_/g, ''));
      const yaml = readFileSync(new URL('../render.yaml', import.meta.url), 'utf8');
      const y = /key: CHAT_TOOL_TIMEOUT_MS\s+value: '(\d+)'/.exec(yaml);
      assert.ok(
        y,
        'render.yaml pins the deployed value — the battery derives its deadline from it'
      );
      assert.equal(Number(y[1]), def, 'the pin and the default are one value, not two spellings');
      const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
      assert.ok(/TOOL_TIMEOUT_MS = TOOL_BUDGET_MS/.test(chat), 'chat.js reads the shared budget');
      assert.ok(
        !/num\('CHAT_TOOL_TIMEOUT_MS'/.test(chat),
        'and no longer holds its own spelling of it'
      );
      const lt = readFileSync(new URL('./lyric_tools.js', import.meta.url), 'utf8');
      assert.ok(
        /SUBPROCESS_TIMEOUT_MS = TOOL_BUDGET_MS/.test(lt),
        'the subprocess kill is the same budget — no wall under the caller declared patience'
      );
      // M-218: this file's OWN live clock was the fifth spelling — 300s,
      // under the 600s kill — and lost a coin flip to runner speed.
      const self = readFileSync(new URL('./test.mjs', import.meta.url), 'utf8');
      assert.ok(
        /const LIVE_OPTS = \{ timeout: TOOL_BUDGET_MS \+ LIVE_MARGIN_MS \}/.test(self),
        "the live checks' clock is the budget plus a margin, not a fifth literal"
      );
      assert.ok(
        !/timeout: 300_0{3}\b/.test(self), // spelled so this regex is not its own match
        'and the old 300s spelling is gone from the live path'
      );
    }
  );
  await check("the loop's own record of a run survives every layer to the transcript", async () => {
    const { _verdictInternals: VI } = await import('./lyric_tools.js');
    // M-169: revise_loop computes stop_reason / rounds / unresolved, the finish
    // verb prints all three in its [FINISHED …] stamp, and until this check
    // every layer above dropped them — so the battery transcript could say a
    // call exited 3 and not whether 8 rounds closed nineteen lines or none.
    // Round 10 was diagnosed off a stamp the MODEL retyped into its reply,
    // which is the measured thing reporting its own measurement.
    const lt = readFileSync(new URL('./lyric_tools.js', import.meta.url), 'utf8');
    assert.ok(
      !/function extractLoopRecord/.test(lt),
      'no prose extractor stands in for the record'
    );
    assert.ok(
      /v\.loop_stop_reason = record\.stop_reason/.test(lt),
      'the authenticated machine record carries the stop reason'
    );
    const record = VI.verdictOf({
      code: 3,
      stdout: '[FINISHED — seed 9 — exit 0 — SUCCESS after 0 round(s)]',
      lyric_result: machine([], {
        status: 'finished',
        stop_reason: 'NO_PROGRESS',
        rounds: 2,
        unresolved_lines: [2],
        whole_flags: ['TITLE_NOT_IN_HOOK'],
      }),
    });
    assert.equal(record.loop_stop_reason, 'NO_PROGRESS');
    assert.equal(record.loop_rounds, 2);
    assert.deepEqual(record.loop_unresolved_lines, [2]);
    assert.deepEqual(record.loop_whole_flag_codes, ['TITLE_NOT_IN_HOOK']);
    const ga = readFileSync(new URL('./gemini_agent.js', import.meta.url), 'utf8');
    assert.ok(
      /loop_stop_reason:/.test(ga) && /answers_on_record:/.test(ga),
      'the call record carries it'
    );
    const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
    assert.ok(
      /loop_rounds: c\.loop_rounds/.test(chat) && /loop_unresolved: c\.loop_unresolved/.test(chat),
      'and the /chat response exposes it — the battery records this array verbatim'
    );
    const bat = readFileSync(new URL('../scripts/flash_battery.mjs', import.meta.url), 'utf8');
    assert.ok(/loop_ladder: loopLadder/.test(bat), 'and the transcript banks the ladder');
  });
  await check('an unstopped call contributes no loop row — absent is not zero', () => {
    // Doctrine 20 at the record's edge: a SUSPENDED call (exit 4) has reached no
    // stop condition, so it HAS no stop reason and no round count. A zero there
    // would read as a loop that ran and did nothing.
    const bat = readFileSync(new URL('../scripts/flash_battery.mjs', import.meta.url), 'utf8');
    assert.ok(
      /typeof c\.loop_rounds === 'number' && c\.loop_stop_reason/.test(bat),
      'the ladder row is gated on the record existing, not defaulted'
    );
    const lt = readFileSync(new URL('./lyric_tools.js', import.meta.url), 'utf8');
    assert.ok(
      /if \(record\.status === 'finished'\)/.test(lt),
      'and the verdict adds stop fields only from the authenticated finished result'
    );
  });
  await check(
    'the replay memo holds as many runs as the chat layer can have — one figure, not two spellings',
    () => {
      // M-167: quality/replay_memo.py's RUNS_HELD is DERIVED from chat.js's
      // CHAT_CONCURRENCY default — 2 conversations x (live + superseded) — and
      // restates it rather than importing it, because the harness imports
      // nothing from mcp/ (the dependency runs the other way). This check is
      // the agreement the module's own comment promises: move the concurrency
      // default and this goes red instead of the memo silently evicting live
      // runs mid-conversation.
      const rm = readFileSync(
        new URL('../lyric-harness/quality/replay_memo.py', import.meta.url),
        'utf8'
      );
      const m = /RUNS_HELD = (\d+) \* (\d+)/.exec(rm);
      assert.ok(m, 'replay_memo.py derives RUNS_HELD as a product, never a bare figure');
      const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
      const c = /num\('CHAT_CONCURRENCY', (\d+)\)/.exec(chat);
      assert.ok(c, "chat.js declares the concurrency default the memo's first factor restates");
      assert.equal(
        Number(m[1]),
        Number(c[1]),
        "the memo's conversations factor IS the chat concurrency default"
      );
      assert.equal(
        Number(m[2]),
        2,
        'and the second factor is live + superseded — two states per conversation, not a tunable'
      );
    }
  );
  await check('a verb that outlives the budget is not re-run cold on the serial queue', () => {
    // The cold fallback exists for a DEAD worker (crash, corruption): one
    // slow answer, identical semantics. A TIMED-OUT call already proved it
    // outlives the whole budget, so a cold re-run would hold the serial
    // queue for a SECOND whole budget to earn the same -1 — the double
    // block round 8 paid eight times over (M-165).
    const lt = readFileSync(new URL('./lyric_tools.js', import.meta.url), 'utf8');
    assert.ok(/bridge\.runVerb\(/.test(lt), 'the tools use the shared execution bridge');
    const execution = readFileSync(new URL('./python_bridge.js', import.meta.url), 'utf8');
    assert.ok(
      /kitchen\s*\|\|\s*error\.timedOut\s*\|\|\s*error\.cancelled/.test(execution),
      'side effects, timeouts and cancellation never enter cold replay'
    );
    // Runtime counterexamples and positive controls, including a crash after
    // completed work, are executed by test_python_bridge.mjs in the same gate.
  });
  await check('the image ships every tracked runtime file under mcp/ — the worker included', () => {
    // M-187: mcp/Dockerfile:20 read `COPY mcp/*.js ./mcp/`, and mcp/worker.py —
    // the warm process `_spawnWorker` starts — is not a .js file, so every
    // image Render built between M-155 (2026-08-29) and 2026-09-01 lacked it.
    // The connector's own design hid that: a spawn that fails is the cold
    // execFile with byte-identical output ~20 ms later, so production served
    // every verb cold, the M-167 replay memo never engaged, and nothing went
    // red — M-170's audit found the line by reading it. A glob is a list
    // nobody re-reads when a file joins, so the list is re-derived from git on
    // every run and matched against the Dockerfile's own COPY set, with the
    // WORKDIR in force at each line resolved: a file has to land where
    // lyric_tools.js looks for it (/app/mcp), not merely somewhere in the
    // image. NOT_SHIPPED declares each tracked file the image is right to
    // omit, with its reason; a tracked file neither copied nor declared fails
    // here by name, and so does a declared file the Dockerfile copies anyway.
    //
    // EMPIRICALLY VERIFIED 2026-09-01: run against the pre-fix Dockerfile this
    // check failed with `tracked under mcp/, in no COPY and not in
    // NOT_SHIPPED: mcp/worker.py`; the planted mutant at the end IS that
    // Dockerfile (the worker's COPY line removed) and must keep saying so.
    const NOT_SHIPPED = {
      'mcp/Dockerfile': 'the build recipe — docker reads it, the server never does',
      'mcp/README.md': 'documentation',
      'mcp/PRIVACY.md': 'documentation',
      'mcp/test.mjs': 'this suite — CI runs it against the tree; the image runs server_http.js',
      'mcp/test_continuation_audit.mjs':
        'real local worker continuation regression suite, executed by CI',
      'mcp/test_spend_store.mjs': 'shared corrupt-spend assertion and isolated fault runner',
      'mcp/test_run_ledger.mjs':
        'offline run ledger regressions (stale and moved-past continuations)',
      'mcp/test_p2_role_admission.mjs': 'offline P2 role-admission regressions, executed by CI',
      'mcp/test_paid_budget.mjs': 'offline shared spending admission regressions',
      'mcp/test_python_bridge.mjs': 'offline worker lifecycle regressions',
      'mcp/test_reader_job_store.mjs': 'offline durable Library reader job regressions',
      'mcp/test_library_store_loader.mjs':
        'offline shared-load, retry and store cleanup regressions',
      'mcp/test_library_search.mjs': 'offline Library search store, engine and route regressions',
      'mcp/test_library_search_parity.mjs':
        'replays the Worker search goldens against a built store (library-parity.yml)',
      'mcp/test_reader_store_gzip.mjs': 'offline gzip storage and rollback regressions',
      'mcp/test_reader_store_bounds.mjs':
        'offline bounded reader-store maintenance and quiescent usage regressions',
      'mcp/test_library_viewer_routes.mjs':
        'offline Library viewer route, cookie, isolation and limit regressions',
      'mcp/test_library_exports.mjs':
        'offline Library selection-export store, route and limit regressions',
      'mcp/test_library_exports_parity.mjs':
        'replays the Worker export goldens against a built export store (library-parity.yml)',
      'mcp/test_library_fixtures.mjs': 'shared offline Library export test fixtures',
      'mcp/test_library_corpus.mjs':
        'offline Library corpus-package route, range, limit and stream-guard regressions',
      'mcp/test_reader_client.mjs': 'offline signed Library reader route and scheduler regressions',
      'mcp/test_reader_integration.mjs':
        'local catalog Library reader interruption/resume regressions',
      'mcp/test_lookup_queue.mjs': 'offline lookup-does-not-queue-behind-a-grade regression',
      'mcp/test_lyric_state.mjs': 'offline lyric state and SDK regressions',
      'mcp/test_turn_lifecycle.mjs': 'offline chat lifetime and signed continuation regressions',
      'mcp/test_battery_lifecycle.mjs': 'offline real battery transport regressions',
      'mcp/fixtures/wall_nested_replay.json':
        'offline recorded checkpoint replay fixture consumed only by tests',
      'mcp/test_battery_archive.mjs': 'offline authenticated recovery archive regressions',
      'mcp/test_battery_storage.mjs': 'offline bounded battery journal and admission regressions',
      'mcp/test_battery_repairs.mjs':
        'offline verifier application receipt and deduplication regressions',
      'mcp/test_kitchen_repairs.mjs':
        'localhost HTTP kitchen repair and durable receipt integration regressions',
      'mcp/test_job_store.mjs': 'offline durable recovery regressions',
      'mcp/test_chat_production.mjs': 'offline authoritative delivery and task routing regressions',
      'mcp/test_review_only.mjs':
        'offline check-only chat and page regressions; CI supplies the browser and source tree',
      'mcp/test_revise_repeat_guard.mjs':
        'offline repeated-revise guard and writer-dispatch count regressions',
      'mcp/test_revise_kitchen_finished.mjs':
        'localhost HTTP repeat-guard regressions on the real kitchen with a stub writer',
      'mcp/test_review_mandate.mjs':
        'localhost HTTP review-mode mandate and bound regressions on the real kitchen',
      'mcp/test_lyrics_evidence_binding.mjs':
        'offline authenticated evidence-binding regression suite, not a production entry point',
      'mcp/test_catalog_form_creation.mjs':
        'offline public-session creation and replay regressions for catalog forms',
      'mcp/test_song_form_check.mjs':
        'offline writing checks and revision regressions for catalog declarations',
      'mcp/test_song_form_recovery.mjs':
        'offline recovery of catalog-form observations from pasted lyrics',
      'mcp/test_connector_contracts.mjs': 'offline connector and release contract regressions',
      'mcp/test_verdict_view.mjs': 'offline regressions for the session short verdict',
      'mcp/test_lexicon_basis.mjs':
        'offline and live-harness regressions for the lexicon supplement version a run reads',
      'mcp/test_connector_http.mjs': 'offline public HTTP and Origin regressions',
      'mcp/test_chatgpt.mjs': 'offline ChatGPT session adapter regressions',
      'mcp/test_chatgpt_harness.mjs':
        'session adapter regressions that drive the real lyric harness, executed by CI',
      'mcp/test_chatgpt_revise.mjs':
        'session adapter revise-loop regressions on the real lyric harness, executed by CI',
      'mcp/test_chatgpt_parked.mjs':
        'session adapter parked-song continuation on the real lyric harness, executed by CI',
      'mcp/test_release_gates.mjs': 'offline verified CI and battery acceptance regressions',
      'mcp/test_run_continuation.mjs': 'offline real run continuation regressions',
      'mcp/test_deferred_continuation.mjs': 'real deferred provider recovery regression',
      'mcp/test_state_codec.mjs': 'offline portable state codec regressions',
      'mcp/test_meter_admission.mjs':
        'offline recognition-cap admission regressions on every path (#677 W5)',
      'mcp/test_function_disclosure_identity.mjs':
        'offline function disclosure identity, plan-to-grade and released-runtime recovery regressions',
      'mcp/test_runtime_assets.mjs': 'offline immutable runtime asset inventory regressions',
      'mcp/test_lyric_workflow.mjs':
        'offline lyrics creation order and task authorization regressions',
      'mcp/test_short_line.mjs':
        'short-line flag and revise regressions through the connector, on the real lyric harness, executed by CI',
      'mcp/test_creation_next.mjs':
        'creation-order NEXT derivation regressions, offline and on the real lyric harness, executed by CI',
      'mcp/test_statements.mjs':
        'new-song statement gate and plan statements regressions, offline and on the real lyric harness, executed by CI',
      'mcp/statement_fixture.mjs': 'test fixture: sweep arguments that state every new-song thing',
      'mcp/corpus_lines.mjs':
        'test helper: draws sung lines by seed from lyric-harness/corpus/ for the connector tests; the server never reads the corpus',
      'mcp/kitchen_fixture.mjs':
        'test helper: the kitchen-repair fixture both kitchen tests draw and choose on the real engine',
      'mcp/rhyme_answer_fixture.mjs':
        'test helper: the four-line kitchen fixture the lyric-state and pronunciation-checkpoint tests draw and choose on the real engine',
      'mcp/joined_line_fixture.mjs':
        'test helper: the drawn lines the two pronunciation tests number under v1 and v2',
      'mcp/form_words_fixture.mjs':
        'test helper: the drawn rhyme, meter and word-role words the catalog song-form tests set in their drafts',
      'mcp/test_creation_attempts.mjs':
        'offline regressions for refusals after a screen or grade that left no receipt',
      'mcp/test_status_census.mjs':
        'status census: every lyric result says who acts next, as a table and on the real raw engine',
      'mcp/test_refusal_promise.mjs':
        'offline table holding every session refusal to naming the call that works',
      'mcp/test_parked_lines.mjs':
        'offline regressions holding a parked rewrite to the lines that can fix it',
      'mcp/test_brief_ledger.mjs': 'offline brief-provenance store regressions (#665)',
      'mcp/test_brief_gate.mjs':
        'brief-provenance gate on the real lyric harness, executed by CI (#665)',
      'mcp/test_flag_free_messages.mjs':
        'offline gate: a message a connector verb can send names fields, not flags',
      'mcp/test_pronunciation_choices.mjs': 'offline occurrence pronunciation contract regressions',
      'mcp/test_pronunciation_native.mjs':
        'offline real native pronunciation continuation regressions',
      'mcp/test_pronunciation_checkpoint.mjs':
        'localhost fixture pronunciation checkpoint regressions',
      'mcp/test_session_repairs.mjs': 'offline session workflow and Rich rendering regressions',
      'mcp/test_session_coverage_ids.mjs':
        'offline duplicate-coverage-id session regressions on the real lyric harness',
      'mcp/test_prompt_provenance.mjs':
        'what every surface sends a model, held to a provenance contract (#671), executed by CI (test:connector:live)',
      'mcp/fixtures/model_visible_provenance.json':
        'the reviewed provenance rows read only by test_prompt_provenance.mjs',
      'mcp/test_high_report.mjs':
        'native connector regressions for the high-severity report repairs, executed by CI (test:connector:live)',
      'mcp/test_loop_redesign.mjs':
        'the revise-loop redesign at the connector (seal, fold, cursor_stripped), executed by CI (test:connector:live)',
      'mcp/test_resume_stopped.mjs':
        'shared test helper: resumes a safe-point stop (exit 5) for test.mjs, test_run_continuation.mjs and test_loop_redesign.mjs',
      'mcp/IMAGE_RELEASE.md': 'immutable image promotion operator documentation',
      'mcp/LYRICS_RUNTIME.md': 'operator documentation',
      'mcp/READER_RUNTIME.md': 'Library reader operator documentation',
      'mcp/BATTERY_RECOVERY.md': 'battery recovery operator documentation',
      'mcp/test_gemini_proposer.py':
        "the kitchen proposer's own suite (M-254) — spawned by this suite against a stub Gemini; the image carries gemini_proposer.py and not its test",
      'mcp/check_live.mjs':
        "the nightly's freshness probe — it runs in CI AGAINST the deployed endpoint (M-127), so an image carrying it would be the deployment checking itself",
    };
    const ROOT = fileURLToPath(new URL('..', import.meta.url));
    let tracked;
    try {
      tracked = execFileSync(
        'git',
        [
          'ls-files',
          '--cached',
          '--others',
          '--exclude-standard',
          '-z',
          '--',
          'mcp/',
          ':!:mcp/node_modules',
        ],
        {
          cwd: ROOT,
          encoding: 'utf8',
        }
      )
        .split('\0')
        .filter(Boolean);
    } catch (e) {
      assert.fail(
        `REFUSED — git ls-files could not enumerate mcp/ (${e.message}); a check that cannot read its list must not pass (doctrine 20)`
      );
    }
    assert.ok(
      tracked.includes('mcp/worker.py') && tracked.includes('mcp/lyric_tools.js'),
      'git sees the tree this suite runs in'
    );
    for (const f of Object.keys(NOT_SHIPPED))
      assert.ok(
        tracked.includes(f),
        `NOT_SHIPPED names ${f}, which git no longer tracks — a stale exclusion is a list nobody re-read`
      );

    // The Dockerfile's COPY set: each tracked file that some source names,
    // mapped to the absolute directory it lands in under the WORKDIR then in
    // force. The build context is the repo root (the file's own header), so
    // sources are spelled exactly as git spells them.
    const coverage = (dockerfile) => {
      let cwd = '/';
      const landed = new Map();
      for (const raw of dockerfile.split('\n')) {
        const line = raw.trim();
        let m;
        if ((m = /^WORKDIR\s+(\S+)$/.exec(line))) {
          cwd = m[1].startsWith('/') ? m[1] : posix.join(cwd, m[1]);
          continue;
        }
        if (!(m = /^COPY\s+(.+)$/.exec(line))) continue;
        const parts = m[1].split(/\s+/).filter((p) => !p.startsWith('--'));
        const dest = parts.pop();
        let destDir = dest.startsWith('/') ? dest : posix.join(cwd, dest);
        // `COPY one/file some/name` with no trailing slash is a RENAME to a
        // file; the directory it lands in is the dirname.
        if (!dest.endsWith('/') && parts.length === 1 && tracked.includes(parts[0]))
          destDir = posix.dirname(destDir);
        destDir = posix.normalize(destDir).replace(/(.)\/$/, '$1');
        for (const src of parts) {
          const re = new RegExp(
            '^' +
              src
                .replace(/[.+^${}()|[\]\\]/g, '\\$&')
                .replace(/\*/g, '[^/]*')
                .replace(/\?/g, '[^/]') +
              '$'
          );
          for (const f of tracked) {
            if (f === src || f.startsWith(src.replace(/\/$/, '') + '/') || re.test(f))
              landed.set(f, destDir);
          }
        }
      }
      const uncovered = tracked.filter((f) => !landed.has(f) && !(f in NOT_SHIPPED));
      return { landed, uncovered };
    };

    const text = readFileSync(new URL('./Dockerfile', import.meta.url), 'utf8');
    const { landed, uncovered } = coverage(text);
    assert.deepEqual(
      uncovered,
      [],
      `tracked under mcp/, in no COPY and not in NOT_SHIPPED: ${uncovered.join(', ')} — COPY it in mcp/Dockerfile or declare why the image omits it`
    );
    const declared = Object.keys(NOT_SHIPPED);
    assert.equal(
      landed.size,
      tracked.length - declared.length,
      `${landed.size} files copied against ${tracked.length} tracked minus ${declared.length} declared`
    );
    const copiedAnyway = declared.filter((f) => landed.has(f));
    assert.deepEqual(
      copiedAnyway,
      [],
      `declared NOT_SHIPPED and copied regardless: ${copiedAnyway.join(', ')} — one of the two is stale`
    );
    const astray = [...landed].filter(([, d]) => d !== '/app/mcp').map(([f, d]) => `${f} -> ${d}`);
    assert.deepEqual(astray, [], `copied where lyric_tools.js does not look: ${astray.join(', ')}`);
    assert.equal(
      landed.get('mcp/worker.py'),
      '/app/mcp',
      'the worker lands beside lyric_tools.js, where WORKER_PATH resolves'
    );
    // The planted mutant: the pre-fix Dockerfile, reproduced from the fixed one.
    const mutant = text.replace(/^(COPY )mcp\/worker\.py /m, '$1');
    assert.notEqual(mutant, text, "the worker's COPY line is there to be removed");
    assert.deepEqual(
      coverage(mutant).uncovered,
      ['mcp/worker.py'],
      'and without it the check names the worker — the finding, reproduced'
    );
  });
  // ─────────── M-187(a): IS THE WARM WORKER ENGAGED ON THE DEPLOYED BOX? ───────────
  //
  // M-187 shipped the worker into the image and then said, in its own OPEN
  // list, that nothing measures whether that worker is ENGAGED where it runs.
  // check_live.mjs compares the ADVERTISED surface; a warm answer and a cold
  // one are byte-identical, so the surface cannot tell them apart and the only
  // signal is the clock. The standing instrument was therefore two identical
  // deferred lyric_revise calls timed back to back on the live /mcp — the
  // second under ~10 s means the replay memo engaged, ~80 s flat means cold —
  // which spends two paid revisions and about three minutes to answer yes/no.
  // The cheap form the entry named is a `worker` state on /health, and that is
  // what these four checks pin: the state machine against a REAL worker.py
  // process, and the field itself off the REAL /health handler.
  //
  // WHAT THIS DOES NOT CLAIM. It does not read the deployed box. (a)'s
  // deployed half still binds only after a merge and a deploy; what is built
  // here is the instrument that reading will use.
  const m187WorkerFixture = async () => {
    const { mkdtemp, mkdir, writeFile, copyFile, rm } = await import('node:fs/promises');
    const { tmpdir } = await import('node:os');
    const nodePath = await import('node:path');
    const { createPythonBridge } = await import('./python_bridge.js');
    const here = nodePath.dirname(fileURLToPath(import.meta.url));
    const dir = await mkdtemp(nodePath.join(tmpdir(), 'm187-worker-'));
    const harnessDir = nodePath.join(dir, 'lyric-harness');
    await mkdir(harnessDir);
    await mkdir(nodePath.join(dir, 'mcp'));
    const workerPath = nodePath.join(dir, 'mcp', 'worker.py');
    // The REAL worker.py — the process whose absence from the image was the
    // M-187 defect. Only the CLI it drives is a local fixture, so no verb,
    // no lexicon and no provider call is involved in reading this state.
    await copyFile(nodePath.join(here, 'worker.py'), workerPath);
    await writeFile(
      nodePath.join(harnessDir, 'lyric_harness.py'),
      `import sys, time

def cli():
    if sys.argv[1] == 'wait':
        time.sleep(float(sys.argv[2]))
    print('answered ' + sys.argv[1], flush=True)
    return 0

if __name__ == '__main__':
    sys.exit(cli())
`
    );
    const bridge = createPythonBridge({
      python: 'python3',
      harnessDir,
      workerPath,
      harnessEnv: () => ({ ...process.env, PYTHONDONTWRITEBYTECODE: '1' }),
      timeoutMs: 10_000,
      maxOutputBytes: 1024 * 1024,
    });
    return {
      bridge,
      cleanup: async () => {
        await bridge.internals.kill();
        await rm(dir, { recursive: true, force: true });
      },
    };
  };

  await check('/health worker state: a worker nobody has used is COLD, not warm', async () => {
    const { bridge, cleanup } = await m187WorkerFixture();
    try {
      const cold = bridge.workerState();
      assert.deepEqual(
        cold,
        { enabled: true, spawned: false, warm: false, served: 0 },
        'before any request there is no process and nothing has been served'
      );
      // THE PLANTED MUTANT, and it is the reading this field exists to
      // replace: "the warm path is configured" (LYRIC_WORKER !== '0', which
      // mcp/lyric_tools.js has exported as _workerInternals.enabled since
      // M-155) was the only worker fact the connector could state, and it is
      // TRUE on the box where the image never shipped worker.py. A state that
      // answers from configuration alone cannot see the M-187 defect.
      const fromConfiguration = { warm: bridge.internals.enabled };
      assert.equal(fromConfiguration.warm, true, 'configuration says the warm path is on...');
      assert.notEqual(
        cold.warm,
        fromConfiguration.warm,
        '...and the real state says nothing is warm — the two disagree exactly where it matters'
      );
      assert.equal(
        bridge.internals.pid(),
        null,
        'and no process was spawned by asking: reading this state is free'
      );
    } finally {
      await cleanup();
    }
  });

  await check(
    '/health worker state: WARM means served here, and a kill takes it away',
    async () => {
      const { bridge, cleanup } = await m187WorkerFixture();
      try {
        // THE ONE READING THAT SEPARATES THE CHEAPER ANSWERS FROM THE RIGHT
        // ONE: a worker that EXISTS and has answered NOTHING. That is the box
        // one instant after its first call arrives, and every cheaper
        // definition of warm gets it wrong — the memo is populated by an
        // ANSWER, not by a process and not by a dispatch.
        // Settled into a value either way: a failure here must surface as this
        // check's own assertion, never as an unhandled rejection that takes
        // the whole suite down with it.
        const inFlight = bridge.internals.runWarm(['wait', '1.5']).then(
          (answer) => answer,
          (error) => ({ code: null, error: error.message })
        );
        const spawnedBy = Date.now() + 5000;
        while (bridge.internals.pid() === null && Date.now() < spawnedBy)
          await new Promise((r) => setTimeout(r, 5));
        const mid = bridge.workerState();
        assert.deepEqual(
          mid,
          { enabled: true, spawned: true, warm: false, served: 0 },
          'a spawned worker that has answered nothing is NOT warm and has served nothing'
        );
        // THE PLANTED MUTANTS, computed from what the bridge exposes at this
        // same instant so they are readings and not fabrications. The first is
        // what the connector could already say before this change
        // (_workerInternals.enabled, true on the very box whose image never
        // shipped worker.py); the second is the obvious wrong fix, a process
        // check; the third is counting at DISPATCH, which the pending promise
        // above proves would read 1 here.
        assert.equal(bridge.internals.enabled, true, 'configuration says warm...');
        assert.notEqual(mid.warm, bridge.internals.enabled, '...and it is wrong here');
        assert.equal(bridge.internals.pid() !== null, true, 'a process is up...');
        assert.notEqual(mid.warm, bridge.internals.pid() !== null, '...and that is wrong too');
        const answered = await inFlight;
        assert.equal(answered.code, 0, 'the in-flight request was real and it answered');
        assert.deepEqual(
          bridge.workerState(),
          { enabled: true, spawned: true, warm: true, served: 1 },
          '...and the ANSWER is what turns it warm — one, not the two a dispatch count would hold'
        );
        const pid = bridge.internals.pid();
        await bridge.internals.runWarm(['two']);
        assert.equal(bridge.workerState().served, 2, 'the count follows the answers');
        assert.equal(bridge.internals.pid(), pid, '...in ONE process — the memo has not moved');
        // THE MEMO CANNOT OUTLIVE ITS PROCESS. runVerb SIGKILLs the worker on
        // every path that falls back cold, and the next request starts a
        // process that remembers nothing. A count carried across the kill
        // would report a populated memo that no longer exists — the exact
        // false 'engaged' this field must never give.
        bridge.internals.kill();
        assert.deepEqual(
          bridge.workerState(),
          { enabled: true, spawned: false, warm: false, served: 0 },
          'after a kill the reading is cold again'
        );
        await bridge.internals.runWarm(['three']);
        assert.equal(
          bridge.workerState().served,
          1,
          "and the respawned process counts from zero, not from the dead one's two"
        );
        assert.notEqual(bridge.internals.pid(), pid, '...because it IS a different process');
      } finally {
        await cleanup();
      }
    }
  );

  // THE FIELD ON THE REAL ENDPOINT. The two above drive the bridge; these two
  // spawn mcp/server_http.js and curl it, because the claim M-187 needs is
  // that ONE CURL answers the question — not that a function exists.
  const m187Health = async (extraEnv) => {
    const { spawn } = await import('node:child_process');
    const { createServer } = await import('node:net');
    const { mkdtempSync, rmSync } = await import('node:fs');
    const { tmpdir } = await import('node:os');
    const { join } = await import('node:path');
    const listener = createServer();
    await new Promise((r) => listener.listen(0, '127.0.0.1', r));
    const port = listener.address().port;
    await new Promise((r) => listener.close(r));
    const root = mkdtempSync(join(tmpdir(), 'm187-health-'));
    const child = spawn(
      process.execPath,
      [fileURLToPath(new URL('./server_http.js', import.meta.url))],
      {
        cwd: fileURLToPath(new URL('..', import.meta.url)),
        env: {
          ...process.env,
          PORT: String(port),
          GEMINI_API_KEY: '',
          LYRIC_RUNTIME_DIR: root,
          BUILD_GIT_COMMIT: '',
          RENDER_GIT_COMMIT: '',
          ...extraEnv,
        },
      }
    );
    let log = '';
    child.stdout.on('data', (c) => (log += c));
    child.stderr.on('data', (c) => (log += c));
    try {
      const deadline = Date.now() + 20_000;
      for (;;) {
        try {
          const res = await NET_FETCH(`http://127.0.0.1:${port}/health`);
          if (res.ok) return await res.json();
        } catch {}
        if (child.exitCode != null) assert.fail(`the HTTP server exited: ${log}`);
        if (Date.now() > deadline) assert.fail(`/health never answered: ${log}`);
        await new Promise((r) => setTimeout(r, 25));
      }
    } finally {
      child.kill('SIGKILL');
      rmSync(root, { recursive: true, force: true });
    }
  };

  await check(
    '/health answers the engagement question and names the SERVING sha in one curl',
    async () => {
      const sha = 'a'.repeat(40);
      const body = await m187Health({ RENDER_GIT_COMMIT: sha });
      // ONE CURL. This is the whole claim: the shape the two-revise timing
      // instrument was built to infer is now stated outright.
      assert.deepEqual(
        body.worker,
        { enabled: true, spawned: false, warm: false, served: 0 },
        'a freshly started process has answered nothing, and /health says exactly that'
      );
      // THE SERVING SHA, and it was ALREADY HERE — M-187 asked for
      // RENDER_GIT_COMMIT on /health, mcp/build_identity.js has reported it
      // since M-230, and since M-289 scripts/deploy_guard.sh reads this very
      // field through `check_live.mjs --print-commit`. Pinned, not added.
      assert.equal(
        body.commit,
        sha,
        'the serving sha is the top-level commit check_live.mjs reads'
      );
      assert.equal(body.build.reported_commit, sha, 'and RENDER_GIT_COMMIT is reported verbatim');
      // THE PLANTED MUTANT for the worker field: the payload as it stood
      // before this change, which is this one minus `worker`. Everything the
      // caller could ask it about engagement is absent.
      const preFix = { ...body };
      delete preFix.worker;
      assert.equal(
        Object.hasOwn(preFix, 'worker'),
        false,
        'the pre-fix payload has no worker state...'
      );
      assert.notDeepEqual(
        Object.keys(preFix).sort(),
        Object.keys(body).sort(),
        '...and that is the only difference this check would survive'
      );
      // NOTHING PRIVATE CROSSES A PUBLIC ENDPOINT. /health is unauthenticated,
      // so the two new-facing fields are read against the whole payload: the
      // worker state is four booleans-and-a-count and the sha is forty hex
      // characters, and neither can carry a lyric, model text, a capability
      // token or a key.
      const seeded = await m187Health({
        RENDER_GIT_COMMIT: sha,
        GEMINI_API_KEY: 'sk-m187-never-served',
        LYRIC_ADMIN_TOKEN: 'm187-admin-never-served',
      });
      const text = JSON.stringify(seeded);
      for (const secret of ['sk-m187-never-served', 'm187-admin-never-served'])
        assert.equal(text.includes(secret), false, `a secret reached /health: ${secret}`);
      assert.match(
        text,
        /"worker":\{"enabled":(?:true|false),"spawned":(?:true|false),"warm":(?:true|false),"served":\d+\}/,
        'the worker state is booleans and a count — there is no room in it for a lyric'
      );
      assert.deepEqual(
        Object.values(seeded.worker).map((v) => typeof v),
        ['boolean', 'boolean', 'boolean', 'number'],
        'and no field of it is a string, which is the only shape prose could arrive in'
      );
    }
  );

  await check(
    '/health without RENDER_GIT_COMMIT falls back to the identity the repo carries',
    async () => {
      const built = 'b'.repeat(40);
      const fallback = await m187Health({ BUILD_GIT_COMMIT: built });
      assert.equal(fallback.commit, built, 'BUILD_GIT_COMMIT serves when Render does not say');
      assert.equal(
        fallback.build.reported_commit,
        null,
        'and reported_commit stays null — unknown is never dressed up as a match'
      );
      const silent = await m187Health({});
      assert.equal(
        silent.commit,
        null,
        'a runtime that carries no identity at all reports null, which check_live.mjs refuses'
      );
      // THE PLANTED MUTANT: a fallback that invents an identity. commitDrift
      // treats a missing commit as NOT a match, so any non-null stand-in here
      // would turn "I do not know what I am serving" into a passing compare.
      const { commitDrift } = await import('./check_live.mjs');
      assert.match(
        commitDrift(built, silent.commit),
        /does not report a commit/,
        'unknown must stay unknown at the reader'
      );
      assert.equal(
        commitDrift(built, built),
        null,
        '...while the real fallback value matches, so the field is load-bearing in both directions'
      );
      assert.deepEqual(
        fallback.worker,
        { enabled: true, spawned: false, warm: false, served: 0 },
        'the worker state is reported whether or not the sha is known — they are separate facts'
      );
    }
  );
  await check('a battery transport failure is a recorded row, never a crash', async () => {
    const { spawnSync } = await import('node:child_process');
    const { mkdtempSync, rmSync } = await import('node:fs');
    const { tmpdir } = await import('node:os');
    const { join } = await import('node:path');
    const { fileURLToPath } = await import('node:url');
    const out = mkdtempSync(join(tmpdir(), 'battery-m159-'));
    try {
      // The discard port: nothing listens on 127.0.0.1:9, so the refusal is
      // immediate and deterministic — a REAL run of the driver into a dead
      // endpoint, not a source pin on the error handler.
      const r = spawnSync(process.execPath, [
        fileURLToPath(new URL('../scripts/flash_battery.mjs', import.meta.url)),
        `--out=${out}`,
        '--base=http://127.0.0.1:9',
        '--songs=1',
        '--turns=2',
        '--pace=0',
      ]);
      // M-223: surviving means the RECORD is written; the exit code is the
      // round's verdict, and a single-song round with no song is red.
      assert.equal(r.status, 1, `a single-song round with no song exits 1: ${r.stderr}`);
      const summary = JSON.parse(readFileSync(join(out, 'summary.json'), 'utf8'));
      assert.equal(summary.songs[0].exit_reason, 'transport');
      assert.equal(
        summary.songs[0].flags[0].flag,
        'transport_failure',
        'the failure is on the record, not swallowed'
      );
      const rows = readFileSync(join(out, 'song0.jsonl'), 'utf8')
        .trim()
        .split('\n')
        .map((l) => JSON.parse(l));
      assert.equal(rows[0].status, 0, 'the failed turn is a row with status 0');
      assert.ok(rows[0].transport, 'carrying the transport reason');
    } finally {
      rmSync(out, { recursive: true, force: true });
    }
  });
  // The fake connector lives in THIS process, so the driver must be awaited
  // asynchronously: spawnSync would block the event loop the server answers
  // on and the two would wait on each other forever (measured, 2026-09-04).
  const runDriver = (spawn, argv) =>
    new Promise((resolve) => {
      const child = spawn(process.execPath, argv);
      let stdout = '';
      let stderr = '';
      child.stdout.on('data', (c) => (stdout += c));
      child.stderr.on('data', (c) => (stderr += c));
      child.on('close', (status) => resolve({ status, stdout, stderr }));
    });
  // M-222: THE USER-LEVEL RE-ASK, DRIVEN against a fake connector. Two turns
  // that end on MALFORMED_FUNCTION_CALL with no call are re-sent as the same
  // message; the third answer lands a call, and the round does NOT fail fast
  // — three rows for one turn, the user_reasks count on the row and the
  // summary, and the envelope of the LAST answer carried forward.
  await check(
    'a malformed, call-less turn is re-sent as the same message, bounded, and a recovered turn is not a failure',
    async () => {
      const { spawn } = await import('node:child_process');
      const { mkdtempSync, rmSync } = await import('node:fs');
      const { tmpdir } = await import('node:os');
      const { join } = await import('node:path');
      const { fileURLToPath } = await import('node:url');
      const http = await import('node:http');
      const seen = [];
      const srv = http.createServer((req, res) => {
        let body = '';
        req.on('data', (c) => (body += c));
        req.on('end', () => {
          const b = JSON.parse(body || '{}');
          seen.push(b);
          const n = seen.length;
          const malformedTurn = n <= 2;
          res.writeHead(200, { 'content-type': 'application/json' });
          res.end(
            JSON.stringify(
              certifiedTestDelivery({
                reply: malformedTurn ? '' : 'planned',
                tools: malformedTurn
                  ? []
                  : [{ name: 'lyric_plan', exit_code: 0, path: 'warm', answers_on_record: null }],
                stopped: malformedTurn ? 'MALFORMED_FUNCTION_CALL' : null,
                stopped_detail: null,
                history: [{ role: 'user', parts: [{ text: `h${n}` }] }],
                workspace: null,
                sig: `sig${n}`,
              })
            )
          );
        });
      });
      await new Promise((r) => srv.listen(0, '127.0.0.1', r));
      const port = srv.address().port;
      const out = mkdtempSync(join(tmpdir(), 'battery-m222-'));
      try {
        const r = await runDriver(spawn, [
          fileURLToPath(new URL('../scripts/flash_battery.mjs', import.meta.url)),
          `--out=${out}`,
          `--base=http://127.0.0.1:${port}`,
          '--songs=1',
          '--turns=1',
          '--pace=0',
        ]);
        // The round reached no stop, so it is red (M-223) — but NOT as a
        // fail-fast: the reason separates a recovered turn from a failure.
        assert.equal(r.status, 1, `no song, so exit 1: ${r.stderr}\n${r.stdout}`);
        assert.equal(
          seen.length,
          3,
          'the one explicitly requested turn is re-asked twice, then stops'
        );
        assert.equal(seen[1].message, seen[0].message, 'the re-ask is the SAME message');
        assert.equal(seen[1].sig, 'sig1', 'on the envelope the failed answer handed back');
        assert.equal(seen[2].sig, 'sig2');
        const rows = readFileSync(join(out, 'song0.jsonl'), 'utf8')
          .trim()
          .split('\n')
          .map((l) => JSON.parse(l));
        assert.deepEqual(
          rows.filter((x) => 'reask' in x).map((x) => [x.reask, x.stopped]),
          [
            [1, 'MALFORMED_FUNCTION_CALL'],
            [2, 'MALFORMED_FUNCTION_CALL'],
          ],
          'each re-ask is its own row'
        );
        const turnRow = rows.find((x) => 'tools' in x);
        assert.equal(turnRow.user_reasks, 2, 'the turn row counts them');
        assert.equal(turnRow.stopped, null, 'and records the LAST answer');
        assert.ok(!rows.some((x) => 'fail_fast' in x), 'no fail-fast row');
        const summary = JSON.parse(readFileSync(join(out, 'summary.json'), 'utf8'));
        assert.equal(summary.songs[0].user_reasks, 2);
        assert.equal(summary.songs[0].reask_bound, 2);
        assert.equal(summary.songs[0].failed_fast, false);
        assert.equal(
          summary.songs[0].exit_reason,
          'no_stop',
          'red for no song, not for the re-ask'
        );
        assert.ok(
          /battery user re-ask/.test(String(r.stdout)),
          'each re-ask is a warning annotation'
        );
      } finally {
        srv.close();
        rmSync(out, { recursive: true, force: true });
      }
    }
  );
  // M-231: A 502 WHOSE UPSTREAM SAID 4xx IS FINAL. Round 17's turn 1 banked
  // four 502s over thirteen minutes, each carrying only "The engine could not
  // answer that one" — the cause went to a service log the battery cannot
  // read. The connector's error body now carries the upstream status and
  // message; a 4xx that is not 429 ends the turn on the first answer, with
  // the detail and the hops on the row, and the round exits upstream_final.
  await check(
    'a 502 whose upstream answered 4xx ends the turn at once, the row quotes the cause, and the round exits upstream_final',
    async () => {
      const { spawn } = await import('node:child_process');
      const { mkdtempSync, rmSync } = await import('node:fs');
      const { tmpdir } = await import('node:os');
      const { join } = await import('node:path');
      const { fileURLToPath } = await import('node:url');
      const http = await import('node:http');
      const seen = [];
      const srv = http.createServer((req, res) => {
        let body = '';
        req.on('data', (c) => (body += c));
        req.on('end', () => {
          seen.push(JSON.parse(body || '{}'));
          res.writeHead(502, { 'content-type': 'application/json' });
          res.end(
            JSON.stringify({
              error: 'The engine could not answer that one. Try rephrasing?',
              detail:
                'Gemini 400: Please ensure that function call turn comes immediately after a user turn',
              upstream_status: 400,
              hopsBeforeFailure: 1,
              callsBeforeFailure: [{ name: 'lyric_revise', error: null, exit_code: 4 }],
              chargedUsd: 0.01,
            })
          );
        });
      });
      await new Promise((r) => srv.listen(0, '127.0.0.1', r));
      const port = srv.address().port;
      const out = mkdtempSync(join(tmpdir(), 'battery-m231-'));
      try {
        const r = await runDriver(spawn, [
          fileURLToPath(new URL('../scripts/flash_battery.mjs', import.meta.url)),
          `--out=${out}`,
          `--base=http://127.0.0.1:${port}`,
          '--songs=1',
          '--turns=1',
          '--pace=0',
        ]);
        assert.equal(r.status, 1, `no song, so exit 1: ${r.stderr}\n${r.stdout}`);
        assert.equal(seen.length, 1, 'ONE request: a 400 upstream is not retried');
        const rows = readFileSync(join(out, 'song0.jsonl'), 'utf8')
          .trim()
          .split('\n')
          .map((l) => JSON.parse(l));
        const fin = rows.find((x) => 'upstream_final' in x);
        assert.ok(fin, 'the row names the final upstream answer');
        assert.equal(fin.upstream_final, 400);
        assert.match(fin.detail, /Gemini 400/, 'and quotes the cause');
        assert.equal(fin.hops_before_failure, 1);
        assert.deepEqual(fin.calls_before_failure, [
          { name: 'lyric_revise', error: null, exit_code: 4 },
        ]);
        assert.ok(!rows.some((x) => 'retry' in x), 'no retry row was written');
        const summary = JSON.parse(readFileSync(join(out, 'summary.json'), 'utf8'));
        assert.equal(summary.songs[0].exit_reason, 'upstream_final');
        assert.ok(
          summary.songs[0].flags.some((f) => f.flag === 'upstream_final'),
          'the flag is on the summary'
        );
        assert.ok(
          /battery upstream final/.test(String(r.stdout)),
          'the verdict is an error annotation naming the upstream status'
        );
      } finally {
        srv.close();
        rmSync(out, { recursive: true, force: true });
      }
    }
  );
  await check(
    'a 502 says what died: the upstream status and message ride on the body (M-231)',
    () => {
      const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
      assert.ok(/detail: String\(\(err && err\.message\) \|\| err\)\.slice\(0, 400\)/.test(chat));
      assert.ok(
        /upstream_status: Number\.isFinite\(err && err\.status\) \? err\.status : null/.test(chat)
      );
      assert.ok(/callsBeforeFailure: calls\.map/.test(chat), 'and the calls the turn had made');
      const bat = readFileSync(new URL('../scripts/flash_battery.mjs', import.meta.url), 'utf8');
      assert.ok(
        /!upstreamFinal\(\) &&/.test(bat),
        'the retry loop stops on a final upstream answer'
      );
      assert.ok(
        /r\.upstreamStatus >= 400 &&\s*r\.upstreamStatus < 500 &&\s*r\.upstreamStatus !== 429/.test(
          bat
        ),
        'final is 4xx and not 429 — a 5xx upstream keeps the bounded retry'
      );
    }
  );
  // M-232: a turn the connector ended on an upstream 5xx WITH calls kept is
  // not an idle turn — no fail-fast, the flag names it, and the next turn
  // continues; here the next turn finishes the song, so the round exits 0.
  // M-233: a parked run is continued by a FRESH run whose answers start at 0;
  // the idle rule must not read that as "no new answer folded". Four turns:
  // suspend (2 answers), park (3 answers, 5 open), a fresh run (0 answers),
  // finish — exit 0, no fail-fast.
  await check(
    'a park resets the answer baseline, so the continuing run is not idle (M-233)',
    async () => {
      const { spawn } = await import('node:child_process');
      const { mkdtempSync, rmSync } = await import('node:fs');
      const { tmpdir } = await import('node:os');
      const { join } = await import('node:path');
      const { fileURLToPath } = await import('node:url');
      const http = await import('node:http');
      let n = 0;
      const revise = (extra) => ({
        name: 'lyric_revise',
        seed: 5,
        path: 'warm',
        ...extra,
      });
      const answers = [
        [revise({ exit_code: 4, answers_on_record: 2 })],
        [
          revise({
            exit_code: 3,
            loop_stop_reason: 'NO_PROGRESS',
            loop_unresolved: 5,
            answers_on_record: 3,
          }),
        ],
        [revise({ exit_code: 4, answers_on_record: 0 })],
        [
          revise({
            exit_code: 0,
            loop_stop_reason: 'SUCCESS',
            loop_unresolved: 0,
            answers_on_record: 1,
          }),
        ],
      ];
      const srv = http.createServer((req, res) => {
        let body = '';
        req.on('data', (c) => (body += c));
        req.on('end', () => {
          const tools = answers[Math.min(n, answers.length - 1)];
          n++;
          res.writeHead(200, { 'content-type': 'application/json' });
          res.end(
            JSON.stringify(
              certifiedTestDelivery({
                reply: n >= 4 ? LINES.slice(13, 15).join('\n') : '',
                tools,
                stopped: null,
                history: [{ role: 'user', parts: [{ text: `h${n}` }] }],
                workspace: null,
                sig: `sig${n}`,
              })
            )
          );
        });
      });
      await new Promise((r) => srv.listen(0, '127.0.0.1', r));
      const port = srv.address().port;
      const out = mkdtempSync(join(tmpdir(), 'battery-m233-'));
      try {
        const r = await runDriver(spawn, [
          fileURLToPath(new URL('../scripts/flash_battery.mjs', import.meta.url)),
          `--out=${out}`,
          `--base=http://127.0.0.1:${port}`,
          '--songs=1',
          '--turns=4',
          '--pace=0',
        ]);
        assert.equal(r.status, 0, `finished on turn 3: ${r.stderr}\n${r.stdout}`);
        assert.equal(n, 4, 'four turns, the fresh run after the park was not fail-fast');
        const summary = JSON.parse(readFileSync(join(out, 'summary.json'), 'utf8'));
        assert.equal(summary.songs[0].exit_reason, 'finished');
        assert.deepEqual(
          summary.songs[0].flags.filter((f) => f.flag === 'fail_fast'),
          []
        );
        const bat = readFileSync(new URL('../scripts/flash_battery.mjs', import.meta.url), 'utf8');
        assert.ok(
          /parkStreak >= PARK_STREAK_CAP/.test(bat),
          'three parks without fewer open lines is the idle rule'
        );
      } finally {
        srv.close();
        rmSync(out, { recursive: true, force: true });
      }
    }
  );
  // M-255: THE KITCHEN'S SPENT 429 IS A STOPPING PLACE, driven against a fake
  // connector. Under the kitchen the rate limit hits the cook inside
  // lyric_revise, which refuses at exit 2 once its wait budget is spent. The
  // driver must read that refusal as M-249's `rate_limited`, bank one row, and
  // stop the round — never send a CONTINUE at the same wall.
  await check(
    'a kitchen refusal on a spent 429 is the rate_limited stopping place, and the round stops on that turn',
    async () => {
      const { spawn } = await import('node:child_process');
      const { mkdtempSync, rmSync } = await import('node:fs');
      const { tmpdir } = await import('node:os');
      const { join } = await import('node:path');
      const { fileURLToPath } = await import('node:url');
      const http = await import('node:http');
      let n = 0;
      const refusal =
        "the declared proposer could not answer: Gemini 429 and the run's wait budget is spent: " +
        '240s waited of 240s (LYRIC_PROPOSER_WAIT_BUDGET_S), the next wait would be 60s';
      const srv = http.createServer((req, res) => {
        let body = '';
        req.on('data', (c) => (body += c));
        req.on('end', () => {
          n++;
          res.writeHead(200, { 'content-type': 'application/json' });
          res.end(
            JSON.stringify(
              certifiedTestDelivery({
                reply: 'the kitchen could not finish',
                tools: [
                  { name: 'lyric_plan', exit_code: 0, path: 'warm', answers_on_record: null },
                  {
                    name: 'lyric_revise',
                    exit_code: 2,
                    path: 'warm',
                    writer: 'kitchen',
                    refusal,
                    proposer_calls: 9,
                    proposer_retries: 6,
                    proposer_wait_s: 240,
                  },
                ],
                stopped: null,
                stopped_detail: null,
                history: [{ role: 'user', parts: [{ text: `h${n}` }] }],
                workspace: null,
                sig: `sig${n}`,
              })
            )
          );
        });
      });
      await new Promise((r) => srv.listen(0, '127.0.0.1', r));
      const port = srv.address().port;
      const out = mkdtempSync(join(tmpdir(), 'battery-m255-'));
      try {
        const r = await runDriver(spawn, [
          fileURLToPath(new URL('../scripts/flash_battery.mjs', import.meta.url)),
          `--out=${out}`,
          `--base=http://127.0.0.1:${port}`,
          '--songs=1',
          '--turns=4',
          '--pace=0',
        ]);
        assert.equal(r.status, 1, `no song, so exit 1: ${r.stderr}\n${r.stdout}`);
        assert.equal(
          n,
          1,
          'the round stopped on the turn that hit the wall — no CONTINUE was sent'
        );
        const summary = JSON.parse(readFileSync(join(out, 'summary.json'), 'utf8'));
        assert.equal(summary.songs[0].exit_reason, 'rate_limited');
        const flag = summary.songs[0].flags.find((f) => f.flag === 'rate_limited');
        assert.ok(flag, 'the flag is on the record');
        assert.equal(flag.kitchen, true, 'and says the kitchen hit it, not the chat turn');
        assert.equal(flag.proposer_wait_s, 240);
        assert.equal(flag.proposer_retries, 6);
        assert.equal(flag.refusal, refusal);
        const rows = readFileSync(join(out, 'song0.jsonl'), 'utf8')
          .trim()
          .split('\n')
          .map((l) => JSON.parse(l));
        assert.ok(
          rows.some((row) => row.rate_limited === true && row.kitchen === true),
          'the stop row is banked beside the turn row'
        );
        assert.ok(
          /the kitchen's rate limit is SPENT/.test(r.stdout),
          'the annotation names the kitchen'
        );
        // The texts the driver speaks are the kitchen's (M-255): no question
        // to answer, one call with the seed and the draft, whole song back
        // as draft_text after a park.
        const bat = readFileSync(new URL('../scripts/flash_battery.mjs', import.meta.url), 'utf8');
        const text = (name) => /const NAME =([\s\S]*?);/.source.replace('NAME', name);
        const cont = new RegExp(text('CONTINUE')).exec(bat)?.[1] || '';
        const parked = new RegExp(text('PARKED_CONTINUE')).exec(bat)?.[1] || '';
        assert.ok(cont && parked, 'both texts are declared constants');
        assert.ok(!/answer every question/.test(cont), 'CONTINUE no longer asks for answers');
        assert.ok(
          /same seed and the whole/.test(cont),
          'CONTINUE asks for one call with seed and draft'
        );
        assert.ok(
          /as draft_text on the same seed/.test(parked),
          'PARKED_CONTINUE hands the whole song back'
        );
      } finally {
        srv.close();
        rmSync(out, { recursive: true, force: true });
      }
    }
  );
  await check(
    'a partial turn (calls kept, engine died) is not fail-fast, and the round goes on to finish',
    async () => {
      const { spawn } = await import('node:child_process');
      const { mkdtempSync, rmSync } = await import('node:fs');
      const { tmpdir } = await import('node:os');
      const { join } = await import('node:path');
      const { fileURLToPath } = await import('node:url');
      const http = await import('node:http');
      let n = 0;
      const srv = http.createServer((req, res) => {
        let body = '';
        req.on('data', (c) => (body += c));
        req.on('end', () => {
          n++;
          res.writeHead(200, { 'content-type': 'application/json' });
          res.end(
            JSON.stringify(
              certifiedTestDelivery(
                n === 1
                  ? {
                      reply: '',
                      tools: [{ name: 'lyric_plan', seed: 5, exit_code: 0, path: 'warm' }],
                      stopped: 'UPSTREAM_503',
                      stopped_detail: {
                        status: 503,
                        detail: 'Gemini 503: high demand',
                        hops: 2,
                        calls: 1,
                      },
                      history: [{ role: 'user', parts: [{ text: 'h1' }] }],
                      workspace: null,
                      sig: 'sig1',
                    }
                  : {
                      reply: 'done',
                      tools: [
                        {
                          name: 'lyric_revise',
                          seed: 5,
                          exit_code: 0,
                          path: 'warm',
                          answers_on_record: 0,
                        },
                      ],
                      stopped: null,
                      history: [{ role: 'user', parts: [{ text: 'h2' }] }],
                      workspace: null,
                      sig: 'sig2',
                    }
              )
            )
          );
        });
      });
      await new Promise((r) => srv.listen(0, '127.0.0.1', r));
      const port = srv.address().port;
      const out = mkdtempSync(join(tmpdir(), 'battery-m232-'));
      try {
        const r = await runDriver(spawn, [
          fileURLToPath(new URL('../scripts/flash_battery.mjs', import.meta.url)),
          `--out=${out}`,
          `--base=http://127.0.0.1:${port}`,
          '--songs=1',
          '--turns=2',
          '--pace=0',
        ]);
        assert.equal(r.status, 0, `the song finished on turn 1: ${r.stderr}\n${r.stdout}`);
        assert.equal(n, 2, 'two turns, no retry of the partial one');
        const summary = JSON.parse(readFileSync(join(out, 'summary.json'), 'utf8'));
        assert.equal(summary.songs[0].exit_reason, 'finished');
        assert.deepEqual(
          summary.songs[0].flags.map((f) => f.flag),
          ['upstream_partial'],
          'the partial turn is flagged, never fail_fast'
        );
        assert.equal(summary.songs[0].flags[0].stopped, 'UPSTREAM_503');
        assert.ok(
          /battery partial turn/.test(String(r.stdout)),
          'the partial turn is a warning annotation'
        );
      } finally {
        srv.close();
        rmSync(out, { recursive: true, force: true });
      }
    }
  );
  // M-223: a 429 names its limiter in the body and its wait in Retry-After;
  // the retry row carries both and the wait is the server's number. Then the
  // round FINISHES (a lyric_revise exit 0) and exits 0, exit_reason finished.
  await check(
    "a 429 is retried after the server's own Retry-After, the row quotes the limiter, and a finished song exits 0",
    async () => {
      const { spawn } = await import('node:child_process');
      const { mkdtempSync, rmSync } = await import('node:fs');
      const { tmpdir } = await import('node:os');
      const { join } = await import('node:path');
      const { fileURLToPath } = await import('node:url');
      const http = await import('node:http');
      const stamps = [];
      const srv = http.createServer((req, res) => {
        req.on('data', () => {});
        req.on('end', () => {
          stamps.push(Date.now());
          if (stamps.length === 1) {
            res.writeHead(429, { 'content-type': 'application/json', 'retry-after': '1' });
            res.end(
              JSON.stringify({
                error: 'The engine is over its rate limit for the moment — try again in a minute.',
              })
            );
            return;
          }
          res.writeHead(200, { 'content-type': 'application/json' });
          res.end(
            JSON.stringify(
              certifiedTestDelivery({
                reply: 'done',
                tools: [
                  {
                    name: 'lyric_revise',
                    exit_code: 0,
                    loop_stop_reason: 'success',
                    loop_rounds: 2,
                    answers_on_record: 3,
                  },
                ],
                stopped: null,
                history: [],
                workspace: null,
                sig: 's',
              })
            )
          );
        });
      });
      await new Promise((r) => srv.listen(0, '127.0.0.1', r));
      const port = srv.address().port;
      const out = mkdtempSync(join(tmpdir(), 'battery-m223-'));
      try {
        const r = await runDriver(spawn, [
          fileURLToPath(new URL('../scripts/flash_battery.mjs', import.meta.url)),
          `--out=${out}`,
          `--base=http://127.0.0.1:${port}`,
          '--songs=1',
          '--turns=3',
          '--pace=0',
        ]);
        assert.equal(r.status, 0, `a finished song is the one green: ${r.stderr}`);
        assert.equal(stamps.length, 2, 'the 429 was retried once and the song finished');
        assert.ok(
          stamps[1] - stamps[0] >= 900,
          `the retry waited the server's 1s, not the 60s floor (${stamps[1] - stamps[0]}ms)`
        );
        const rows = readFileSync(join(out, 'song0.jsonl'), 'utf8')
          .trim()
          .split('\n')
          .map((l) => JSON.parse(l));
        const retry = rows.find((x) => 'retry' in x);
        assert.equal(retry.status, 429);
        assert.equal(retry.retry_after_s, 1);
        assert.equal(retry.waited_s, 1);
        assert.ok(/over its rate limit/.test(retry.error), 'the row quotes the limiter');
        const summary = JSON.parse(readFileSync(join(out, 'summary.json'), 'utf8'));
        assert.equal(summary.songs[0].exit_reason, 'finished');
        assert.equal(summary.songs[0].reached_stop, 0);
        assert.ok(/battery retry/.test(String(r.stdout)), 'the retry is a warning annotation');
        assert.ok(
          /battery verdict::song 0: finished/.test(String(r.stdout)),
          'the verdict is an annotation'
        );
      } finally {
        srv.close();
        rmSync(out, { recursive: true, force: true });
      }
    }
  );
  // M-223 (round 13): a turn that made calls and THEN ended on a malformed
  // hop is truncated, not dead — it continues on the next message and is
  // counted, and fail-fast does not fire on it.
  await check(
    'a malformed end after calls is a truncated turn: no fail-fast, the next message goes out, and the summary counts it',
    async () => {
      const { spawn } = await import('node:child_process');
      const { mkdtempSync, rmSync } = await import('node:fs');
      const { tmpdir } = await import('node:os');
      const { join } = await import('node:path');
      const { fileURLToPath } = await import('node:url');
      const http = await import('node:http');
      const seen = [];
      const srv = http.createServer((req, res) => {
        let body = '';
        req.on('data', (c) => (body += c));
        req.on('end', () => {
          seen.push(JSON.parse(body || '{}'));
          const n = seen.length;
          res.writeHead(200, { 'content-type': 'application/json' });
          res.end(
            JSON.stringify(
              certifiedTestDelivery(
                n === 1
                  ? {
                      reply: '',
                      tools: [
                        { name: 'lyric_plan', exit_code: 0 },
                        { name: 'lyric_revise', exit_code: 4, answers_on_record: 2 },
                      ],
                      stopped: 'MALFORMED_FUNCTION_CALL',
                      history: [{ role: 'user', parts: [{ text: 'h1' }] }],
                      workspace: null,
                      sig: 'sig1',
                    }
                  : {
                      reply: 'done',
                      tools: [
                        {
                          name: 'lyric_revise',
                          exit_code: 0,
                          loop_stop_reason: 'success',
                          loop_rounds: 1,
                          answers_on_record: 3,
                        },
                      ],
                      stopped: null,
                      history: [],
                      workspace: null,
                      sig: 'sig2',
                    }
              )
            )
          );
        });
      });
      await new Promise((r) => srv.listen(0, '127.0.0.1', r));
      const port = srv.address().port;
      const out = mkdtempSync(join(tmpdir(), 'battery-m223b-'));
      try {
        const r = await runDriver(spawn, [
          fileURLToPath(new URL('../scripts/flash_battery.mjs', import.meta.url)),
          `--out=${out}`,
          `--base=http://127.0.0.1:${port}`,
          '--songs=1',
          '--turns=3',
          '--pace=0',
        ]);
        assert.equal(r.status, 0, `the song finished on turn 1: ${r.stderr}\n${r.stdout}`);
        assert.equal(
          seen.length,
          2,
          'the truncated turn was followed by the next message, not a re-send'
        );
        assert.notEqual(seen[1].message, seen[0].message, 'the second message is CONTINUE');
        assert.equal(seen[1].sig, 'sig1', "on the truncated turn's envelope");
        const rows = readFileSync(join(out, 'song0.jsonl'), 'utf8')
          .trim()
          .split('\n')
          .map((l) => JSON.parse(l));
        assert.ok(!rows.some((x) => 'fail_fast' in x), 'no fail-fast row');
        assert.ok(!rows.some((x) => 'reask' in x), 'no user re-ask either: the turn made calls');
        const summary = JSON.parse(readFileSync(join(out, 'summary.json'), 'utf8'));
        assert.equal(summary.songs[0].truncated_turns, 1);
        assert.equal(summary.songs[0].exit_reason, 'finished');
      } finally {
        srv.close();
        rmSync(out, { recursive: true, force: true });
      }
    }
  );
  // M-224: the connector's own conversation cap (CHAT_MAX_TURNS) answers 429
  // with "start a new recipe" and no retry changes it — the round ends at once
  // with its own reason instead of four sixty-second waits.
  await check(
    "the connector's conversation cap ends the round at once with exit_reason server_turn_cap",
    async () => {
      const { spawn } = await import('node:child_process');
      const { mkdtempSync, rmSync } = await import('node:fs');
      const { tmpdir } = await import('node:os');
      const { join } = await import('node:path');
      const { fileURLToPath } = await import('node:url');
      const http = await import('node:http');
      let n = 0;
      const t0 = Date.now();
      const srv = http.createServer((req, res) => {
        req.on('data', () => {});
        req.on('end', () => {
          n++;
          if (n === 1) {
            res.writeHead(200, { 'content-type': 'application/json' });
            res.end(
              JSON.stringify(
                certifiedTestDelivery({
                  reply: '',
                  tools: [{ name: 'lyric_plan', exit_code: 0 }],
                  stopped: null,
                  history: [],
                  workspace: null,
                  sig: 's1',
                })
              )
            );
            return;
          }
          res.writeHead(429, { 'content-type': 'application/json' });
          res.end(
            JSON.stringify({ error: 'That is 12 messages — start a new recipe to keep going.' })
          );
        });
      });
      await new Promise((r) => srv.listen(0, '127.0.0.1', r));
      const port = srv.address().port;
      const out = mkdtempSync(join(tmpdir(), 'battery-m224-'));
      try {
        const r = await runDriver(spawn, [
          fileURLToPath(new URL('../scripts/flash_battery.mjs', import.meta.url)),
          `--out=${out}`,
          `--base=http://127.0.0.1:${port}`,
          '--songs=1',
          '--turns=5',
          '--pace=0',
        ]);
        assert.equal(r.status, 1, 'no song, so red');
        assert.equal(n, 2, 'the cap was not retried');
        assert.ok(Date.now() - t0 < 30_000, 'and the round did not wait on it');
        const rows = readFileSync(join(out, 'song0.jsonl'), 'utf8')
          .trim()
          .split('\n')
          .map((l) => JSON.parse(l));
        assert.ok(
          rows.some((x) => 'server_turn_cap' in x),
          'the cap is its own row'
        );
        assert.ok(!rows.some((x) => 'retry' in x), 'and no retry row');
        const summary = JSON.parse(readFileSync(join(out, 'summary.json'), 'utf8'));
        assert.equal(summary.songs[0].exit_reason, 'server_turn_cap');
        assert.equal(summary.songs[0].flags[0].flag, 'server_turn_cap');
      } finally {
        srv.close();
        rmSync(out, { recursive: true, force: true });
      }
    }
  );
  await check(
    'the re-ask is bounded: a turn that fails a third time is the failure fail-fast stops on',
    async () => {
      const { spawn } = await import('node:child_process');
      const { mkdtempSync, rmSync } = await import('node:fs');
      const { tmpdir } = await import('node:os');
      const { join } = await import('node:path');
      const { fileURLToPath } = await import('node:url');
      const http = await import('node:http');
      let n = 0;
      const srv = http.createServer((req, res) => {
        req.on('data', () => {});
        req.on('end', () => {
          n++;
          res.writeHead(200, { 'content-type': 'application/json' });
          res.end(
            JSON.stringify(
              certifiedTestDelivery({
                reply: '',
                tools: [],
                stopped: 'MALFORMED_FUNCTION_CALL',
                stopped_detail: null,
                history: [],
                workspace: null,
                sig: `s${n}`,
              })
            )
          );
        });
      });
      await new Promise((r) => srv.listen(0, '127.0.0.1', r));
      const port = srv.address().port;
      const out = mkdtempSync(join(tmpdir(), 'battery-m222b-'));
      try {
        const r = await runDriver(spawn, [
          fileURLToPath(new URL('../scripts/flash_battery.mjs', import.meta.url)),
          `--out=${out}`,
          `--base=http://127.0.0.1:${port}`,
          '--songs=1',
          '--turns=3',
          '--pace=0',
        ]);
        assert.equal(r.status, 1, 'three malformed answers to one message is the fail-fast');
        assert.equal(n, 3, 'the bound held: two re-asks, not more, and no second turn');
        const rows = readFileSync(join(out, 'song0.jsonl'), 'utf8')
          .trim()
          .split('\n')
          .map((l) => JSON.parse(l));
        const ff = rows.find((x) => 'fail_fast' in x);
        assert.ok(ff, 'a fail_fast row');
        assert.ok(
          ff.fail_fast.some((m) =>
            /with no call \(this deploy records no re-ask; 2 user re-ask\(s\) spent\)/.test(m)
          ),
          'the reason says what the deploy did, not what it might have'
        );
        const summary = JSON.parse(readFileSync(join(out, 'summary.json'), 'utf8'));
        assert.equal(summary.songs[0].user_reasks, 2);
        assert.equal(summary.songs[0].failed_fast, true);
        assert.equal(summary.songs[0].exit_reason, 'failed_fast');
      } finally {
        srv.close();
        rmSync(out, { recursive: true, force: true });
      }
    }
  );
}

{
  // M-279 — THE THIRTEEN KILLS THAT RETAINED NOTHING, AND THE TWENTY-FOUR
  // REFUSALS THAT NAMED NOTHING. Flash-battery run 34626453606 spent 7,565.0 s
  // — 64.5% of all recorded turn time — inside thirteen `lyric_revise` calls
  // that came back `exit -1, path: "killed", status: "interrupted"` and
  // nothing else: `loop_rounds`, `loop_stop_reason`, `loop_unresolved`,
  // `plan_lines`, `memo_hit` and `memo_asked` all null, and the song's
  // recovery block reading `progress_present: false, phase: null, round:
  // null`. The budget that killed them is NEVER NAMED anywhere in that
  // record — it exists only as a 599.0-599.1 s clustering — while the turn
  // wall says `stopped_detail: {seconds: 2400, cap_seconds: 2400}` and can
  // simply be read. Six of the thirteen recorded `proposer_calls: 0`: ten
  // minutes each without ever reaching the cook, and nothing saying where the
  // time went instead. And all 24 `lyric_grade` calls were exit 2 with
  // `refusal: null`, so why a grade refused cannot be asked of that record.
  //
  // Four repairs, RETENTION AND OBSERVABILITY ONLY — no grading rule, no
  // threshold, no budget value and no provider behaviour moves here. Each is
  // driven through the REAL bridge against a local fixture CLI (no paid
  // request, no model), then through the real verdict, the real tool row and
  // the real public projection; and each carries a planted mutant — the
  // pre-fix artifact, reproduced — which the new check must reject.
  const { mkdtempSync, mkdirSync, writeFileSync, copyFileSync, rmSync } = await import('node:fs');
  const { tmpdir } = await import('node:os');
  const { join } = await import('node:path');
  const { createPythonBridge, BRIDGE_STAGES, retainedOf } = await import('./python_bridge.js');
  const { _verdictInternals: M279_VERDICT } = await import('./lyric_tools.js');
  const { _agentInternals: M279_AGENT } = await import('./gemini_agent.js');
  const { projectRecord } = await import('../scripts/battery_inspect.mjs');
  const M279_KILL_MS = 1200;
  const M279_CAP_BYTES = 1048576;

  // The fixture CLI: a checkpoint the harness would stream, optionally a
  // proposer dispatch, then a stall past the deadline. Nothing here is paid,
  // nothing is a model, and the deadline is the bridge's own.
  const m279 = { dir: mkdtempSync(join(tmpdir(), 'm279-bridge-')) };
  try {
    const harnessDir = join(m279.dir, 'lyric-harness');
    mkdirSync(harnessDir);
    mkdirSync(join(m279.dir, 'mcp'));
    const workerPath = join(m279.dir, 'mcp', 'worker.py');
    copyFileSync(fileURLToPath(new URL('./worker.py', import.meta.url)), workerPath);
    writeFileSync(
      join(harnessDir, 'lyric_harness.py'),
      `import sys, os, time, json

def cli():
    mode = sys.argv[1]
    token = os.environ.get('LYRIC_CONTROL_TOKEN')
    if mode == 'flood':
        for _ in range(512):
            print('x' * 4096, flush=True)
        return 0
    print('  lyric checkpoint: ' + json.dumps({
        'transport_token': token, 'version': 1, 'status': 'proposing', 'round': 2,
        'proposals': [{'i': 1}, {'i': 2}], 'accepted_lines': [${JSON.stringify(LINES[15])}]}), flush=True)
    if mode == 'stall-in-cook':
        print('  proposer event: ' + json.dumps({
            'transport_token': token, 'model': 'fixture', 'calls': 3,
            'status': 'request', 'in_flight': True}), flush=True)
    time.sleep(30)
    return 0

if __name__ == '__main__':
    sys.exit(cli())
`
    );
    const bridge = createPythonBridge({
      python: process.env.LYRIC_PYTHON || 'python3',
      harnessDir,
      workerPath,
      harnessEnv: () => ({ ...process.env, PYTHONDONTWRITEBYTECODE: '1' }),
      timeoutMs: M279_KILL_MS,
      maxOutputBytes: M279_CAP_BYTES,
      workerEnabled: true,
    });
    m279.beforeCook = await bridge.runVerb(['stall-before-cook']);
    m279.inCook = await bridge.runVerb(['stall-in-cook']);
    // A caller deadline UNDER the tool budget: the deadline is a minimum, so
    // the cap alone cannot say which clock ended the call.
    m279.caller = await bridge.runVerb(['stall-in-cook'], {
      context: { deadlineAt: performance.now() + 900 },
    });
    m279.flood = await bridge.runVerb(['flood']);
    bridge.internals.kill();

    // A typed reader lease has its own bounded budget. An immediate local
    // protocol reply lets the real bridge expose that wall without waiting
    // ten minutes or importing a source/model pipeline into this fixture.
    const readerWorkerPath = join(m279.dir, 'mcp', 'reader-deadline-worker.py');
    writeFileSync(
      readerWorkerPath,
      `import sys, json
for line in sys.stdin:
    request = json.loads(line)
    print(json.dumps({'id': request['id'], 'code': 0, 'reader_result': {
        'status': 'yielded', 'reason': 'YIELD', 'provider_calls': 0}}), flush=True)
`
    );
    const readerBridge = createPythonBridge({
      python: process.env.LYRIC_PYTHON || 'python3',
      harnessDir,
      workerPath: readerWorkerPath,
      harnessEnv: () => ({ ...process.env, PYTHONDONTWRITEBYTECODE: '1' }),
      timeoutMs: M279_KILL_MS,
      workerEnabled: true,
    });
    const reader = (options = {}) =>
      readerBridge.runReaderLease(
        { lease_ms: 600000 },
        { onReaderCheckpoint: () => ({}), ...options }
      );
    m279.readerDefault = await reader();
    m279.readerShort = await reader({ timeoutMs: 2500 });
    m279.readerCapped = await reader({ timeoutMs: 700000 });
    m279.readerCaller = await reader({ deadlineAt: performance.now() + 900 });
    readerBridge.internals.kill();
  } catch (error) {
    m279.error = error;
  }

  // The verdict and the tool row a battery actually banks, and the public
  // projection read back off a record on disk — the real three layers.
  const m279Row = (result) => M279_AGENT.loopFields(M279_VERDICT.verdictOf(result));
  const m279Projected = (tools) => {
    const dir = mkdtempSync(join(tmpdir(), 'm279-record-'));
    try {
      writeFileSync(join(dir, 'run.json'), JSON.stringify({ mode: 'raw', started: null }));
      writeFileSync(join(dir, 'song0.checkpoint.json'), JSON.stringify({ song: 0, state: {} }));
      writeFileSync(
        join(dir, 'song0.jsonl'),
        JSON.stringify({ turn: 0, ms: 599_050, tools }) + '\n'
      );
      return projectRecord(dir).songs[0].turns[0].tools;
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  };
  const m279Ran = () =>
    assert.ok(!m279.error, `the M-279 bridge fixture ran: ${m279.error?.stack || ''}`);

  await check(
    'M-279 (1): a killed call hands back the progress it HAD — phase, round, proposals, accepted lines',
    () => {
      m279Ran();
      const killed = m279.inCook;
      assert.equal(killed.code, -1, 'the fixture was killed, exactly as the thirteen were');
      assert.equal(killed.path, 'killed');
      assert.equal(killed.timed_out, true);
      assert.ok(
        killed.retained,
        'the kill carries a retention record at all — pre-fix it carried none'
      );
      assert.deepEqual(
        {
          phase: killed.retained.phase,
          round: killed.retained.round,
          completed_proposals: killed.retained.completed_proposals,
          accepted_lines: killed.retained.accepted_lines,
          proposer_calls: killed.retained.proposer_calls,
        },
        {
          phase: 'proposing',
          round: 2,
          completed_proposals: 2,
          accepted_lines: 1,
          proposer_calls: 3,
        },
        'everything the capture had already observed when the deadline fired'
      );
      // NOTHING IS INVENTED: a call that observed no control record keeps
      // its nulls (doctrine 20 — absent is not zero).
      assert.deepEqual(retainedOf({}), {
        stage: 'spawned',
        phase: null,
        round: null,
        completed_proposals: null,
        accepted_lines: null,
        proposer_calls: null,
        proposer_in_flight: null,
      });
      const [projected] = m279Projected([{ name: 'lyric_revise', ...m279Row(killed) }]);
      assert.deepEqual(
        [
          projected.retained.phase,
          projected.retained.round,
          projected.retained.completed_proposals,
          projected.retained.accepted_lines,
        ],
        ['proposing', 2, 2, 1],
        'and it survives the verdict, the tool row and the public projection'
      );
      // THE PLANTED MUTANT: the pre-fix record, reproduced — the bridge
      // stamped no retention, so the verdict carried none and the row was
      // the thirteen kills' row exactly.
      const mutant = { ...killed };
      delete mutant.retained;
      const [mutated] = m279Projected([{ name: 'lyric_revise', ...m279Row(mutant) }]);
      assert.equal(mutated.retained, null, 'pre-fix: ten minutes, and the record holds nothing');
      assert.notEqual(projected.retained, null, '...which is exactly what this check now rejects');
    }
  );

  await check(
    'M-279 (2): the tool budget is NAMED on the kill, with the clock that bound it',
    () => {
      m279Ran();
      const wall = m279.inCook.tool_deadline;
      assert.ok(wall, 'the kill names a wall at all — pre-fix it named none');
      assert.equal(wall.tool_budget_ms, M279_KILL_MS, 'the budget this bridge was given, reported');
      assert.equal(wall.cap_ms, M279_KILL_MS, 'and it is the cap that actually bound the call');
      assert.equal(wall.bound_by, 'tool_budget');
      assert.ok(
        wall.elapsed_ms >= M279_KILL_MS,
        `${wall.elapsed_ms} ms against a ${wall.cap_ms} ms wall, both on the record`
      );
      // The deadline is a MINIMUM of the tool budget and any caller deadline
      // less its delivery reserve, so a number alone would still not say
      // which wall this was. A caller deadline underneath it binds instead.
      const caller = m279.caller.tool_deadline;
      assert.equal(caller.bound_by, 'caller_deadline');
      assert.ok(
        caller.cap_ms < caller.tool_budget_ms,
        `${caller.cap_ms} < ${caller.tool_budget_ms}`
      );
      assert.equal(
        caller.tool_budget_ms,
        M279_KILL_MS,
        'the budget VALUE is reported, never moved'
      );
      assert.equal(wall.caller_deadline_ms, null);
      assert.equal(wall.reserve_ms, 0, 'without a caller deadline there is no delivery reserve');
      const callerMinimum = (deadline) => {
        assert.ok(deadline.caller_deadline_ms > 0);
        assert.ok(
          Math.abs(deadline.reserve_ms - Math.min(1000, deadline.caller_deadline_ms * 0.05)) <= 1,
          'the delivery reserve is five percent of the remaining caller wall, capped at one second'
        );
        assert.ok(
          Math.abs(
            deadline.cap_ms -
              Math.min(deadline.tool_budget_ms, deadline.caller_deadline_ms - deadline.reserve_ms)
          ) <= 1,
          'the actual cap is the minimum of this family budget and the caller wall less its reserve'
        );
      };
      callerMinimum(caller);
      for (const [result, budget] of [
        [m279.readerDefault, 605000],
        [m279.readerShort, 2500],
        [m279.readerCapped, 605000],
      ]) {
        assert.equal(result.code, 0, `the typed local reader fixture answered: ${result.stderr}`);
        assert.equal(result.path, 'warm-reader', 'reader work cannot enter a cold replay');
        assert.equal(result.reader_result.provider_calls, 0);
        assert.equal(result.tool_deadline.tool_budget_ms, budget);
        assert.equal(result.tool_deadline.cap_ms, budget);
        assert.equal(result.tool_deadline.bound_by, 'tool_budget');
      }
      assert.equal(m279.readerCaller.code, 0);
      assert.equal(m279.readerCaller.tool_deadline.tool_budget_ms, 605000);
      assert.equal(m279.readerCaller.tool_deadline.bound_by, 'caller_deadline');
      callerMinimum(m279.readerCaller.tool_deadline);
      const [projected] = m279Projected([{ name: 'lyric_revise', ...m279Row(m279.inCook) }]);
      assert.equal(projected.tool_deadline.cap_seconds, M279_KILL_MS / 1000);
      assert.equal(projected.tool_deadline.bound_by, 'tool_budget');
      assert.ok(projected.tool_deadline.elapsed_seconds >= projected.tool_deadline.cap_seconds);
      // THE PLANTED MUTANT: the pre-fix record — the wall appears nowhere,
      // and a reader is left inferring it from a cluster of like timings.
      const mutant = { ...m279.inCook };
      delete mutant.tool_deadline;
      const [mutated] = m279Projected([{ name: 'lyric_revise', ...m279Row(mutant) }]);
      assert.equal(mutated.tool_deadline, null, 'pre-fix: the kill named no wall at all');
      assert.ok(
        mutated.ms >= M279_KILL_MS / 1000,
        '...leaving only the elapsed seconds a reader has to CLUSTER, as M-279 had to at 599.0'
      );
    }
  );

  await check(
    'M-279 (3): a coarse stage says WHERE the ten minutes went, in closed identifiers',
    () => {
      m279Ran();
      assert.ok(
        Array.isArray(BRIDGE_STAGES) && m279.beforeCook.retained && m279.inCook.retained,
        'the bridge declares a closed stage vocabulary and stamps it on both kills'
      );
      const before = m279.beforeCook.retained.stage;
      const inside = m279.inCook.retained.stage;
      assert.equal(before, 'proposing', 'this kill never reached the cook');
      assert.equal(inside, 'proposer_call', '...and this one died waiting on it');
      assert.notEqual(before, inside, 'the two ten-minute kills are no longer the same row');
      assert.equal(m279.beforeCook.retained.proposer_calls, null, 'and absent is still not zero');
      // THIS ROW IS PROJECTED INTO A PUBLIC JOB LOG: identifier-shaped,
      // closed, carrying no lyric, no model text and no capability.
      for (const stage of BRIDGE_STAGES) assert.match(stage, /^[a-z][a-z_]*$/);
      assert.ok(BRIDGE_STAGES.includes(before) && BRIDGE_STAGES.includes(inside));
      const [p1] = m279Projected([{ name: 'lyric_revise', ...m279Row(m279.beforeCook) }]);
      const [p2] = m279Projected([{ name: 'lyric_revise', ...m279Row(m279.inCook) }]);
      assert.notEqual(p1.retained.stage, p2.retained.stage, 'the projection localises the stall');
      const [unknown] = m279Projected([
        { name: 'lyric_revise', retained: { stage: 'a private capability name' } },
      ]);
      assert.equal(unknown.retained.stage, 'other', 'an unnamed stage is `other`, never printed');
      // THE PLANTED MUTANT: the pre-fix record — no stage, and the six
      // proposer-less kills read identically to the seven that reached the cook.
      const strip = (result) => {
        const mutant = { ...result, retained: { ...result.retained } };
        delete mutant.retained.stage;
        return mutant;
      };
      const [m1] = m279Projected([{ name: 'lyric_revise', ...m279Row(strip(m279.beforeCook)) }]);
      const [m2] = m279Projected([{ name: 'lyric_revise', ...m279Row(strip(m279.inCook)) }]);
      assert.equal(m1.retained.stage, null);
      assert.equal(m2.retained.stage, null, 'pre-fix: both kills, one indistinguishable row');
    }
  );

  await check(
    'M-279 (4): an exit-2 verb retains its refusal headline; the projector classifies and never prints it',
    () => {
      m279Ran();
      // The reachable exit 2 that carries NO authenticated record: the
      // connector's own output-cap refusal, driven through the real bridge.
      assert.equal(m279.flood.code, 2);
      assert.equal(m279.flood.lyric_result, undefined, 'an overflow has no authenticated verdict');
      assert.match(
        M279_VERDICT.verdictOf(m279.flood).refusal,
        /printed more than this connector can carry/,
        'the printed headline is retained where the record cannot speak'
      );
      // The authenticated headline still WINS where the record carries one.
      assert.equal(
        M279_VERDICT.verdictOf({
          code: 2,
          stdout: '  REFUSED — a printed headline\n',
          stderr: '',
          lyric_result: {
            version: 1,
            status: 'refused',
            refusal: 'CREATION_PLAN: the authenticated one',
          },
        }).refusal,
        'CREATION_PLAN: the authenticated one'
      );
      // ...and an exit 2 that printed no report at all keeps its last stderr line.
      assert.equal(
        M279_VERDICT.verdictOf({
          code: 2,
          stdout: '',
          stderr: 'usage: lyric_harness.py\nlyric_harness.py: error: the reason\n',
        }).refusal,
        'lyric_harness.py: error: the reason'
      );
      // THE PROJECTION CLASSIFIES AND NEVER PRINTS: a refusal can quote a
      // private title, a lyric or a capability (battery_inspect.mjs's header).
      const secret = `CREATION_PLAN: the song "${TITLES[2]}" carries no plan on record`;
      const mismatch =
        'the plan declares 13 line(s) and the draft carries 5 — they must be the same song.';
      const refusedRow = (headline) => ({
        name: 'lyric_grade',
        ...m279Row({ code: 2, stdout: `  REFUSED — ${headline}\n`, stderr: '' }),
      });
      const rows = m279Projected([
        refusedRow(secret),
        refusedRow(mismatch),
        refusedRow('an unrecognised headline'),
      ]);
      assert.deepEqual(Object.keys(rows[0].refusal).sort(), ['category', 'group', 'source']);
      assert.equal(rows[0].refusal.source, 'harness');
      assert.equal(rows[0].refusal.category, 'CREATION_PLAN');
      assert.equal(rows[1].refusal.category, 'PLAN_DRAFT_LINE_COUNT');
      assert.deepEqual([rows[1].refusal.expected_lines, rows[1].refusal.actual_lines], [13, 5]);
      assert.equal(rows[2].refusal.category, 'unclassified', 'an unknown cause is not inferred');
      assert.ok(rows[2].refusal.group > 0, '...it gets a local equality group instead');
      const printed = JSON.stringify(rows);
      assert.ok(
        !printed.includes(TITLES[2]) && !printed.includes('unrecognised headline'),
        'the projector prints the classification and never the headline'
      );
      const chatSrc = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
      assert.ok(
        /refusal: c\.refusal \?\? null,/.test(chatSrc) &&
          /tool_deadline: c\.tool_deadline \?\? null,/.test(chatSrc) &&
          /retained: c\.retained \?\? null,/.test(chatSrc),
        'the battery row copies all three by name, as it copies the M-216 fields'
      );
      // THE PLANTED MUTANT: the pre-fix row — exit 2 with `refusal: null`,
      // which is the shape all 24 of run 34626453606's grade calls were
      // banked in, and the reason its first and third questions cannot be asked.
      const [mutated] = m279Projected([{ name: 'lyric_grade', exit_code: 2, refusal: null }]);
      assert.equal(mutated.refusal, null, 'pre-fix: exit 2, and no reason on the record at all');
    }
  );

  rmSync(m279.dir, { recursive: true, force: true });
}

{
  // THE DEPLOY RE-RUN GUARD, DRIVEN — `MISSING.md` M-187 (b), owed by that
  // entry's 2026-09-02 addendum and paid here. `scripts/deploy_guard.sh` and
  // `scripts/last_deployed_sha.sh` shipped exercised only in a throwaway
  // repository against a hand-written `gh` shim, which is a measurement
  // nobody can re-run: NO GATE READ EITHER SCRIPT, so a regression in the one
  // decision standing between a re-run of a push's CI run and a needless
  // rebuild-and-restart of the live connector would have gone red nowhere.
  // These checks build a REAL temporary git repository per case and run the
  // REAL scripts against it, with a `gh` on PATH replaying the run shapes the
  // API actually returns. Nothing here reads the network, the live
  // repository, or the deployed service.
  //
  // WHY IN THIS FILE. mcp/test.mjs is the connector's own suite and CI runs
  // it (`npm run test` -> `test:serial` -> `test:connector`), and the guard is
  // the last thing between a green CI run and a POST that restarts the
  // connector. The shape is `scripts/check_publish_guard.js`'s, one service
  // over, and the wiring check at the end is that file's §7 lesson.
  //
  // EMPIRICALLY VERIFIED TWO-SIDED, 2026-09-02 — doctrine 48 one layer in: a
  // check that cannot fail enforces nothing, and a rule enforced by nothing is
  // followed as often as someone remembers it. Five defects were reintroduced
  // into the two scripts in turn, and the scripts restored byte-identical
  // afterwards; each named exactly the checks it should and no others.
  // Striking the same-sha block: the ALREADY-ASKED
  // check red at `0 !== 10` (plus the mutant check, which can no longer find
  // the block to strike). Reading an absent record as a match (`-n … &&` ->
  // `-z … ||`): the NO-RECORD check and the FAILING-gh check red at
  // `10 !== 0`. Hoisting the same-sha test above the ordering test: the
  // BEHIND-THE-TIP check red, alone, and the mutant check still green —
  // the ordering assertion is the only thing that sees it. Dropping
  // `select(.id != $SKIP)` from the lookup: the SKIP check red on the run in
  // flight being asked about. Widening `grep -qx success` to accept `skipped`
  // and `failure`: the SKIP check red, returning the stood-down run's sha
  // instead of the record's.
  const { mkdtempSync, writeFileSync, chmodSync, rmSync, existsSync } = await import('node:fs');
  const { tmpdir } = await import('node:os');
  const { join } = await import('node:path');

  const GUARD = fileURLToPath(new URL('../scripts/deploy_guard.sh', import.meta.url));
  const LOOKUP = fileURLToPath(new URL('../scripts/last_deployed_sha.sh', import.meta.url));
  const DEPLOY = 0;
  const STAND_DOWN = 10;
  const trash = [];

  // A git environment that cannot read the box's own config: a global signing
  // key or a commit template would otherwise decide whether these commits
  // exist at all.
  const GIT_ENV = {
    GIT_AUTHOR_NAME: 'T',
    GIT_AUTHOR_EMAIL: 't@e',
    GIT_COMMITTER_NAME: 'T',
    GIT_COMMITTER_EMAIL: 't@e',
    GIT_CONFIG_GLOBAL: '/dev/null',
    GIT_CONFIG_SYSTEM: '/dev/null',
  };
  // The suite itself runs inside a git worktree, so GIT_DIR or GIT_WORK_TREE
  // leaking in would point the guard at THIS repository and every case below
  // would measure the wrong tree.
  const cleanEnv = () => {
    const e = { ...process.env, ...GIT_ENV };
    delete e.GIT_DIR;
    delete e.GIT_WORK_TREE;
    delete e.LAST_DEPLOYED_SHA;
    delete e.LIVE_SHA;
    return e;
  };

  // A repository with `main` and a real `refs/remotes/origin/main`, which is
  // the ref the guard asks about — deploy-connector.yml checks out at
  // fetch-depth 0 precisely so `merge-base` and `rev-list --count` can be
  // answered about it.
  const makeRepo = () => {
    const dir = mkdtempSync(join(tmpdir(), 'deployguard-'));
    trash.push(dir);
    const git = (...args) =>
      execFileSync('git', args, { cwd: dir, encoding: 'utf8', env: cleanEnv() }).trim();
    git('init', '-q', '-b', 'main');
    const commit = (msg, body) => {
      writeFileSync(join(dir, 'file.txt'), body);
      git('add', '-A');
      git('commit', '-q', '-m', msg);
      return git('rev-parse', 'HEAD');
    };
    const setOrigin = () => git('update-ref', 'refs/remotes/origin/main', 'HEAD');
    const base = commit('base', 'v1\n');
    setOrigin();
    return { dir, git, commit, setOrigin, base };
  };

  // `bash scripts/deploy_guard.sh --verbose` is the exact invocation in
  // deploy-connector.yml, and --verbose is load-bearing here: the sentence
  // saying the same-sha check DID NOT RUN only prints under it.
  const runGuard = (dir, built, last, script = GUARD, live) => {
    const env = cleanEnv();
    env.BUILT_SHA = built;
    if (last !== undefined) env.LAST_DEPLOYED_SHA = last;
    // M-289: the live commit is the new input, and it is OPTIONAL on purpose —
    // every case above this line passes none and must keep its old answer.
    if (live !== undefined) env.LIVE_SHA = live;
    try {
      // stderr is CAPTURED, not inherited: a case that deliberately drives a
      // refusal would otherwise print the refusal into the suite's own log and
      // read as a failure to anyone skimming it.
      const out = execFileSync('bash', [script, '--verbose'], {
        cwd: dir,
        encoding: 'utf8',
        env,
        stdio: ['ignore', 'pipe', 'pipe'],
      });
      return { code: 0, out };
    } catch (e) {
      return { code: e.status, out: (e.stdout || '') + (e.stderr || '') };
    }
  };

  // The `gh` the lookup calls, replaying what `gh api --jq` PRINTS for the two
  // requests the script makes. It replays the API, not the script's own logic:
  // the run-list request applies the `select(.id != N)` the script wrote into
  // its own jq expression, and the jobs request answers with that run's
  // `Deploy` step conclusion exactly as the API reports it — `null` for a step
  // that has not concluded, nothing at all when the run has no such step.
  // Every request is logged, so a case can assert WHICH runs were asked about.
  const shimDir = mkdtempSync(join(tmpdir(), 'ghshim-'));
  trash.push(shimDir);
  writeFileSync(
    join(shimDir, 'gh'),
    `#!${process.execPath}
const fs = require('fs');
const log = process.env.GH_SHIM_LOG;
const args = process.argv.slice(2);
if (log) fs.appendFileSync(log, args.join(' ') + '\\n');
if (process.env.GH_SHIM_FAIL === '1') {
  process.stderr.write('gh: HTTP 403: Resource not accessible by integration\\n');
  process.exit(1);
}
if (args[0] !== 'api') process.exit(64);
const url = args[1];
const jq = args.includes('--jq') ? args[args.indexOf('--jq') + 1] : '';
const runs = JSON.parse(process.env.GH_SHIM_RUNS || '[]');
let m;
if (/\\/actions\\/workflows\\/[^/]+\\/runs\\?/.test(url)) {
  const skip = (m = /select\\(\\.id != (\\d+)\\)/.exec(jq)) ? Number(m[1]) : null;
  const rows = runs.filter((r) => r.id !== skip).map((r) => r.id + ' ' + r.sha);
  process.stdout.write(rows.length ? rows.join('\\n') + '\\n' : '');
} else if ((m = /\\/actions\\/runs\\/(\\d+)\\/jobs$/.exec(url))) {
  const run = runs.find((r) => r.id === Number(m[1]));
  if (run && 'deploy' in run) process.stdout.write(String(run.deploy) + '\\n');
} else {
  process.stderr.write('gh shim: unexpected request ' + url + '\\n');
  process.exit(65);
}
`
  );
  chmodSync(join(shimDir, 'gh'), 0o755);

  const runLookup = ({ runs, runId, fail, log }) => {
    const env = cleanEnv();
    env.PATH = `${shimDir}:${process.env.PATH}`;
    env.GITHUB_REPOSITORY = 'WeningerII/CodexMusica';
    env.GH_TOKEN = 'the-shim-never-reads-this';
    env.GH_SHIM_RUNS = JSON.stringify(runs || []);
    if (runId !== undefined) env.GITHUB_RUN_ID = String(runId);
    if (fail) env.GH_SHIM_FAIL = '1';
    if (log) env.GH_SHIM_LOG = log;
    try {
      const out = execFileSync('bash', [LOOKUP], {
        encoding: 'utf8',
        env,
        stdio: ['ignore', 'pipe', 'pipe'],
      });
      return { code: 0, out };
    } catch (e) {
      return { code: e.status, out: (e.stdout || '') + (e.stderr || '') };
    }
  };

  // The run history as the API hands it back, newest first and ALREADY
  // filtered to `status=success` — a STOOD-DOWN run is a successful run whose
  // `Deploy` step was skipped, which is exactly why the step conclusion and
  // not the run status is what decides. Verified against the live API on
  // 2026-09-02: run #26 shows `Deploy: success / Stood down: skipped`, #21 the
  // reverse.
  const HISTORY = (tip, prior) => [
    { id: 100, sha: tip, deploy: null }, // this very run: Deploy has not concluded
    { id: 99, sha: tip, deploy: 'skipped' }, // stood down — Render was never asked
    { id: 98, sha: tip, deploy: 'failure' }, // asked, and refused
    { id: 97, sha: prior, deploy: 'success' }, // the record
    { id: 96, sha: 'c'.repeat(40), deploy: 'success' }, // older still
  ];

  await check(
    'deploy guard: the tip with no record on file deploys, and SAYS the check did not run',
    () => {
      // Doctrine 20 in one exit code: an absent record is UNKNOWN, and an
      // unknown must never read as a match. Both shapes the caller can produce
      // are driven — the variable unset, and the EMPTY STRING
      // deploy-connector.yml actually passes when the lookup found nothing or
      // could not be read at all.
      const r = makeRepo();
      for (const [label, last] of [
        ['unset', undefined],
        ['empty', ''],
      ]) {
        const res = runGuard(r.dir, r.base, last);
        assert.equal(res.code, DEPLOY, `${label}: an unknown record must deploy — ${res.out}`);
        assert.match(
          res.out,
          /the same-sha check did not run/,
          `${label}: and the guard must SAY the check did not run rather than pass in silence`
        );
      }
    }
  );

  await check(
    'deploy guard: the tip with a record that DIFFERS deploys, and names the record',
    () => {
      const r = makeRepo();
      const other = 'd'.repeat(40);
      const res = runGuard(r.dir, r.base, other);
      assert.equal(res.code, DEPLOY, `a different last-accepted sha must not block: ${res.out}`);
      assert.ok(res.out.includes(other) && /differs/.test(res.out), res.out);
    }
  );

  await check(
    'deploy guard: the tip that IS the last sha Render was asked for stands down at 10, naming both',
    () => {
      // The re-run M-187 (b) is about. A re-run of a push's CI run keeps
      // `event == 'push'`, so the workflow's own condition cannot see it, and
      // the tip-of-main test cannot either — an unchanged tip IS the tip.
      const r = makeRepo();
      const res = runGuard(r.dir, r.base, r.base);
      assert.equal(res.code, STAND_DOWN, `an already-asked sha must stand down: ${res.out}`);
      assert.match(res.out, /STAND DOWN/, res.out);
      assert.match(res.out, /built:\s+/, 'the message names the built sha');
      assert.match(res.out, /last accepted:\s+/, '...and the sha Render was already asked for');
      assert.ok(
        (res.out.match(new RegExp(r.base, 'g')) || []).length >= 2,
        'both lines carry a sha, so the log says WHICH tree is being refused'
      );
    }
  );

  await check(
    'deploy guard: a sha BEHIND the tip stands down on ORDERING, and that test fires first',
    () => {
      // The ordering hazard is the older question and the guard asks it FIRST.
      // This case makes the two answers contradict on purpose —
      // LAST_DEPLOYED_SHA equals the built sha, so the same-sha rule would also
      // stand down — and then demands the ORDERING message. A guard that asked
      // the cheaper question first would still exit 10 here and would tell the
      // reader the wrong reason for a whole class of runs.
      const r = makeRepo();
      const built = r.base;
      r.commit('a later merge lands on main', 'v2\n');
      r.setOrigin();
      const res = runGuard(r.dir, built, built);
      assert.equal(res.code, STAND_DOWN, `a superseded tree must not deploy: ${res.out}`);
      assert.match(res.out, /behind main's tip by 1 commit/, res.out);
      assert.ok(
        !/last accepted/.test(res.out),
        'and the ordering answer must not arrive wearing the same-sha reason'
      );
    }
  );

  // ───────────────────────────────────────────────────────────────────────
  // M-289 — THE GUARD WAS ENFORCING THE WRONG INVARIANT.
  //
  // What it wants is that the connector never goes BACKWARDS. What it asked
  // was that the commit being promoted is EXACTLY the tip of main, which is a
  // far stronger thing and, on a tree that merges faster than a qualification
  // runs, an unsatisfiable one. Measured: qualification #14 ran 2 h 44 m over
  // 9384e76a, #279 merged 59 minutes before it finished, and deploy run #104
  // downloaded the image, bound the qualification, resolved the release URL
  // and was then refused by this guard. Live stayed on 42f020e6 for 33 h while
  // main reached 64d32b20 — six connector-touching commits, including the
  // surface consolidation that moved three session tools onto /mcp — with
  // every workflow in the repository green.
  //
  // The cases below drive the rule that replaces it: an advance ships, a
  // rollback does not, and NOTHING changes when the live commit is unknown.
  // ───────────────────────────────────────────────────────────────────────

  await check(
    'deploy guard: a tree BEHIND the tip but AHEAD of live deploys — the case that was refused',
    () => {
      // Deploy run #104 in miniature, and the whole point of M-289. The
      // qualified commit is no longer the tip, so the old rule refused it;
      // it is a strict descendant of what is running, so promoting it can
      // only move the connector forwards.
      const r = makeRepo();
      const built = r.commit('the qualified merge', 'v2\n');
      r.setOrigin();
      r.commit('a merge that landed DURING the qualification', 'v3\n');
      r.setOrigin();
      const res = runGuard(r.dir, built, undefined, GUARD, r.base);
      assert.equal(res.code, DEPLOY, `an advance on live must deploy: ${res.out}`);
      assert.match(res.out, /advances the live connector by 1 commit/, res.out);
      // and it must SAY it is not reaching the tip, so nobody reads a deploy
      // as "the connector is now current" when one commit still separates them
      assert.match(res.out, /does not reach it/, res.out);
    }
  );

  await check(
    'deploy guard: a tree BEHIND live is refused as a ROLLBACK, and says so in those terms',
    () => {
      // The hazard the file exists for, now asked directly instead of being
      // implied by tip-equality. A later-finishing older run is exactly how a
      // live service goes back in time.
      const r = makeRepo();
      const built = r.base;
      const live = r.commit('what is already running', 'v2\n');
      r.setOrigin();
      const res = runGuard(r.dir, built, undefined, GUARD, live);
      assert.equal(res.code, STAND_DOWN, `a rollback must stand down: ${res.out}`);
      assert.match(res.out, /BEHIND the live connector by 1 commit/, res.out);
      assert.match(res.out, /BACKWARDS/, 'the refusal names the hazard, not just the ordering');
      assert.ok(res.out.includes(live), 'and names the live commit being protected');
    }
  );

  await check(
    'deploy guard: the tree ALREADY LIVE stands down without claiming an ordering problem',
    () => {
      const r = makeRepo();
      r.setOrigin();
      const res = runGuard(r.dir, r.base, undefined, GUARD, r.base);
      assert.equal(res.code, STAND_DOWN, `re-serving the same tree must stand down: ${res.out}`);
      assert.match(res.out, /already serves/, res.out);
      assert.ok(
        !/behind main's tip/.test(res.out),
        'an already-live tree is not an ordering refusal and must not borrow that reason'
      );
    }
  );

  await check(
    'deploy guard: an UNKNOWN live commit changes nothing — the tip rule still decides',
    () => {
      // Doctrine 20 at the new input. Three shapes of "unknown" are driven —
      // unset, empty, and a sha this repository has never heard of — and all
      // three must land on the pre-M-289 answer, because a guard that cannot
      // see the live process must be no weaker than it was before it could.
      const r = makeRepo();
      const behind = r.base;
      const tip = r.commit('main moves on', 'v2\n');
      r.setOrigin();
      const absent = 'e'.repeat(40);
      for (const [label, live] of [
        ['unset', undefined],
        ['empty', ''],
        ['not a commit here', absent],
      ]) {
        const superseded = runGuard(r.dir, behind, undefined, GUARD, live);
        assert.equal(
          superseded.code,
          STAND_DOWN,
          `${label}: a superseded tree must still stand down — ${superseded.out}`
        );
        assert.match(
          superseded.out,
          /behind main's tip by 1 commit/,
          `${label}: ${superseded.out}`
        );
        const atTip = runGuard(r.dir, tip, undefined, GUARD, live);
        assert.equal(atTip.code, DEPLOY, `${label}: the tip must still deploy — ${atTip.out}`);
      }
      // ...and the unreadable sha must SAY it was discarded rather than be
      // quietly treated as an answer.
      const noisy = runGuard(r.dir, tip, undefined, GUARD, absent);
      assert.match(noisy.out, /is not a commit in this repo/, noisy.out);
    }
  );

  await check(
    'deploy guard: a live commit on a DIVERGENT history is refused, not guessed at',
    () => {
      // Neither contains the other, so there is no advance to make and no way
      // to tell which is newer. Shipping on a coin flip here is the rollback
      // this guard refuses, arriving with a reason that sounds fine.
      const r = makeRepo();
      const tip = r.commit('main', 'v2\n');
      r.setOrigin();
      r.git('checkout', '-q', '--detach', r.base);
      const orphan = r.commit('a tree that never landed on main', 'sideways\n');
      r.git('checkout', '-q', 'main');
      const res = runGuard(r.dir, tip, undefined, GUARD, orphan);
      assert.equal(res.code, STAND_DOWN, `divergent histories must stand down: ${res.out}`);
      assert.match(res.out, /DIVERGENT histories/, res.out);
    }
  );

  await check(
    'deploy guard: an off-main tree is still refused even when it would advance live',
    () => {
      // The monotonic rule must not become a way around "this ref is not on
      // main": being newer than the live commit is not the same as being a
      // commit this branch is entitled to ship.
      //
      // THIS ONE IS A CONSERVATION CHECK AND PASSES BOTH BEFORE AND AFTER
      // M-289, which is the point: the other five cases here fail against the
      // guard as it stood, and this is the assertion that the relaxation did
      // not take a refusal away with it.
      const r = makeRepo();
      r.setOrigin();
      r.git('checkout', '-q', '--detach', r.base);
      const orphan = r.commit('newer than live, but not on main', 'sideways\n');
      r.git('checkout', '-q', 'main');
      const res = runGuard(r.dir, orphan, undefined, GUARD, r.base);
      assert.equal(res.code, STAND_DOWN, `an off-main tree must stand down: ${res.out}`);
      assert.match(res.out, /NOT an ancestor of main's tip/, res.out);
    }
  );

  await check(
    'last_deployed_sha: the run in flight is skipped, and so is every Deploy that did not conclude success',
    () => {
      const tip = 'a'.repeat(40);
      const prior = 'b'.repeat(40);
      const log = join(shimDir, 'calls.log');
      if (existsSync(log)) rmSync(log);
      const res = runLookup({ runs: HISTORY(tip, prior), runId: 100, log });
      assert.equal(
        res.code,
        0,
        `the lookup answers, or says nothing; it does not error: ${res.out}`
      );
      assert.equal(
        res.out.trim(),
        prior,
        'the record is the newest run whose Deploy step concluded success'
      );
      const calls = readFileSync(log, 'utf8');
      assert.ok(
        !/actions\/runs\/100\/jobs/.test(calls),
        'the run in flight is filtered out of the list, so its own pending Deploy is never even asked about'
      );
      assert.ok(
        /actions\/runs\/99\/jobs/.test(calls) && /actions\/runs\/98\/jobs/.test(calls),
        'the stood-down and the refused runs WERE asked about — they are skipped on their conclusion, not by luck'
      );
      assert.ok(
        !/actions\/runs\/96\/jobs/.test(calls),
        'and the walk stops at the first success instead of reading the whole history'
      );
      // No accepted deploy anywhere on record is check (a)'s input, and it is
      // a silent success, never an error.
      const none = runLookup({ runs: HISTORY(tip, prior).slice(0, 3), runId: 100 });
      assert.equal(none.code, 0, 'a history holding no accepted deploy exits 0');
      assert.equal(none.out.trim(), '', '...and prints nothing, which the caller reads as UNKNOWN');
    }
  );

  await check(
    'last_deployed_sha: a gh that FAILS is unknown, and unknown deploys rather than matching',
    () => {
      // The API refusing to answer is the case that must collapse into neither
      // "no match" nor "match". The lookup exits non-zero and prints no sha;
      // deploy-connector.yml turns that into an empty LAST_DEPLOYED_SHA with a
      // WARNING, and the guard then deploys and says the check did not run.
      // Driven end to end here rather than asserted about the source.
      const res = runLookup({
        runs: HISTORY('a'.repeat(40), 'b'.repeat(40)),
        runId: 100,
        fail: true,
      });
      assert.notEqual(res.code, 0, 'a failing gh must not exit 0 carrying an empty answer');
      assert.equal(
        /^[0-9a-f]{40}$/m.test(res.out.trim()),
        false,
        'and it must print no sha at all — an unreadable history is not a value'
      );
      const r = makeRepo();
      const after = runGuard(r.dir, r.base, '');
      assert.equal(after.code, DEPLOY, `the unreadable case deploys: ${after.out}`);
      assert.match(after.out, /the same-sha check did not run/);
    }
  );

  await check(
    'the same-sha rule is load-bearing in BOTH directions (the two planted mutants)',
    () => {
      // A check that cannot fail enforces nothing — doctrine 48 one layer in,
      // and the shape the COPY-set check above answers the same way. The guard
      // is fed
      // its own two defects here — the comparison struck, and an absent record
      // read as a match — and each must flip exactly one of the answers above.
      const text = readFileSync(GUARD, 'utf8');
      const runMutant = (name, body, dir, built, last) => {
        const p = join(shimDir, name);
        writeFileSync(p, body);
        chmodSync(p, 0o755);
        return runGuard(dir, built, last, p);
      };

      // MUTANT 1 — the same-sha block deleted, which is the guard exactly as it
      // stood before M-187 (b). The already-asked tip deploys once more.
      const struck = text.replace(
        /^ {2}if \[ -n "\$\{LAST_DEPLOYED_SHA:-\}" \][\s\S]*?\n {2}fi\n/m,
        ''
      );
      assert.notEqual(struck, text, 'the same-sha block is there to be struck');
      const r1 = makeRepo();
      assert.equal(
        runMutant('mutant_struck.sh', struck, r1.dir, r1.base, r1.base).code,
        DEPLOY,
        'with the comparison gone the guard redeploys the sha Render was already asked for — the defect, reproduced'
      );

      // MUTANT 2 — an absent record counted as a match. The tip with nothing on
      // file stands down, which would stall the deploy of a commit nobody has
      // ever shipped every time the history could not be read.
      const greedy = text.replace(
        '[ -n "${LAST_DEPLOYED_SHA:-}" ] && [ "$BUILT" = "$LAST_DEPLOYED_SHA" ]',
        '[ -z "${LAST_DEPLOYED_SHA:-}" ] || [ "$BUILT" = "$LAST_DEPLOYED_SHA" ]'
      );
      assert.notEqual(greedy, text, 'the unknown-is-not-a-match guard is there to be broken');
      const r2 = makeRepo();
      assert.equal(
        runMutant('mutant_greedy.sh', greedy, r2.dir, r2.base, '').code,
        STAND_DOWN,
        'reading an absent record as a match stands down on a commit that was never deployed — the other defect'
      );
    }
  );

  await check(
    'deploy-connector.yml preserves main ordering without treating the same SHA as the same tested image',
    () => {
      // check_publish_guard.js §7's lesson, learned there the expensive way:
      // the publish guard's first live run refused to decide because
      // BUILT_SHA was a plain shell variable the child process never saw. A
      // suite that proves the script while its only caller is broken is a
      // green suite over a broken pipeline.
      const wf = readFileSync(
        fileURLToPath(new URL('../.github/workflows/deploy-connector.yml', import.meta.url)),
        'utf8'
      );
      const code = wf
        .split('\n')
        .map((l, i) => ({ i, t: l.trim() }))
        .filter((l) => l.t && !l.t.startsWith('#'));
      const lineOf = (needle) => {
        const hit = code.find((l) => l.t.includes(needle));
        return hit ? hit.i : -1;
      };
      assert.ok(lineOf('scripts/deploy_guard.sh') >= 0, 'the workflow calls the guard');
      assert.equal(
        lineOf('scripts/last_deployed_sha.sh'),
        -1,
        'a SHA-only receipt cannot identify the newly tested immutable image'
      );
      assert.match(
        wf,
        /LAST_DEPLOYED_SHA=""\s+BUILT_SHA=/,
        'the legacy SHA stand-down is explicitly disabled for image promotion'
      );
      assert.ok(
        lineOf('scripts/image_release.mjs') >= 0,
        'promotion validates the exact image manifest'
      );
      assert.ok(
        /BUILT_SHA=(?:"[^"]*"|'[^']*'|\S+)\s+\S*scripts\/deploy_guard\.sh/.test(wf) ||
          /^\s*export\s+BUILT_SHA\b/m.test(wf),
        'and so does BUILT_SHA'
      );
      // Exit 10 is an ANSWER. A workflow that let it fail the job would paint
      // a correct stand-down red, and people learn to ignore a colour that
      // lies.
      assert.ok(/\b10\)/.test(wf) && /go=no/.test(wf), 'exit 10 is handled as a clean stand-down');
      assert.ok(
        /actions:\s*read/.test(wf),
        'verified CI and image artifacts require actions: read'
      );
    }
  );

  for (const d of trash) rmSync(d, { recursive: true, force: true });
}

// SDK-dependent: only runs if @modelcontextprotocol/sdk is installed.
if (runs('offline')) {
  try {
    const { buildServer } = await import('./tools.js');
    assert.ok(buildServer(), 'server constructed');
    console.log('  ok  server builds with all tools');
    passed++;
  } catch (err) {
    if (!PART && /Cannot find package|Cannot find module/.test(err.message)) {
      console.log('  --  server build skipped (SDK not installed in-container)');
    } else {
      console.error(`FAIL  server builds with all tools\n      ${err.message}`);
      process.exitCode = 1;
    }
  }

  // The refusal path end to end, in its own block so a failure here reports
  // itself rather than surfacing under the server-build label. Same SDK skip.
  try {
    const express = (await import('express')).default;
    const here = new URL('.', import.meta.url).pathname;
    const sdkPath = (m) => import(require.resolve(m, { paths: [here] }));
    const { buildServer } = await import('./tools.js');
    const { Client } = await sdkPath('@modelcontextprotocol/sdk/client/index.js');
    const { InMemoryTransport } = await sdkPath('@modelcontextprotocol/sdk/inMemory.js');
    const { createChatRouter } = await import('./chat.js');

    const app = express();
    app.use(express.json());
    app.use(
      await createChatRouter({
        buildServer,
        Client,
        InMemoryTransport,
        apiKey: 'test-key-never-used', // never spent: the router refuses before any call
        model: '__no_such_model__',
      })
    );
    const server = app.listen(0);
    await new Promise((r) => server.once('listening', r));
    const base = `http://127.0.0.1:${server.address().port}`;
    const posted = await NET_FETCH(`${base}/chat`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ message: 'hello' }),
    });
    const status = await (await NET_FETCH(`${base}/chat/status`)).json();
    server.close();

    assert.equal(posted.status, 503, `expected 503 for an unpriced model, got ${posted.status}`);
    assert.equal(status.enabled, false, '/chat/status must report enabled:false');
    console.log('  ok  /chat refuses to spend on a model it cannot price');
    passed++;
  } catch (err) {
    if (!PART && /Cannot find package|Cannot find module/.test(err.message)) {
      console.log('  --  /chat refusal check skipped (SDK not installed in-container)');
    } else {
      console.error(
        `FAIL  /chat refuses to spend on a model it cannot price\n      ${err.message}`
      );
      process.exitCode = 1;
    }
  }
}

if (process.argv.includes('--checks-only')) {
  console.log(
    `Offline connector assertions complete (${passed} passed); real harness integration was explicitly not requested.`
  );
  process.exit(process.exitCode || 0);
}

// The lyric family (mcp/lyric_tools.js) — the DISJOINT tool family over the
// lyric harness CLI. Two layers here: (1) SDK-only — the five tools are
// advertised with read-only annotations; (2) LIVE — python3 runs the real
// verbs through the bridge, staged the way the Docker build stages them.
// The live half skips loudly when python3 or the network is absent, but in
// CI both exist, so a skip there is a real signal in the log.
if (!runs('offline') || PART === null) {
  try {
    const here = new URL('.', import.meta.url).pathname;
    const sdkPath = (m) => import(require.resolve(m, { paths: [here] }));
    const { buildServer } = await import('./tools.js');
    const { Client } = await sdkPath('@modelcontextprotocol/sdk/client/index.js');
    const { InMemoryTransport } = await sdkPath('@modelcontextprotocol/sdk/inMemory.js');

    const server = buildServer();
    const [clientSide, serverSide] = InMemoryTransport.createLinkedPair();
    const client = new Client({ name: 'lyric-check', version: '0' }, { capabilities: {} });
    await Promise.all([server.connect(serverSide), client.connect(clientSide)]);
    const { tools } = await client.listTools();
    const lyric = tools.filter((t) => t.name.startsWith('lyric_'));
    if (runs('live-lookups')) {
      assert.deepEqual(
        lyric.map((t) => t.name).sort(),
        [
          'lyric_check',
          'lyric_grade',
          'lyric_plan',
          'lyric_recover',
          'lyric_revise',
          'lyric_screen',
          'lyric_sweep',
          'lyric_types',
          'lyric_verify',
        ],
        'the nine lyric tools are advertised (M-195 added lyric_recover)'
      );
      for (const t of lyric) {
        const writes = t.name === 'lyric_revise';
        // A sweep that names no form chooses a catalog form afresh on each
        // call (#902), so a repeat can answer differently.
        const draws = t.name === 'lyric_sweep';
        assert.equal(t.annotations?.readOnlyHint, !writes, `${t.name} declares its state effects`);
        // No outside server reaches a model provider: only the website chat's
        // server (buildServer({ kitchen: true })) lets the service writer answer.
        assert.equal(t.annotations?.openWorldHint, false, `${t.name} declares no model access`);
        assert.equal(
          t.annotations?.idempotentHint,
          !writes && !draws,
          `${t.name} declares replay semantics`
        );
      }
      console.log(
        '  ok  lyric family advertised: 9 tools, revise declares its state effects and no model access'
      );
      passed++;

      // DEPLOYMENT FRESHNESS HAS AN INSTRUMENT (M-127): check_live.mjs compares
      // the surface a RUNNING server advertises against this tree's own, because
      // on 2026-08-26 a live server was found serving a one-commit-stale
      // lyric_sweep schema (12-want ceiling, no story_lineups) and NOTHING could
      // have said so — every check in this repo ran against the code, none against
      // the deployment. These checks prove the comparator FAILS in every direction
      // it claims to detect; a differ that cannot fail is the vacuous-check defect
      // this suite's own history warns about. The transport half (a real server
      // answering over HTTP) is proven by running the instrument, not simulated
      // here — the comparator is the half a network cannot exercise.
      const { surfaceDrift } = await import('./check_live.mjs');
      const surf = tools.map((t) => ({
        name: t.name,
        description: t.description,
        inputSchema: t.inputSchema,
      }));
      assert.deepEqual(
        surfaceDrift(surf, surf),
        [],
        'a surface matches itself — MATCH is reachable'
      );
      const dropped = surf.slice(1);
      assert.ok(
        surfaceDrift(surf, dropped).some((d) => d.tool === surf[0].name && /missing/.test(d.what)),
        'a tool the live server lost is named as missing'
      );
      assert.ok(
        surfaceDrift(dropped, surf).some(
          (d) => d.tool === surf[0].name && /not in the tree/.test(d.what)
        ),
        'a tool only the live server has is named as extra'
      );
      const reworded = surf.map((t, i) =>
        i ? t : { ...t, description: `${t.description} (stale)` }
      );
      assert.ok(
        surfaceDrift(surf, reworded).some(
          (d) => d.tool === surf[0].name && d.what === 'description differs'
        ),
        'a drifted description is named with its coordinate'
      );
      const reshaped = surf.map((t, i) =>
        i ? t : { ...t, inputSchema: { ...t.inputSchema, maxItems: 999 } }
      );
      assert.ok(
        surfaceDrift(surf, reshaped).some(
          (d) => d.tool === surf[0].name && d.what === 'inputSchema differs'
        ),
        'a drifted schema is named with its coordinate — the exact shape the stale server wore'
      );
      const reordered = surf.map((t) => ({
        ...t,
        inputSchema: JSON.parse(JSON.stringify(t.inputSchema)),
      }));
      assert.deepEqual(
        surfaceDrift(surf, reordered.reverse()),
        [],
        'neither tool order nor key order is drift — the comparison is canonical'
      );
      console.log(
        '  ok  check_live: the freshness comparator fails in all four directions, and only those'
      );
      passed++;

      // THE SURFACE IS NOT THE BUILD (M-230): the M-228/M-229 merge touched no
      // tool, so the surface was byte-identical between the old process and the
      // new and the battery's wait-for-live matched the OLD deployment on its
      // first probe. commitDrift is the second half of the probe: /health's
      // commit against the sha the caller expects. Unknown is not a match.
      const { commitDrift } = await import('./check_live.mjs');
      const full = '62215f575ee73068212dc0201346e09a2fc8e194';
      assert.equal(commitDrift('', full), null, 'no expectation — the surface alone decides');
      assert.equal(commitDrift(full, full), null, 'the same sha matches');
      assert.equal(commitDrift(full.slice(0, 8), full), null, 'a short sha matches its full one');
      assert.equal(
        commitDrift(full, full.slice(0, 8).toUpperCase()),
        null,
        'case and length are not drift'
      );
      assert.match(
        commitDrift(full, null),
        /does not report a commit/,
        'a server that does not say its commit is NOT a match — unknown is not equal'
      );
      assert.match(
        commitDrift(full, 'b3928ddba7509365c2f09af27f7824935e3d0d6c'),
        /serving b3928ddba750, not 62215f575ee7/,
        'a different build is named by both shas'
      );
      assert.match(
        commitDrift('62215', full),
        /shorter than 7/,
        'a five-character prefix is refused, not matched'
      );
      console.log(
        '  ok  check_live: the build is compared beside the surface, and unknown is not a match'
      );
      passed++;
    }

    // LIVE: stage the lexicon exactly as the Docker build does, then drive
    // the bridge with the control pair the ban was taught on, and one full
    // plan->fill->grade round trip. These are the checks that catch a
    // broken subprocess bridge, a wrong cwd, or an image missing python.
    const { execFile } = await import('node:child_process');
    const { promisify } = await import('node:util');
    const run = promisify(execFile);
    let staged = false;
    try {
      await run('python3', ['-c', 'import lyric_harness; lyric_harness.fetch_data()'], {
        cwd: new URL('../lyric-harness', import.meta.url).pathname,
        timeout: 120_000,
      });
      staged = true;
    } catch (err) {
      if (PART) throw err;
      console.log(
        `  --  lyric LIVE checks skipped (python3/lexicon unavailable: ${String(err.message).slice(0, 80)})`
      );
    }
    if (staged) {
      // THE LIVE CHECKS DECLARE THEIR OWN CLOCK (2026-08-26). The SDK's
      // DEFAULT_REQUEST_TIMEOUT_MSEC is 60_000 and the bridge emits no
      // progress notifications to reset it — and the whole-vocabulary
      // default (M-116) put a full plan->fill->grade round trip AT that
      // cliff: ~61s wall on the CI runner that passed, MCP error -32001 on
      // the one that didn't, the same call both times. A regression gate
      // may not flip coins on runner speed, so every live lyric call rides
      // an explicit RequestOptions timeout. ~~300s~~ AND THE 300s WAS THE
      // SAME COIN ONE ROUNDING UP (M-218, 2026-09-03): run 33796842987's
      // runner was ~13% slower than the green run before it (regression_
      // recipes 351s -> 396s) and the seed-55 plan->grade call crossed 300s
      // — `MCP error -32001: Request timed out`, the SDK's anonymous
      // sentence, while the connector's own kill (`SUBPROCESS_TIMEOUT_MS`,
      // budget.js's ONE budget, 600s) sat ABOVE it and never got to answer.
      // A test clock under the connector's kill is M-165's wall-under-the-
      // caller shape inside the test. So the clock is DERIVED, not spelled:
      // the budget plus the bridge's own margin, so a call that outlives
      // the budget is answered by the connector as `path: 'killed'`, a
      // named verdict this file can read, and never by the SDK's timeout.
      // This is still the TEST's clock only: production clients keep the
      // SDK default, and the sweep-window budget in lyric_tools.js is still
      // derived against 60s on purpose.
      const LIVE_MARGIN_MS = 30_000;
      const LIVE_OPTS = { timeout: TOOL_BUDGET_MS + LIVE_MARGIN_MS };
      const callText = async (name, args) => {
        const res = await client.callTool({ name, arguments: args }, undefined, LIVE_OPTS);
        assert.ok(!res.isError, `${name} answered without isError`);
        return JSON.parse(res.content[0].text);
      };
      // THE LIVE CHECKS' SONG TEXT IS DRAWN (see DRAWN above). Where a check
      // needs text with a property, it takes the first drawn candidate that has
      // it, and passes a candidate over only for a flag in PASSABLE beyond the
      // ones the check is about: each is a property of the candidate's own
      // words (a writing ban on its pair, a whole-draft count of function words
      // or repeats), never the behaviour under test: a candidate passed over
      // still carries every flag its check is about. Any other outcome fails
      // the check, and so does running out of candidates.
      const PASSABLE = new Set(['MODAL_RHYME', 'HOMEOTELEUTON', 'LEXICAL_MONOTONY']);
      const flagCodes = (v) =>
        (v.findings || []).filter((f) => f.severity === 'flag').map((f) => f.code);
      const passable = (v, about = []) => {
        const codes = flagCodes(v);
        const extra = codes.filter((code) => !about.includes(code));
        return (
          v.certified === true &&
          about.every((code) => codes.includes(code)) &&
          extra.length > 0 &&
          extra.every((code) => PASSABLE.has(code))
        );
      };
      // A drawn line with its last word replaced: the line's words up to its
      // last one, then `word`.
      const endingOn = (line, word) => line.replace(/[A-Za-z']+[^A-Za-z']*$/, word);
      const LIVE_SEED = DRAWN.liveLines.seed;
      // The drawn lines, each check its own share.
      const LIVE = DRAWN.liveLines.lines.map((d) => d.line);
      const SCAFFOLD_LINES = LIVE.slice(0, 24);
      const STRUCTURE_LINES = LIVE.slice(24, 48);
      const SPARE_LINES = LIVE.slice(48, 60);
      const FILL_LINES = LIVE.slice(60);
      if (runs('live-lookups')) {
        // A drawn rhyme pair spelled alike from the vowel on (the
        // pair the same-spelled-ending ban refuses), each word ending on a
        // consonant letter, so the shared rime ends on a consonant sound. A pair
        // the other writing ban also refuses (MODAL_RHYME: a common pairing of
        // its words) is passed over; that ban is not this check's.
        const consonantEnd = (w) => /[bcdfgjklmnpqrstvxz]$/.test(w);
        let screened = null;
        let screenPair = null;
        const screenPassed = [];
        // Too big for a whole-dictionary pass: the rule-defined like-spelled pair domain is 53,827 pairs in 1396 groups
        // (from raw cmudict.dict); a screen costs about 0.06-0.09 s per pair (cold CLI), so one pass is about 55-80 min. The draw stays.
        for (const pair of DRAWN.liveLikeWords.word_pairs) {
          if (!pair.every(consonantEnd)) {
            screenPassed.push(`${pair.join('/')}: a word does not end on a consonant letter`);
            continue;
          }
          const res = await callText('lyric_screen', { words: pair });
          if ((res.pairs?.[0]?.codes ?? []).includes('MODAL_RHYME')) {
            screenPassed.push(`${pair.join('/')}: the screen also names MODAL_RHYME`);
            continue;
          }
          screened = res;
          screenPair = pair;
          break;
        }
        assert.ok(
          screened,
          `PREMISE: pool exhausted, no drawn like-spelled pair free of MODAL_RHYME (seed ${LIVE_SEED}; passed over [${screenPassed.join('; ')}])`
        );
        const named = screenPair.join('/');
        assert.equal(screened.exit_code, 0, 'screen exit 0 — the pair is an ANSWER');
        // A screen answers at exit 0 while naming prohibited writing pairs.
        assert.match(screened.report, /BANNED/, 'the writing ban reaches the whole stack');
        console.log(`  ok  lyric_screen live: ${named} answered with its writing ban, exit 0`);
        passed++;
        // EVERY RELATION THE PAIR STANDS IN, structured (the N-relation model):
        // a perfect rhyme whose rime ends on a consonant stands in RHYME AND
        // ASSONANCE AND CONSONANCE at once — a single label here would be the
        // defect.
        assert.ok(
          Array.isArray(screened.pairs) && screened.pairs.length === 1,
          'one pair, structured'
        );
        const hc = screened.pairs[0];
        assert.deepEqual([hc.a, hc.b], screenPair);
        for (const rel of ['RHYME', 'ASSONANCE', 'CONSONANCE'])
          assert.ok(hc.coarse_relations.includes(rel), `${named} stands in ${rel}`);
        assert.ok(
          hc.relations.length > hc.coarse_relations.length &&
            hc.schema_relations.every((n) => hc.relations.includes(n)),
          'the relation list carries the registry schemas beside the coarse relations'
        );
        assert.deepEqual(hc.codes, ['HOMEOTELEUTON'], 'the exact ban rides beside the relations');
        assert.ok(!/CLEAN —/.test(screened.report), 'no CLEAN — RHYMES / DOES NOT RHYME verdict');
        console.log('  ok  lyric_screen live: the pair carries every relation it stands in');
        passed++;

        // THE HUMAN DOOR, LIVE (M-195, added 2026-09-02): an unmarked four-line
        // paste through the real verb. The refusals must be read off the REAL
        // render — the extractor's first pin passed on a shape the harness never
        // printed, and only a live call could have said so. The paste is two
        // drawn rhyme pairs, so the recovered mandate has a group to carry.
        const recovered = await callText('lyric_recover', {
          lines: [...DRAWN.livePairs.pairs[0], ...DRAWN.livePairs.pairs[1]],
        });
        assert.equal(recovered.exit_code, 3, 'recover on an unmarked paste exits 3 — a work order');
        assert.ok(
          recovered.mandate && recovered.mandate.groups.length > 0,
          'the recovered mandate rides the verdict'
        );
        const coords = recovered.refusals.map((r) => r.coordinate);
        assert.ok(
          coords.includes('sections') && coords.includes('meter'),
          `the refusals are read off the real render: ${JSON.stringify(coords)}`
        );
        assert.ok(
          recovered.refusals
            .find((r) => r.coordinate === 'sections')
            .why.includes('Mark the sections'),
          'and the reason travels with the coordinate'
        );
        console.log(
          `  ok  lyric_recover live: unmarked paste exits 3, mandate + refusals ${JSON.stringify(coords)} on the verdict`
        );
        passed++;
      }

      // THE QUALIFIED SONG IS DRAWN, AND ITS SEED IS SEARCHED FOR (the owner's
      // rule, 1 Dec 2026: no typed writing in tests). ~~A typed 12-line draft
      // and seed 10067, found by scanning 12,000 seeds for one this draft
      // grades clean on.~~ It is the clean control the title and interview
      // checks share; the scaffolded 24-line plan below stays a separate
      // negative. The plan comes first: the first seed of 1..40 whose 12-line
      // verse-chorus plan under class:RHYME declares a hook and makes every
      // rhyme group one pair, neither member of it a line a return copies.
      // Each group takes a drawn rhyme pair whose two end words the screen
      // finds no writing ban on (the screen is a pre-filter on bare words; the
      // grade below judges the lines), the other lines take drawn keyed lines,
      // and each return copies its source. The title is the first run of
      // three words in the hook line. The first candidate that grades clean is
      // the qualified song. A candidate is passed over only for flags in
      // PASSABLE, or for a hook line with no three-word run; any other grade
      // fails, and so does running out of candidates. The search runs once per
      // process and prints what a failure needs to replay it.
      // ~~relation: 'class:RHYME'~~ REPINNED 2026-12-07 (owner's ruling,
      // "Remove the setting"): a plan takes no rhyme kind for the whole song.
      // Each group of the seed's plan is set to perfect rhyme through the
      // per-group choice the website offers (`group_types`), and the plan,
      // the grade and every regrade carry the same choice (`plan.shape`).
      const QUALIFIED_SHAPE = { lines: 12, form: 'verse-chorus' };
      const PERFECT_RHYME = Number(
        execFileSync(
          process.env.LYRIC_PYTHON || 'python3',
          [
            '-c',
            'from quality import relations as R; print(list(R.REGISTRY).index("perfect rhyme"))',
          ],
          { cwd: new URL('../lyric-harness', import.meta.url).pathname, encoding: 'utf8' }
        ).trim()
      );
      const endWord = (line) =>
        (line.match(/[A-Za-z]+(?:'[A-Za-z]+)*/g) || ['']).at(-1).toLowerCase();
      // The first run of three whole words in a line: it starts at the line's
      // start or after a space, and ends at the line's end, a space or a stop.
      const titleRun = (line) =>
        /(?:^|\s)([A-Za-z']+ [A-Za-z']+ [A-Za-z']+)(?=$|[\s,.;:!?])/.exec(line)?.[1] ?? null;
      // A title the song never uses: two drawn words found in none of its lines.
      const absentTitle = (draft) => {
        const used = new Set(
          draft.flatMap((line) => line.toLowerCase().match(/[a-z]+(?:'[a-z]+)*/g) || [])
        );
        const absent = DRAWN.liveWords.words
          .map((w) => w.word)
          .filter((w) => /^[A-Za-z]+$/.test(w) && !used.has(w.toLowerCase()));
        assert.ok(
          absent.length >= 2,
          `two drawn words the song never uses (seed ${DRAWN.liveWords.seed})`
        );
        return `${absent[0]} ${absent[1]}`;
      };
      // The pairs each word pair among `words` stands in, read off one screen.
      // A pair's `named` is the declared relation's answer: true or false where
      // it is judged, null where it has no coordinates at the two words.
      const screenWords = async (words, relation = 'class:RHYME') =>
        JSON.parse(
          (
            await client.callTool(
              { name: 'lyric_screen', arguments: { words, relation } },
              undefined,
              LIVE_OPTS
            )
          ).content.at(-1).text
        ).pairs;
      const screenedPair = (pairs, x, y) => {
        const hit = pairs.find((p) => (p.a === x && p.b === y) || (p.a === y && p.b === x));
        assert.ok(hit, `the screen lists the drawn pair ${x}/${y} (seed ${LIVE_SEED})`);
        return hit;
      };
      let qualifiedSearch = null;
      const qualified = () => (qualifiedSearch ??= findQualified());
      const findQualified = async () => {
        let plan = null;
        const planPassed = [];
        for (let seed = 1; seed <= 40 && !plan; seed++) {
          const planText = async (shape) =>
            (
              await client.callTool(
                { name: 'lyric_plan', arguments: { seed, ...shape } },
                undefined,
                LIVE_OPTS
              )
            ).content[0].text;
          // The seed's own groups, then each of them set to perfect rhyme.
          const first = (/GROUPS : (.*)/.exec(await planText(QUALIFIED_SHAPE))?.[1] || '').trim();
          if (!first || first === '(none)') {
            planPassed.push(`seed ${seed}: the plan names no groups`);
            continue;
          }
          const shape = {
            ...QUALIFIED_SHAPE,
            group_types: first.split(';').map((_, i) => ({ group: i + 1, type: PERFECT_RHYME })),
          };
          const text = await planText(shape);
          const groupText = (/GROUPS : (.*)/.exec(text)?.[1] || '').trim();
          const returnText = (/RETURNS: (.*)/.exec(text)?.[1] || '').trim();
          const hook = Number(/Line (\d+) is the hook line/.exec(text)?.[1]);
          if (!hook || !groupText) {
            planPassed.push(`seed ${seed}: no hook line or no groups once each is perfect rhyme`);
            continue;
          }
          const groups = groupText.split(';').map((g) => g.split(',').map((x) => parseInt(x, 10)));
          const returns =
            returnText === '(none)'
              ? []
              : returnText.split(';').map((c) => c.split(',').map((x) => parseInt(x, 10)));
          const copies = new Set(returns.flatMap((c) => c.slice(1)));
          if (groups.every((g) => g.length === 2 && !g.some((m) => copies.has(m))))
            plan = { seed, groups, returns, hook, shape };
          else planPassed.push(`seed ${seed}: a group is not one pair outside the returns`);
        }
        assert.ok(
          plan,
          `PREMISE: pool exhausted, no seed of 1..40 plans 12 verse-chorus lines with a hook and every rhyme group (each one perfect rhyme) one pair outside the returns (passed over [${planPassed.join('; ')}])`
        );
        // Pairs 0-13 belong to the recover and check cases, 100 on to verify.
        const drawnPairs = DRAWN.livePairs.pairs.slice(14, 100);
        const kept = [];
        const pairPassed = [];
        let screened = 0;
        const nextPairs = async (count) => {
          while (kept.length < count && screened < drawnPairs.length) {
            const chunk = drawnPairs.slice(screened, screened + 6);
            screened += chunk.length;
            const pairs = await screenWords(chunk.flatMap(([x, y]) => [endWord(x), endWord(y)]));
            for (const [x, y] of chunk) {
              const hit = screenedPair(pairs, endWord(x), endWord(y));
              if (!hit.refused && hit.codes.length === 0) kept.push([x, y]);
              else
                pairPassed.push(
                  `${endWord(x)}/${endWord(y)}: ${hit.refused ? 'the screen cannot place the pair' : hit.codes.join('+')}`
                );
            }
          }
          return kept.length >= count ? kept.splice(0, count) : null;
        };
        const passedOver = [];
        let fill = 0;
        for (let index = 0; index < 8; index++) {
          const pairs = await nextPairs(plan.groups.length);
          if (!pairs) break;
          const draft = Array(12).fill(null);
          plan.groups.forEach(([x, y], j) => {
            [draft[x - 1], draft[y - 1]] = pairs[j];
          });
          for (let i = 0; i < 12; i++) if (draft[i] === null) draft[i] = FILL_LINES[fill++];
          for (const [source, ...rest] of plan.returns)
            for (const m of rest) draft[m - 1] = draft[source - 1];
          const hookLine = draft[plan.hook - 1];
          const title = titleRun(hookLine);
          if (!title) {
            passedOver.push(`${index}: no three-word run in the hook line`);
            continue;
          }
          const v = JSON.parse(
            (
              await client.callTool(
                {
                  name: 'lyric_grade',
                  arguments: { seed: plan.seed, ...plan.shape, draft, title },
                },
                undefined,
                LIVE_OPTS
              )
            ).content[1].text
          );
          const found = { ...plan, draft, title, index, screened, passedOver };
          if (v.exit_code === 0) {
            console.log(
              `  ..  qualified song: draw seed ${LIVE_SEED}, plan seed ${plan.seed}, candidate ${index}, ` +
                `${screened} pairs screened, passed over [${passedOver.join('; ')}]`
            );
            return found;
          }
          assert.ok(
            passable(v),
            `qualified candidate ${index} (draw seed ${LIVE_SEED}, plan seed ${plan.seed}) grades exit ` +
              `${v.exit_code} with ${JSON.stringify(flagCodes(v))}: only a flag in PASSABLE may pass it over`
          );
          passedOver.push(`${index}: ${flagCodes(v).join('+')}`);
        }
        assert.fail(
          `PREMISE: pool exhausted, no drawn candidate grades clean (draw seed ${LIVE_SEED}, plan seed ${plan.seed}, ` +
            `${screened} pairs screened, screen passed over [${pairPassed.join('; ')}], ` +
            `candidates passed over [${passedOver.join('; ')}])`
        );
      };

      // THE SHAPE IS READ FROM THE PLAN, NEVER REMEMBERED (2026-08-23).
      // This block used to open `Seed 55 is Count to Five's shape: 22 lines,
      // chorus lines 17-19 returning verbatim as 20-22` and build a 22-line
      // draft to match. That was true of planner v1. Planner v2 re-derived
      // every space it samples from, so seed 55 is 53 lines in 4 sections
      // today -- and the check went red as `1 !== 2`, which is the SYMPTOM
      // (`lyric_grade` returns one block when `plan --fill` produced no
      // render) and names neither the seed nor the count. A grade whose
      // draft is the wrong length REFUSES at exit 2, correctly; the test was
      // the thing that was wrong.
      //
      // So the draft is built from the plan's OWN report: the line count and
      // the return classes come back from `lyric_plan` on the same seed, and
      // nothing here restates them. That is strictly stronger than the
      // literal it replaces -- it proves the two-block contract for whatever
      // shape the planner produces, it cannot go stale when the planner is
      // re-derived, and it reads two coordinates (`lines`, `returns`) the
      // hardcoded version never consulted.
      // THE SEED IS SEARCHED FOR, NOT REMEMBERED (2026-08-24, `MISSING.md`
      // M-106). This block asserts three TITLE codes, and every one of them is
      // asked only of a plan that DECLARES A HOOK -- a hook is defined by
      // RETURN, so a pattern whose functions all occur once declares none and
      // the title question is never put. `seed: 55` was hardcoded here and had
      // a hook until the length envelope was re-derived; it now draws six
      // sections with no repeat, and the failure read "with no title the
      // question is REFUSED, not answered" -- naming the title layer for a
      // fact about the pattern. That is the SAME staleness this file's own
      // comment above describes fixing once already, one coordinate over, so
      // the fix is the same: ASK the report rather than remember the answer.
      // MEASURED over 240 seeds: 59.6% of plans declared a hook before the
      // re-derivation and 56.2% after, so this is a coin flip either way and
      // was never a property of 55.
      // AND THE LENGTH IS DECLARED, NOT DRAWN (M-239 / M-240, 2026-09-05).
      // Since M-239 the planner's envelope is 12..447 lines and a DRAWN total
      // has a median of 201, which puts this block's whole chain past two
      // measured ceilings at once: the 77-schema default door refuses a draft
      // that long at its pair guard (53 lines grade in 56 s, 108 in 330 s,
      // 144 REFUSE), and the report itself outgrows the connector's 4 MiB
      // output cap (MEASURED: `finish` on the 80-line fixture draft printed
      // 8.56 MB after ~600 s; the 47-line one answered in 245 s; the 24-line
      // one in 109 s and 0.47 MB). Hunting seeds for a short draw was the
      // first repair and it was the wrong one — it left the block's cost to
      // the dice. THE LENGTH IS A DECLARATION (M-241): every call in this
      // block declares the SAME `lines`, so the plan, the grade and the
      // revision are one shape and the block's runtime is a property of the
      // test rather than of a seed. 24 is the smallest round figure that
      // still draws multi-line sections and a hook; MEASURED, every seed of
      // 1..5 declares a hook at this length, so the loop below now confirms
      // the premise rather than searching for it.
      if (runs('live-revision') || runs('live-title')) {
        const LIVE_LINES = 24;
        // A HOOK AND A CHORUS RETURN ARE PLANNED ONLY FOR A RETURNING FORM
        // (2026-10-27, D7: the default `open` form asks for neither), and this
        // block's title checks need a hook, so every call declares
        // `verse-chorus` — the plan, the grade and the revision one shape.
        const LIVE_FORM = 'verse-chorus';
        const withLines = (extra) => ({
          seed: planSeed,
          lines: LIVE_LINES,
          form: LIVE_FORM,
          ...extra,
        });
        let plannedRes = null;
        let planSeed = null;
        for (const candidate of [1, 2, 3, 4, 5]) {
          const tryRes = await client.callTool(
            {
              name: 'lyric_plan',
              arguments: { seed: candidate, lines: LIVE_LINES, form: LIVE_FORM },
            },
            undefined,
            LIVE_OPTS
          );
          assert.ok(!tryRes.isError, `lyric_plan answered without isError (seed ${candidate})`);
          const declared = /-> (\d+) line\(s\)/.exec(tryRes.content[0].text);
          assert.equal(
            declared && Number(declared[1]),
            LIVE_LINES,
            'a declared length is the length that was drawn'
          );
          if (/is the hook/.test(tryRes.content[0].text)) {
            plannedRes = tryRes;
            planSeed = candidate;
            break;
          }
        }
        assert.ok(
          plannedRes !== null,
          'NO candidate seed declares a hook -- the premise of the title checks ' +
            'below, and a fact about the PATTERN rather than about titles'
        );
        assert.equal(plannedRes.content.length, 2, 'plan returns two blocks: report, then verdict');
        // M-219: the plan's verdict block says which path answered, how long it
        // took and how many lines it drew — it used to say exit_code and meaning
        // and nothing else, so no battery row ever carried the drawn shape.
        const planVerdict = JSON.parse(plannedRes.content[1].text);
        assert.ok(
          ['warm', 'cold', 'cold-fallback'].includes(planVerdict.path),
          `the plan verdict names its path (got ${planVerdict.path})`
        );
        assert.equal(typeof planVerdict.ms, 'number', 'and carries its wall time');
        assert.ok(!('report' in planVerdict), 'and does not repeat block 0 as JSON');
        const planReport = plannedRes.content[0].text;
        const nLines = Number((planReport.match(/-> (\d+) line\(s\)/) || [])[1]);
        assert.ok(nLines >= 4, `the plan declares its own line count (got ${nLines})`);
        assert.equal(
          planVerdict.plan_lines,
          nLines,
          'the verdict block carries the same line count the report prints'
        );
        // Writer plan, stage 2: a finished plan names the call that takes it
        // on. The report's closing lines (the CLI's own way to say it) are cut,
        // and before this nothing replaced them.
        assert.deepEqual(
          planVerdict.next_call,
          { tool: 'lyric_grade', args: { seed: planSeed } },
          'the plan verdict names its next call as data'
        );
        assert.ok(
          planVerdict.next.includes('lyric_grade') &&
            planVerdict.next.includes(`${nLines}-line draft`),
          `and as a sentence that names the grade and the draft's length (got ${planVerdict.next})`
        );
        assert.ok(
          !/WROTE plan|python3/.test(planReport),
          'the report still ends before the CLI apparatus'
        );

        // The section rows ARE the shape, and their line counts must sum to
        // the declared total -- an invariant of the report rather than a
        // remembered section list, so a planner that re-derives its patterns
        // still has to satisfy it. REPINNED 2026-11-30 (the owner's answer of
        // 29 Nov; Refs #913; measured): ~~the bracket header rows alone~~ a
        // section the same as an earlier one of its name, bracket and every
        // row, is one row naming that section, and its lines are that
        // section's count. AMENDED the same day (the owner's ruling on #913):
        // a later section whose bracket is its kind's first's names that
        // bracket in its own row ("2nd VERSE, bracket as the 1st VERSE's"),
        // and its lines are that first section's count.
        const sectionRows = [
          ...planReport.matchAll(
            /^\s*(?:\[([A-Z_]+) — (\d+) lines? — |(\d+)(?:st|nd|rd|th) ([A-Z_]+): as in the (\d+)(?:st|nd|rd|th) \4 above$|(\d+)(?:st|nd|rd|th) ([A-Z_]+), bracket (?:and score label )?as the 1st \7's)/gm
          ),
        ];
        // The bracket rows among them; the first section always prints its own.
        const headers = sectionRows.filter((r) => r[1]);
        assert.ok(headers.length > 0, 'the plan brief carries bracket section headers');
        const linesOf = {};
        const counted = sectionRows.map((r) => {
          const label = r[1] ?? r[4] ?? r[7];
          const n = r[1]
            ? Number(r[2])
            : r[4]
              ? linesOf[label]?.[Number(r[5]) - 1]
              : linesOf[label]?.[0];
          assert.ok(n !== undefined, `${r[0].trim()} names a section printed above it`);
          (linesOf[label] ??= []).push(n);
          return n;
        });
        assert.equal(
          counted.reduce((t, n) => t + n, 0),
          nLines,
          'the section rows account for every declared line'
        );

        // RETURNS is the plan's own verbatim-return declaration. `(none)` is an
        // ordinary answer, not a missing one, so the draft honors whatever is
        // there and asserts nothing about which it got.
        const returnsMatch = planReport.match(/RETURNS: (.*)/);
        assert.ok(returnsMatch, 'the plan report declares its return classes on a RETURNS line');
        const returnsRaw = returnsMatch[1].trim();
        const returnClasses =
          returnsRaw === '(none)'
            ? []
            : returnsRaw.split(';').map((g) => g.split(',').map((n) => Number(n.trim())));

        // The scaffold is drawn lines (the owner's rule, 1 Dec 2026), ~~one
        // typed line repeated over a typed word bank~~: 24
        // lines read by the dictionary throughout and keyed, so every
        // requested obligation is judged, and random lines leave rhyme groups
        // failing, so flags stand. The plan's hook slot takes the first drawn
        // line holding a run of three whole words (the lines are reordered,
        // not changed), and that run is the in-hook title below.
        const hookSlot = Number(/Line (\d+) is the hook line/.exec(planReport)?.[1]);
        assert.ok(hookSlot >= 1 && hookSlot <= nLines, 'the plan names its hook line');
        const sourceOf = (n) => (returnClasses.find((c) => c.slice(1).includes(n)) || [n])[0];
        const scaffold = SCAFFOLD_LINES.slice(0, nLines);
        assert.equal(scaffold.length, nLines, `${nLines} drawn scaffold lines (seed ${LIVE_SEED})`);
        const withRun = scaffold.findIndex((line) => titleRun(line));
        assert.ok(
          withRun >= 0,
          `a drawn scaffold line holds three whole words (seed ${LIVE_SEED})`
        );
        const hookIndex = sourceOf(hookSlot) - 1;
        [scaffold[hookIndex], scaffold[withRun]] = [scaffold[withRun], scaffold[hookIndex]];
        const draft = scaffold.slice();
        // A declared return class is the SAME LINE, so every member after the
        // first is that first line verbatim (1-based line numbers).
        for (const cls of returnClasses)
          for (const ln of cls.slice(1)) draft[ln - 1] = draft[cls[0] - 1];
        const HOOK_TITLE = titleRun(draft[hookSlot - 1]);
        if (runs('live-revision')) {
          // The Wide Room fix (2026-08-19): grade and plan lead with the
          // deliverable as its OWN PLAIN-TEXT content block — the song, the plan
          // report — and carry the JSON verdict second, because a render buried
          // as an escaped JSON field is what a client model restyled to bare
          // [SECTION] headers. Block 0 must parse as a song, not as JSON.
          const gradedRes = await client.callTool(
            { name: 'lyric_grade', arguments: withLines({ draft }) },
            undefined,
            LIVE_OPTS
          );
          assert.ok(!gradedRes.isError, 'lyric_grade answered without isError');
          assert.equal(gradedRes.content.length, 2, 'grade returns two blocks: song, then verdict');
          {
            const gv = JSON.parse(gradedRes.content[1].text);
            assert.ok(
              ['warm', 'cold', 'cold-fallback'].includes(gv.path) && typeof gv.ms === 'number',
              `the grade verdict names its path and time (got ${gv.path}, ${gv.ms})`
            );
            // The instance report is built only for a lyric_check that asks
            // for it: on a grade no reader could use it, and building it was
            // most of a long draft's running time.
            assert.equal(
              gv.schema_instance_evidence,
              undefined,
              'a grade builds no instance report'
            );
          }
          // A measured draft that could not all be judged says which word and
          // what to do next; before this it named no next step, and the word
          // sat inside a result of several hundred thousand characters. The
          // word is generated, not chosen: nine consonants from a fixed rule.
          {
            const unread = Array.from(
              { length: 9 },
              (_, i) => 'bcdfghjklmnpqrstvwxz'[(7 * i * i + 3 * i + 11) % 20]
            ).join('');
            const withGap = draft.slice();
            withGap[0] = `${unread} ${withGap[0]}`;
            const res = await client.callTool(
              { name: 'lyric_grade', arguments: withLines({ draft: withGap }) },
              undefined,
              LIVE_OPTS
            );
            const uv = JSON.parse(res.content[1].text);
            assert.equal(uv.exit_code, 2, 'an unread word leaves the grade uncertified');
            assert.ok(
              uv.next.includes(`L1: '${unread}' has no dictionary reading.`),
              `the next step names the unread word and its line (got ${uv.next})`
            );
            assert.match(uv.next, /Then call lyric_grade again with the complete changed draft/);
            assert.equal(uv.next_call, undefined, 'no single call is named at exit 2');
          }
          const song = gradedRes.content[0].text;
          assert.ok(
            // The plan's OWN first header, not a literal -- see the note above.
            song.includes(`[${headers[0][1]} — ${headers[0][2]} line`) &&
              !song.trimStart().startsWith('{'),
            'block 0 is the SONG as plain text, the plan\u2019s own bracket headers intact'
          );
          // The provenance stamp is SERVER-written under the song, inside the
          // verbatim block: seed + exit + banned-pair count reach the user even
          // through a client that relays nothing else.
          // REPINNED 2026-10-04, THE ANY-READING RULE reaches the meter
          // (lyric-harness/HANDBOOK.md standing rule 5): the scaffold's unjudged
          // obligations were meter lines ending on a word the dictionary reads
          // with one syllable or two, now judged on one whole reading. Every requested obligation is judged
          // and the scaffold's flags still stand, so it is still a negative: exit
          // 3 with its flags standing. ~~exit 2, certified false, coverage
          // uncertified, refused obligations non-empty, stamp `exit 2`~~.
          const gradeVerdict = JSON.parse(gradedRes.content[1].text);
          assert.equal(
            gradeVerdict.exit_code,
            3,
            'the scaffold draft is judged throughout and its flags stand'
          );
          // `certified` is the coverage's answer (every requested obligation
          // judged); the standing flags are what exit 3 reports.
          assert.equal(gradeVerdict.certified, true);
          assert.equal(gradeVerdict.coverage.certified, true);
          assert.deepEqual(gradeVerdict.coverage.refused_obligations, []);
          assert.ok(
            new RegExp(`\\[GRADED — seed ${planSeed} — exit 3, .+ — \\d+ banned pair\\(s\\)`).test(
              song
            ),
            'block 0 carries the same [GRADED — seed …] stamp as the authenticated verdict'
          );
          assert.ok(
            /pairs?/i.test(gradeVerdict.report) || gradeVerdict.report.includes('REPORT'),
            'a grade report came back in the verdict block'
          );
          console.log('  ok  lyric_grade live: two blocks — the song plain, the verdict JSON');
          passed++;

          // EACH GROUP DRAWS ONE TYPE (owner-approved plan, 2026-10-27, D1). The
          // brief states each group's rule ("must satisfy rule R<n> (<type>)";
          // the type's name since 2026-11-20), and the grade — with
          // `--relations=` off the plan — judges each
          // group under the type it drew, so it announces one RELATION row per
          // group. Pinned as an equality between the harness's own two reports.
          const groupsInBrief = (planReport.match(/must satisfy rule R\d+/g) || []).length;
          const oldWording = /must stand in at least one relation|any coarse relation/.test(
            planReport
          );
          const judgedInGrade = (gradeVerdict.report.match(/RELATION: group /g) || []).length;
          assert.ok(groupsInBrief > 0, 'the brief states a rule for each group');
          assert.ok(!oldWording, 'the four-type wording is gone from the brief');
          assert.equal(
            judgedInGrade,
            groupsInBrief,
            'the grade judges every group under the type the plan drew for it'
          );
          console.log(
            '  ok  lyric_grade live: ' +
              groupsInBrief +
              ' group(s), each judged under its drawn type'
          );
          passed++;

          // `lyric_revise` — THE SEAM (M-154). The claims only this tool makes:
          // a suspended call contains NO SONG anywhere in its output (the render
          // exists structurally only past a stop condition of the loop), the
          // question is the writer's brief, and the `state` blob round-trips —
          // the server keeps nothing, so a re-call with the same unanswered state
          // re-asks the SAME question rather than advancing or inventing one.
          // M-221: `draft` is optional in the SCHEMA so the connector may fill it
          // from the carried record; a client that carries nothing gets a refusal
          // naming the parameter, never a run on an empty draft.
          const noDraft = await client.callTool(
            { name: 'lyric_revise', arguments: withLines({}) },
            undefined,
            LIVE_OPTS
          );
          assert.ok(noDraft.isError, 'lyric_revise with no draft and nothing carried refuses');
          assert.ok(
            /`draft` omitted and no draft is carried/.test(noDraft.content[0].text),
            `the refusal names the draft (got: ${noDraft.content[0].text.slice(0, 120)})`
          );
          console.log(
            '  ok  lyric_revise live: an omitted draft nothing carries refuses by name (M-221)'
          );
          passed++;
          // The original 24-line seed1 fixture produced a 400KB nine-line prompt,
          // before its first answer. Independent questions must split into fitting
          // batches without discarding their constraints or ending the fresh run.
          // ~~The batch was the FIRST question of the run~~ — since M-305 the brief
          // reads the incident verdict for BOTH endpoints of a violated pair, so L1
          // (the earlier endpoint of violated pairs in groups A and L) is a
          // joint-conflict pivot and tier 2 asks its group rewrites before the batch
          // door opens. MEASURED on this tree at the interview default (attempts 1):
          // group [1,8,9,10,11], L1, group [2,8,13], L2, group [3,4,9,10,12], L3,
          // group [4,6,7], L4, then the batch [5,6,11,14,15,17,20] on continuation
          // 8 (334949 state bytes). ~~That M-305 walk~~ — REPINNED 2026-09-24 for
          // M-309's N-relation model: the plan no longer draws a relation per group,
          // so L1 is no longer a joint-conflict pivot and the batch
          // [1,5,6,14,15,17,19] is again the FIRST question, on continuation 0
          // (314780 state bytes; measured). ~~That walk too~~ — REPINNED 2026-10-01
          // for the any-reading rule (CLAUDE.md standing rule 5): small words now
          // anchor at declared slots, so the groups bound to `we`/`the`/`to` are
          // judged instead of refused. MEASURED at the connector's own budget
          // (attempts 1, backtrack 1): group [1,5,6,7,8,13], then L1, then the batch
          // [2,14,15,17,19,21,23] on continuation 2 (133050 state bytes).
          // ~~That walk~~ is NOT re-measured here since 2026-10-21: the owner's
          // equal-weight beat draw re-deals seed 1 at 24 lines, and
          // test_run_continuation.mjs measures its door opening on continuation 0
          // at the harness's prefetch. Nothing below pins the walk before the door,
          // so the claim measured here is unchanged.
          // The walk below answers every question with the
          // draft's own unchanged line(s) — exactly as test_run_continuation.mjs
          // does, so no accepted edit can close an obligation — until the first
          // propose_batch appears, and the claim is measured on THAT state. A run
          // that never reaches the batch door within the bound is reported as such,
          // never forced.
          const SPLIT_WALK_BOUND = 12;
          const splitMembers = (pending) =>
            pending.kind === 'propose_batch'
              ? pending.record.records.map((r) => r.line)
              : pending.kind === 'propose_group'
                ? pending.record.members
                : [pending.record.line];
          let splitRes = await client.callTool(
            { name: 'lyric_revise', arguments: withLines({ draft }) },
            undefined,
            LIVE_OPTS
          );
          splitRes = await resumeStopped(client, splitRes, LIVE_OPTS);
          assert.ok(!splitRes.isError, String(splitRes.content?.[0]?.text).slice(0, 800));
          assert.equal(
            splitRes.content.length,
            2,
            String(splitRes.content?.[0]?.text).slice(0, 800)
          );
          let splitVerdict = JSON.parse(splitRes.content[1].text);
          assert.equal(splitVerdict.status, 'awaiting_proposal');
          assert.equal(splitVerdict.exit_code, 4);
          let splitState = decodeState(splitVerdict.state);
          assert.deepEqual(splitState.accepted_lines, draft);
          assert.deepEqual(splitState.answered.propose, []);
          const splitWalk = [];
          let splitHop = 0;
          while (splitState.pending.kind !== 'propose_batch') {
            const members = splitMembers(splitState.pending);
            splitWalk.push(`${splitState.pending.kind}[${members.join(',')}]`);
            assert.ok(
              splitHop < SPLIT_WALK_BOUND,
              `no propose_batch within ${SPLIT_WALK_BOUND} continuations: ${splitWalk.join(' → ')}`
            );
            const answer =
              splitState.pending.kind === 'propose'
                ? draft[members[0] - 1]
                : members.map((n) => `L${n}: ${draft[n - 1]}`).join('\n');
            splitRes = await client.callTool(
              {
                name: 'lyric_revise',
                arguments: withLines({
                  run_id: splitVerdict.run_id,
                  run_revision: splitVerdict.run_revision,
                  answer,
                }),
              },
              undefined,
              LIVE_OPTS
            );
            assert.ok(
              !splitRes.isError,
              `continuation ${splitHop + 1} answered (got: ${String(splitRes.content?.[0]?.text).slice(0, 200)})`
            );
            // A safe-point stop is one block (the verdict alone), so the two-block
            // question is asserted after the stop is resumed, not before it
            // (CI run 37725585352 failed on that order, 2026-10-08).
            splitRes = await resumeStopped(client, splitRes, LIVE_OPTS);
            assert.equal(splitRes.content.length, 2);
            splitVerdict = JSON.parse(splitRes.content[1].text);
            assert.equal(splitVerdict.status, 'awaiting_proposal');
            assert.equal(
              splitVerdict.exit_code,
              4,
              'the fresh run is not ended before the batch door'
            );
            splitState = decodeState(splitVerdict.state);
            assert.deepEqual(splitState.accepted_lines, draft, 'unchanged answers fix nothing');
            splitHop++;
          }
          assert.equal(splitState.pending.kind, 'propose_batch');
          assert.ok(splitState.pending.record.records.length > 1);
          // ~~records.length < 9~~ and ~~state < 384 * 1024~~ — REPINNED 2026-10-04
          // with the raised record cap (JOURNAL_WORK_BYTES 1 MiB): this fixture's
          // independent lines now fit one batch, so the split is no longer forced
          // here; the bound that still holds is the cap itself.
          assert.ok(Buffer.byteLength(JSON.stringify(splitState), 'utf8') < 1024 * 1024);
          assert.ok(splitRes.content[0].text.includes(splitState.pending.prompt));
          console.log(
            `  ok  lyric_revise live: seed ${planSeed}, ${nLines} lines, first batch ` +
              `[${splitState.pending.record.records.map((r) => r.line).join(',')}] ` +
              `on continuation ${splitHop} after ${splitWalk.join(' → ') || '(nothing)'} ` +
              `fits ${Buffer.byteLength(JSON.stringify(splitState), 'utf8')} state bytes without dropping a brief`
          );
          passed++;
          // THE DEFECT IS ONE GROUP MEMBER FAILING ITS GROUP'S RELATION
          // (class:RHYME, a SCHEME_VIOLATION), so a fresh run suspends on it
          // and a zero-attempt run stops at exit 3. ~~A typed L1 ending on a
          // word that does not rhyme with its partner's.~~ The member is the
          // qualified song's first group member that is neither the hook nor a
          // line a return repeats. Its line becomes the first drawn spare line
          // whose end word the screen finds standing in no relation with the
          // partner's end word, and the changed draft's grade must stand on
          // SCHEME_VIOLATION alone. A spare is passed over when the screen finds
          // a relation, or when its grade adds only flags in PASSABLE; any
          // other grade fails, and so does running out of spares.
          const Q = await qualified();
          const revisionSeed = Q.seed;
          const returnLines = new Set(Q.returns.flat());
          let member = null;
          let partner = null;
          for (const [x, y] of Q.groups)
            for (const [m, other] of [
              [x, y],
              [y, x],
            ])
              if (member === null && m !== Q.hook && !returnLines.has(m)) {
                member = m;
                partner = other;
              }
          assert.ok(
            member,
            `a group member outside the hook and the returns (plan seed ${Q.seed})`
          );
          const partnerEnd = endWord(Q.draft[partner - 1]);
          const spares = [
            ...new Map(
              SPARE_LINES.filter(
                (line) => !Q.draft.includes(line) && endWord(line) !== partnerEnd
              ).map((line) => [endWord(line), line])
            ).values(),
          ].slice(0, 11);
          const sparePairs = await screenWords([partnerEnd, ...spares.map(endWord)]);
          let revisionDraft = null;
          const sparesPassed = [];
          for (const [k, spare] of spares.entries()) {
            const hit = screenedPair(sparePairs, partnerEnd, endWord(spare));
            if (hit.refused || hit.relations.length > 0 || hit.coarse_relations.length > 0) {
              sparesPassed.push(`${k}: the screen finds a relation`);
              continue;
            }
            const draft = [...Q.draft];
            draft[member - 1] = spare;
            const v = JSON.parse(
              (
                await client.callTool(
                  {
                    name: 'lyric_grade',
                    arguments: { seed: Q.seed, ...Q.shape, draft, title: Q.title },
                  },
                  undefined,
                  LIVE_OPTS
                )
              ).content[1].text
            );
            const codes = flagCodes(v);
            if (
              v.certified === true &&
              codes.length > 0 &&
              codes.every((c) => c === 'SCHEME_VIOLATION')
            ) {
              const where = v.findings
                .filter((f) => f.severity === 'flag')
                .map((f) => f.locations ?? []);
              assert.ok(
                where.every((at) => at.includes(member) && at.includes(partner)),
                `spare ${k}'s violation stands on L${member} and L${partner}, not elsewhere: ` +
                  `${JSON.stringify(where)} (draw seed ${LIVE_SEED})`
              );
              revisionDraft = draft;
              break;
            }
            assert.ok(
              passable(v, ['SCHEME_VIOLATION']),
              `spare ${k} at L${member} (draw seed ${LIVE_SEED}) grades exit ${v.exit_code} with ` +
                `${JSON.stringify(codes)}: only a flag in PASSABLE beside the violation may pass it over`
            );
            sparesPassed.push(`${k}: ${codes.join('+')}`);
          }
          assert.ok(
            revisionDraft,
            `PREMISE: pool exhausted, no drawn spare line at L${member} fails its group alone (draw seed ${LIVE_SEED}, ` +
              `passed over [${sparesPassed.join('; ')}])`
          );
          // ~~`lines: 12, form: 'verse-chorus', relation: 'class:RHYME'`~~
          // REPINNED 2026-12-07: the qualified plan's own shape, each group
          // perfect rhyme (`QUALIFIED_SHAPE` says why).
          const withRevision = (extra) => ({
            seed: revisionSeed,
            ...Q.shape,
            title: Q.title,
            ...extra,
          });
          const rev1 = await client.callTool(
            { name: 'lyric_revise', arguments: withRevision({ draft: revisionDraft }) },
            undefined,
            LIVE_OPTS
          );
          assert.ok(!rev1.isError, 'lyric_revise answered without isError');
          assert.equal(
            rev1.content.length,
            2,
            `revise returns two blocks: question, then verdict; got ${rev1.content[0]?.text.slice(0, 2500)}`
          );
          const q1 = rev1.content[0].text;
          assert.ok(
            q1.startsWith(
              `[AWAITING PROPOSAL — seed ${revisionSeed} — 0 answer(s) on record — NO SONG YET]`
            ),
            'a fresh revision suspends awaiting the first proposal'
          );
          assert.ok(
            !q1.includes('[FINISHED') && !q1.includes('THE SONG, PERFORMANCE ORDER'),
            'NO render reaches a suspended response — the seam holds'
          );
          const rv1 = JSON.parse(rev1.content[1].text);
          assert.equal(
            rv1.exit_code,
            4,
            'suspension is exit 4, its own code — neither verdict nor failure'
          );
          assert.equal(rv1.status, 'awaiting_proposal', 'and says so in its own field');
          // M-219: the SUSPENDED verdict is the common row of a real run (32 of
          // round 11's 33) and it was built by hand without the path stamp.
          assert.ok(
            ['warm', 'cold', 'cold-fallback'].includes(rv1.path) && typeof rv1.ms === 'number',
            `a suspended verdict names its path and time too (got ${rv1.path}, ${rv1.ms})`
          );
          const st1 = decodeState(rv1.state);
          assert.ok(st1.pending && st1.pending.kind, 'the state carries the pending question');
          assert.equal(
            st1.connector_declarations.attempts,
            1,
            'the native journal preserves the actual default attempt budget'
          );
          assert.equal(st1.connector_declarations.backtrack, 1);
          assert.equal(
            st1.connector_declarations.max_rounds,
            undefined,
            'no round limit is declared by default'
          );
          // M-235: the row names the question left open; a first call folds nothing.
          assert.equal(
            rv1.asked && rv1.asked.kind,
            st1.pending.kind,
            'the row names the open question'
          );
          assert.equal(rv1.folded, null, 'a first call folds no answer');
          assert.equal(typeof rv1.draft_fp, 'string', 'and fingerprints the draft');
          // Round-trip: same state, no answer -> the SAME question, fast (the
          // harness refuses to advance past an unanswered pending — that refusal
          // IS the enforcement, and it must be idempotent or a retry would skip).
          const rev2 = await client.callTool(
            {
              name: 'lyric_revise',
              arguments: withRevision({
                draft: revisionDraft,
                state: rv1.state,
                run_id: rv1.run_id,
                run_revision: rv1.run_revision,
              }),
            },
            undefined,
            LIVE_OPTS
          );
          const rv2 = JSON.parse(rev2.content[1].text);
          assert.equal(rv2.exit_code, 4, 'an unanswered state re-suspends');
          assert.equal(
            decodeState(rv2.state).pending.prompt,
            st1.pending.prompt,
            'and re-asks the IDENTICAL question — the loop is resumed, not re-imagined'
          );
          // An answer with no state to answer is refused by the tool itself.
          // M-237: THE TOOL REMEMBERS THE RUN. An answer WITHOUT `state` on this
          // seed continues it — the state and the draft are carried by the tool
          // and the verdict says so; the run keeps its id.
          const pend1 = st1.pending;
          // The answer is the draft's own line(s), unchanged, as the split walk
          // above answers: it cannot close the violation, so the loop replaces
          // no line and the fresh run below may send the same draft. ~~A typed
          // word appended to each line.~~ A drawn line could happen to fit and
          // be accepted, and the draft would then put back a replaced line.
          const answer1 =
            pend1.kind === 'propose_batch'
              ? pend1.record.records
                  .map((r) => `L${r.line}: ${revisionDraft[r.line - 1]}`)
                  .join('\n')
              : pend1.kind === 'propose_group'
                ? pend1.record.members.map((n) => `L${n}: ${revisionDraft[n - 1]}`).join('\n')
                : revisionDraft[pend1.record.line - 1];
          const rev3 = await client.callTool(
            {
              name: 'lyric_revise',
              arguments: withRevision({
                run_id: rv2.run_id,
                run_revision: rv2.run_revision,
                answer: answer1,
              }),
            },
            undefined,
            LIVE_OPTS
          );
          assert.ok(
            !rev3.isError,
            `an answer without state continues the remembered run (got: ${String(rev3.content?.[0]?.text).slice(0, 200)})`
          );
          const rv3 = JSON.parse(rev3.content[1].text);
          assert.ok([0, 3, 4].includes(rv3.exit_code), `the run advanced (exit ${rv3.exit_code})`);
          assert.equal(rv3.run_state_carried, true, 'the tool carried the state');
          assert.equal(rv3.run_draft_carried, true, 'and the draft');
          assert.equal(typeof rv1.run_id, 'string', 'the first call minted a run id');
          assert.equal(rv3.run_id, rv1.run_id, 'the same run');
          // A seed with NO remembered run: `answer` without `state` still refuses.
          const revBad = await client.callTool(
            {
              name: 'lyric_revise',
              arguments: {
                seed: revisionSeed + 100000,
                // ~~relation: 'class:RHYME'~~ (2026-12-07): a seeded revise
                // takes no whole-song kind, and would refuse for that instead.
                draft: revisionDraft,
                answer: revisionDraft[member - 1],
              },
            },
            undefined,
            LIVE_OPTS
          );
          assert.ok(
            revBad.isError,
            '`answer` without `state` on a seed with no run refuses — there is no question it answers'
          );
          // `new_run` drops the record: zero answers, a different id.
          const rev4 = await client.callTool(
            {
              name: 'lyric_revise',
              arguments: withRevision({ draft: revisionDraft, new_run: true }),
            },
            undefined,
            LIVE_OPTS
          );
          assert.ok(
            !rev4.isError,
            `new_run opens a fresh run (got: ${String(rev4.content?.[0]?.text).slice(0, 200)})`
          );
          const rv4 = JSON.parse(rev4.content[1].text);
          assert.equal(rv4.answers_on_record ?? 0, 0, 'a fresh run has no answers');
          assert.notEqual(rv4.run_id, rv1.run_id, 'and a new id');
          const { RUNS: actualRuns } = await import('./lyric_tools.js');
          for (const [zeroDraft, expectedExit] of [
            [revisionDraft, 3],
            [Q.draft, 0],
          ]) {
            const zeroRes = await client.callTool(
              {
                name: 'lyric_revise',
                arguments: withRevision({
                  draft: zeroDraft,
                  new_run: true,
                  attempts: 0,
                  backtrack: 0,
                  max_rounds: 1,
                }),
              },
              undefined,
              LIVE_OPTS
            );
            assert.ok(!zeroRes.isError);
            const zeroVerdict = JSON.parse(zeroRes.content.at(-1).text);
            assert.equal(
              zeroVerdict.exit_code,
              expectedExit,
              'zero attempts distinguishes a definite standing flag from a clean finish without requesting a proposal'
            );
            assert.equal(zeroVerdict.certified, true);
            assert.deepEqual(
              zeroVerdict.final_draft,
              zeroDraft,
              'no proposal changed the accepted draft'
            );
            assert.equal(
              Object.hasOwn(zeroVerdict, 'asked'),
              false,
              'a stopped run carries no open question'
            );
            if (expectedExit === 3) {
              const zeroRun = actualRuns.get(zeroVerdict.run_id);
              assert.equal(
                zeroRun.decl.attempts,
                0,
                'the actual handler preserves explicit zero instead of substituting the default'
              );
              assert.equal(zeroRun.decl.backtrack, 0);
              assert.equal(zeroRun.decl.max_rounds, 1);
            } else {
              assert.equal(
                zeroVerdict.run_id,
                null,
                'a clean fresh finish creates no parked capability'
              );
            }
          }
          console.log(
            '  ok  lyric_revise live: suspends with the question, no render, state round-trips'
          );
          passed++;

          // THE WARM WORKER (M-155). The one claim that licenses it: the warm
          // path answers with the COLD PATH'S EXACT BYTES — same stdout, same
          // exit code — for every argv, including refusals, and a request served
          // AFTER another verb's request is not poisoned by it (the cross-verb
          // ordering below is the control). Then the operational half: the
          // worker PERSISTS between requests (that persistence is the entire
          // point — the memos live in it), and a killed worker costs one
          // fallback answer, never a wrong one.
          const { _workerInternals: WK } = await import('./lyric_tools.js');
          assert.ok(WK.enabled, 'the warm path is on by default (LYRIC_WORKER=0 disables)');
          const battery = [
            SCREEN_A,
            ['plan', '--seed=7', '--lines=22'],
            SCREEN_B,
            ['brief', 'no_such_file.txt', 'ABAB'], // a refusal, through both paths
          ];
          for (const argv of battery) {
            const warm = await WK.runWarm(argv).catch(() => null);
            const cold = await WK.runCold(argv);
            assert.ok(warm, `warm path answered for ${argv[0]}`);
            assert.equal(warm.code, cold.code, `${argv.join(' ')}: same exit code`);
            assert.equal(warm.stdout, cold.stdout, `${argv.join(' ')}: byte-identical stdout`);
          }
          const pidBefore = WK.pid();
          await WK.runWarm(SCREEN_A);
          assert.ok(
            pidBefore !== null && WK.pid() === pidBefore,
            'the worker persists across requests — the memos live in it'
          );
          WK.kill();
          const after = await WK.runWarm(SCREEN_A).catch(() => null);
          const afterCold = await WK.runCold(SCREEN_A);
          assert.ok(
            after && after.stdout === afterCold.stdout,
            'a killed worker respawns and still answers with the cold bytes'
          );
          console.log(
            '  ok  warm worker: byte-identical to cold on the battery, persists, survives a kill'
          );
          passed++;

          // The SAME plan the draft above was built from -- re-calling the tool
          // here ran the planner a second time on one seed and then asserted a
          // remembered `[CHORUS — 3 lines —` against it, which is the stale
          // literal repaired above wearing a second hat (doctrine 1: one
          // definition per question). `plannedRes` is that call; this check owns
          // the presentation contract, so it keeps its own assertions.
          assert.ok(
            planReport.includes(`[${headers[0][1]} — ${headers[0][2]} line`) &&
              !planReport.trimStart().startsWith('{'),
            'block 0 is the plan report as plain text, its own bracket headers intact'
          );
          assert.equal(
            JSON.parse(plannedRes.content[1].text).exit_code,
            0,
            'plan verdict block reports exit 0'
          );
          console.log('  ok  lyric_plan live: two blocks — the report plain, the verdict JSON');
          passed++;
        }

        if (runs('live-title')) {
          // `title` REACHES THE PLAN (MISSING.md M-93), and the only shape that
          // proves it is a DIFFERENCE between runs — accepting a field and
          // dropping it looks identical from the outside. Three runs, because the
          // coordinate moves TWO codes in opposite directions: undeclared leaves
          // the question REFUSED, a title inside the hook answers it YES, and a
          // title outside the hook answers NO and that answer is a FLAG.
          //
          // The blueprint's hook is the draft line at the plan's own hook slot,
          // and HOOK_TITLE is a run of three whole words of that line (see the
          // scaffold above), so it is a contiguous run inside the hook under any
          // seed. Containment is a normalised test of whole words as one
          // unbroken run, not a substring match, which is why the in-hook
          // title is three whole words.
          const titleReport = async (title) => {
            const res = await client.callTool(
              {
                name: 'lyric_grade',
                arguments: title === null ? withLines({ draft }) : withLines({ draft, title }),
              },
              undefined,
              LIVE_OPTS
            );
            assert.ok(!res.isError, `lyric_grade answered without isError (title=${title})`);
            return JSON.parse(res.content[1].text);
          };
          const noTitle = await titleReport(null);
          assert.ok(
            noTitle.report.includes('TITLE_UNDECLARED'),
            'with no title the question is REFUSED, not answered'
          );
          const inHook = await titleReport(HOOK_TITLE);
          assert.ok(
            !inHook.report.includes('TITLE_UNDECLARED'),
            'declaring a title REMOVES the refusal — the field is read, not dropped'
          );
          assert.ok(
            !inHook.report.includes('TITLE_NOT_IN_HOOK'),
            'and a title that is a run of words inside the hook answers YES'
          );
          const outOfTitle = absentTitle(draft);
          const outOfHook = await titleReport(outOfTitle);
          assert.ok(
            outOfHook.report.includes('TITLE_NOT_IN_HOOK'),
            'a title outside the hook answers NO'
          );
          assert.ok(
            outOfHook.findings.some((f) => f.code === 'TITLE_NOT_IN_HOOK' && f.severity === 'flag')
          );
          // REPINNED 2026-10-04, THE ANY-READING RULE reaches the meter: the
          // scaffold is judged throughout (see the grade above), so the title flag
          // stands on certified coverage, exit 3. ~~exit 2, coverage uncertified~~.
          // The unresolved case keeps a word no dictionary reads, which the ruling
          // never guesses, and the same title flag still cannot override it.
          assert.equal(outOfHook.exit_code, 3, 'the title flag stands on a fully judged scaffold');
          assert.equal(outOfHook.coverage.certified, true);
          // The last line ends on a drawn non-word, which no dictionary reads.
          const unreadableDraft = draft.map((line, i) =>
            i === draft.length - 1 ? endingOn(line, DRAWN.liveWords.nonwords[0]) : line
          );
          const unresolvedRes = await client.callTool(
            {
              name: 'lyric_grade',
              arguments: withLines({ draft: unreadableDraft, title: outOfTitle }),
            },
            undefined,
            LIVE_OPTS
          );
          assert.ok(!unresolvedRes.isError);
          const unresolved = JSON.parse(unresolvedRes.content[1].text);
          assert.equal(
            unresolved.exit_code,
            2,
            'a title flag cannot override unresolved scaffold obligations'
          );
          assert.equal(unresolved.coverage.certified, false);
          assert.ok(unresolved.findings.some((f) => f.code === 'TITLE_NOT_IN_HOOK'));
          // A separately qualified current seed controls clean0 versus flag3.
          // The only difference is the title; requested coverage and every lyric
          // remain identical. The unreadable scaffold above is the explicit
          // unjudged case.

          // The clean title is the qualified song's own, a run of its hook
          // line; the flagged one is two drawn words the song never uses.
          const Q = await qualified();
          const qualifiedTitle = async (title) => {
            const result = await client.callTool(
              {
                name: 'lyric_grade',
                arguments: {
                  seed: Q.seed,
                  ...Q.shape,
                  draft: Q.draft,
                  title,
                },
              },
              undefined,
              LIVE_OPTS
            );
            assert.ok(!result.isError);
            assert.equal(result.content.length, 2);
            return JSON.parse(result.content[1].text);
          };
          const qualifiedClean = await qualifiedTitle(Q.title);
          const qualifiedFlag = await qualifiedTitle(absentTitle(Q.draft));
          // ~~assert.equal(qualifiedClean.exit_code, 0); certified true; no flag
          // findings~~ Deleted 2026-12-10: `findQualified` kept this very draft
          // and title because their grade exits 0, so these three repeated the
          // filter and could not fail; the title's own effect is asserted below.
          assert.equal(qualifiedFlag.exit_code, 3);
          assert.equal(qualifiedFlag.certified, true);
          assert.deepEqual(qualifiedFlag.coverage, qualifiedClean.coverage);
          assert.deepEqual(
            qualifiedFlag.findings.filter((f) => f.severity === 'flag').map((f) => f.code),
            ['TITLE_NOT_IN_HOOK']
          );
          console.log('  ok  lyric_grade live: --title reaches the plan, both directions');
          passed++;
        }
      }

      if (runs('live-lookups')) {
        // The pasted-song check takes its exit from its verdict, as the grade
        // does (owner's ruling, 2026-11-15): a standing mandatory writing ban is
        // exit 3 and names the revise call, a pair nobody could judge is exit 2
        // and says what to declare, and only a clean check is exit 0.
        // The banned pair: a drawn rhyme pair spelled alike from the vowel on,
        // which the same-spelled-ending ban refuses. A pair with another flag
        // in PASSABLE beside that ban is passed over.
        let checked = null;
        let likeLines = null;
        const likePassed = [];
        // Too big for a whole-dictionary pass: same 53,827-pair like-spelled domain as above, and a lyric_check per pair
        // costs no less than a screen (about 2.7 s per call cold, 9.5 s on the first typed call). The draw stays.
        for (const pair of DRAWN.liveLike.pairs) {
          const v = await callText('lyric_check', { lines: pair, scheme: 'AA' });
          const codes = flagCodes(v);
          if (codes.length === 1 && codes[0] === 'HOMEOTELEUTON') {
            checked = v;
            likeLines = pair;
            break;
          }
          assert.ok(
            codes.includes('HOMEOTELEUTON') && passable(v, ['HOMEOTELEUTON']),
            `a drawn like-spelled pair is banned (${pair.join(' / ')}: exit ${v.exit_code}, flags ${codes})`
          );
          likePassed.push(
            `${endWord(pair[0])}/${endWord(pair[1])}: ${codes.join('+')} beside the ban`
          );
        }
        assert.ok(
          checked,
          `PREMISE: pool exhausted, no drawn like-spelled pair banned alone (seed ${DRAWN.liveLike.seed}; passed over [${likePassed.join('; ')}])`
        );
        assert.equal(checked.exit_code, 3, 'a standing flag is exit 3 on a check, as on a grade');
        assert.match(checked.meaning, /1 per-line and 0 whole-draft flag\(s\) stand/);
        assert.deepEqual(checked.next_call, { tool: 'lyric_revise', args: {} });
        assert.match(
          checked.next,
          /lyric_revise with these same lines and this same declaration, and no seed/
        );
        assert.equal(checked.banned_pairs, 1);
        assert.deepEqual(
          checked.banned.map(({ code, lines }) => [code, lines]),
          [['HOMEOTELEUTON', [1, 2]]]
        );
        assert.deepEqual(
          checked.findings.filter((f) => f.severity === 'flag').map((f) => [f.code, f.locations]),
          [['HOMEOTELEUTON', [1, 2]]]
        );
        assert.ok(checked.standing.some((s) => s.includes('[FLAG] HOMEOTELEUTON')));
        // The Lyrics page's banned-pairs card says what the engine just showed
        // above: every banned pair it counted is a flag. If the engine stops
        // flagging them, this is the sentence to change with it.
        assert.equal(
          checked.banned_pairs,
          checked.findings.filter(
            (f) => f.severity === 'flag' && checked.banned.some((b) => b.code === f.code)
          ).length
        );
        assert.ok(
          readFileSync(new URL('../src/pages/lyrics.js', import.meta.url), 'utf8').includes(
            "text: 'Each banned pair is a flag. The song is not finished while one stands.'"
          ),
          'the page card states the same thing'
        );
        assert.match(
          lyric.find((t) => t.name === 'lyric_check').description,
          /mandatory HOMEOTELEUTON and MODAL_RHYME flags/
        );
        // The clean pair: a drawn rhyme pair a writer could use. A pair with a
        // flag in PASSABLE is passed over.
        let cleanCheck = null;
        let cleanLines = null;
        const cleanPassed = [];
        for (const pair of DRAWN.livePairs.pairs.slice(2, 14)) {
          const v = await callText('lyric_check', { lines: pair, scheme: 'AA' });
          if (v.exit_code === 0) {
            cleanCheck = v;
            cleanLines = pair;
            break;
          }
          assert.ok(
            passable(v),
            `a drawn rhyme pair checks clean or is passed over (${pair.join(' / ')}: exit ${v.exit_code}, flags ${flagCodes(v)})`
          );
          cleanPassed.push(
            `${endWord(pair[0])}/${endWord(pair[1])}: exit ${v.exit_code}, ${flagCodes(v).join('+')}`
          );
        }
        assert.ok(
          cleanCheck,
          `PREMISE: pool exhausted, no drawn rhyme pair checks clean (seed ${DRAWN.livePairs.seed}; passed over [${cleanPassed.join('; ')}])`
        );
        // ~~assert.equal(cleanCheck.exit_code, 0);~~ Deleted 2026-12-10: the
        // loop above kept this pair because its check exits 0, so the assert
        // repeated the filter and could not fail.
        assert.equal(cleanCheck.certified, true);
        assert.equal(cleanCheck.banned_pairs, 0);
        assert.deepEqual(cleanCheck.banned, []);
        assert.deepEqual(
          cleanCheck.findings.filter((f) => f.severity === 'flag'),
          []
        );
        assert.equal(cleanCheck.next, undefined, 'a clean check names no next step');
        assert.equal(cleanCheck.next_call, undefined);
        // The one large field is asked for. Left out, the result says how to
        // ask; asked for, it is the whole report with its invocation, and
        // nothing else in the verdict differs.
        assert.equal(cleanCheck.schema_instance_evidence, undefined);
        assert.match(cleanCheck.evidence_omitted, /lyric_check again with evidence: true/);
        const withEvidence = await callText('lyric_check', {
          lines: cleanLines,
          scheme: 'AA',
          evidence: true,
        });
        assert.equal(withEvidence.schema_instance_evidence?.version, 1);
        assert.equal(withEvidence.schema_instance_evidence.invocation?.tool, 'lyric_check');
        assert.equal(
          withEvidence.schema_instance_evidence.invocation.declarations.evidence,
          undefined,
          'asking for the report declares nothing about the lyrics'
        );
        assert.equal(withEvidence.evidence_omitted, undefined);
        const sizeOf = (v) => JSON.stringify(v).length;
        assert.ok(
          sizeOf(cleanCheck) * 5 < sizeOf(withEvidence),
          `the default result is the small one (${sizeOf(cleanCheck)} against ${sizeOf(withEvidence)})`
        );
        {
          const { schema_instance_evidence: _e, ...rest } = withEvidence;
          const { evidence_omitted: _o, ...plain } = cleanCheck;
          for (const timing of ['ms', 'retained', 'tool_deadline', 'path', 'journal_id']) {
            delete rest[timing];
            delete plain[timing];
          }
          assert.deepEqual(rest, plain, 'the verdict is the same with and without the report');
        }
        // The third outcome: something could not be judged. The end word is
        // generated, not chosen: nine consonants from a fixed rule, which no
        // dictionary reads.
        const unreadWord = Array.from(
          { length: 9 },
          (_, i) => 'bcdfghjklmnpqrstvwxz'[(7 * i * i + 3 * i + 11) % 20]
        ).join('');
        const unjudged = await callText('lyric_check', {
          lines: [endingOn(cleanLines[0], unreadWord), cleanLines[1]],
          scheme: 'AA',
        });
        assert.equal(unjudged.exit_code, 2, 'a pair nobody could judge is exit 2, never 0');
        assert.equal(unjudged.certified, false);
        assert.match(unjudged.meaning, /coverage INCOMPLETE/);
        assert.match(unjudged.next, /could not be read: declare them with `pronunciations`/);
        assert.match(unjudged.next, /call lyric_check again with the same declaration/);
        assert.equal(unjudged.next_call, undefined, 'no single call is named at exit 2');
        // The word is named with its line, so nobody has to search for it.
        assert.ok(
          unjudged.next.startsWith(`L1: '${unreadWord}' has no dictionary reading.`),
          `the next step names the unread word and its line (got ${unjudged.next})`
        );
        console.log(
          '  ok  lyric_check live: exit 3 with a standing ban, exit 2 when a pair is not judged, exit 0 when clean'
        );
        passed++;
        const survivingBan = await callText('lyric_verify', {
          before: checked.final_draft,
          after: checked.final_draft,
          scheme: 'AA',
        });
        assert.equal(survivingBan.accepted, false);
        assert.equal(survivingBan.findings_measured, false);
        assert.equal(survivingBan.certified, false);
        assert.ok(!Object.hasOwn(survivingBan, 'banned_pairs'));
        assert.ok(!Object.hasOwn(survivingBan, 'flags'));
        assert.ok(
          /one that survived the change untouched is not reported/.test(survivingBan.scope)
        );
        assert.ok(/introduces is in `new`/.test(survivingBan.scope));

        // `structures` REACHES lyric_check (MISSING.md M-103's flag, wired here).
        // Mirrors quality/test_verbs.py §39: the binding assertion is a
        // DIFFERENCE between two runs on ONE draft, because a field accepted and
        // dropped is byte-identical to one never sent.
        // Lines 1 and 2 are the banned pair above. Lines 3 and 4 are drawn
        // lines ending on a drawn alliterating word pair: one consonant sound
        // begins both end words, and they share no rime, stressed vowel or
        // last consonant sound, so no relation of the broad default holds them
        // and the declared alliteration does. A candidate with a flag in
        // PASSABLE beyond the two this check is about is passed over. So is a
        // pair one of this block's other judges cannot place at its two end
        // words: the pararhyme judge (the screen's answer is null, as where a
        // word ends on a vowel), or the declared alliteration (it refuses the
        // pair for want of coordinates while naming the structure, so the
        // field was read). Each pass-over is printed.
        const flagRows = (v) =>
          v.findings
            .filter((f) => f.severity === 'flag')
            .map((f) => [f.code, f.locations])
            .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
        let stLines = null;
        let plain = null;
        let structured = null;
        const stPassed = [];
        // The alliteration structure is read from the catalog's own table
        // (quality/rhyme_types.PRESETS), as the one preset whose two anchors
        // are both WORD_INITIAL and whose channels are ("onset",).
        const ALLIT_ROWS = JSON.parse(
          execFileSync(
            process.env.LYRIC_PYTHON || 'python3',
            [
              '-c',
              'import json; from quality import rhyme_types as R; ' +
                'print(json.dumps([k for k, (a, b, ch) in R.PRESETS.items() ' +
                'if a == R.WORD_INITIAL and b == R.WORD_INITIAL and tuple(ch) == ("onset",)]))',
            ],
            { cwd: new URL('../lyric-harness', import.meta.url).pathname, encoding: 'utf8' }
          )
        );
        assert.equal(
          ALLIT_ROWS.length,
          1,
          `PREMISE: exactly one preset has both anchors WORD_INITIAL and channels (onset), found [${ALLIT_ROWS.join(', ')}]`
        );
        const [ALLIT_STRUCTURE] = ALLIT_ROWS;
        // The groups this block declares, and the one obligation the structured
        // group B (the pair on lines 3 and 4) refuses when the structure is
        // passed over: `rhyme:<line>:<line>:<group index>`.
        const STRUCT_GROUPS = '1,2;3,4';
        const STRUCT_LABELS = ['A', 'B'];
        const STRUCT_SETS = STRUCT_GROUPS.split(';').map((g) => g.split(',').map(Number));
        const STRUCT_B_INDEX = STRUCT_LABELS.indexOf('B');
        // THE DERIVATION, ASSERTED WHERE IT IS MADE (2026-12-11): the group
        // index the obligation carries is the position of the declared group
        // that holds the pair's two lines (the lines just after likeLines), so
        // an off-by-one is red here, by name, and not only downstream.
        assert.deepEqual(
          STRUCT_SETS[STRUCT_B_INDEX],
          [likeLines.length + 1, likeLines.length + 2],
          'the derived group index of the structured group B is the declared group holding the pair lines'
        );
        const STRUCT_B_OBLIGATION = `rhyme:${STRUCT_SETS[STRUCT_B_INDEX].join(':')}:${STRUCT_B_INDEX}`;
        const { dictionaryReadings } = await import('./corpus_lines.mjs');
        // The program's own wording of a structure refusal: the report lines
        // that name the structure.
        const refusalWording = (report) =>
          [
            ...new Set(
              report
                .split('\n')
                .map((l) => l.trim())
                .filter((l) => l.includes(`'${ALLIT_STRUCTURE}'`) && !l.startsWith('FINDING'))
            ),
          ].join(' | ');
        // THE NO-COORDINATES PASS-OVER, BUILT BY RULE (2026-12-11), so it runs
        // at every seed and not where a draw happens to land on it. The two
        // end words are drawn from the raw dictionary (lyric-harness/
        // cmudict.dict) by rule: a word whose pronunciation holds no vowel
        // sound has no syllable for the alliteration's word-initial anchor to
        // stand on, and each has a single reading, so the refusal is the
        // no-coordinates one and never the undecided-reading one. Fewer than
        // two such words fails by name.
        const CMU_PATH = fileURLToPath(new URL('../lyric-harness/cmudict.dict', import.meta.url));
        const isVowelPhone = (ph) => /^[A-Z]+[0-2]$/.test(ph);
        const vowelless = [
          ...new Set(
            readFileSync(CMU_PATH, 'utf8')
              .split('\n')
              .map((row) => row.split('#')[0].trim().split(/\s+/))
              .filter(([head, ...ph]) => /^[a-z]+$/.test(head) && !ph.some(isVowelPhone))
              .map(([head]) => head)
          ),
        ];
        const vowellessReadings = dictionaryReadings(vowelless);
        const singleVowelless = vowelless.filter((w) => {
          const r = vowellessReadings.get(w);
          return r.length === 1 && !r[0].split(' ').some(isVowelPhone);
        });
        assert.ok(
          singleVowelless.length >= 2,
          `PREMISE: two single-reading dictionary words with no vowel sound (${singleVowelless.length} found)`
        );
        let lcg = Number(DRAWN.liveAllit.seed) % 2147483647 || 1;
        const nextIndex = (n) => {
          lcg = (lcg * 48271) % 2147483647;
          return lcg % n;
        };
        const nc3 = singleVowelless.splice(nextIndex(singleVowelless.length), 1)[0];
        const nc4 = singleVowelless[nextIndex(singleVowelless.length)];
        const ncLines = [
          ...likeLines,
          endingOn(STRUCTURE_LINES[0], nc3),
          endingOn(STRUCTURE_LINES[1], nc4),
        ];
        const ncv = await callText('lyric_check', {
          lines: ncLines,
          groups: STRUCT_GROUPS,
          structures: `B:${ALLIT_STRUCTURE}`,
        });
        assert.equal(ncv.exit_code, 2, 'two end words with no vowel sound: the declared alliteration is refused, exit 2');
        assert.deepEqual(
          ncv.coverage.refused_obligations,
          [STRUCT_B_OBLIGATION],
          'the refusal is the structured group B alone'
        );
        assert.ok(
          ncv.report.includes(ALLIT_STRUCTURE),
          'the no-coordinates refusal names the declared structure'
        );
        // Too big for a whole-dictionary pass: the alliterating end-word pair domain is quadratic in the dictionary
        // (135166 entries) at the same per-pair cost, and each candidate needs 2 lyric_check calls. The draw stays.
        for (const [k, [w3, w4]] of DRAWN.liveAllit.word_pairs.entries()) {
          const [placed] = await screenWords([w3, w4], 'type:pararhyme');
          if (placed.named === null) {
            stPassed.push(`${w3}/${w4}: named=${placed.named}`);
            continue;
          }
          const lines = [
            ...likeLines,
            endingOn(STRUCTURE_LINES[2 * k], w3),
            endingOn(STRUCTURE_LINES[2 * k + 1], w4),
          ];
          const v = await callText('lyric_check', { lines, groups: STRUCT_GROUPS });
          if (flagRows(v).length !== 2) {
            assert.ok(
              passable(v, ['HOMEOTELEUTON', 'SCHEME_VIOLATION']),
              `drawn structure lines are judged or passed over (${w3}/${w4}: exit ${v.exit_code}, flags ${flagCodes(v)}, seed ${DRAWN.liveAllit.seed})`
            );
            stPassed.push(`${w3}/${w4}: ${flagCodes(v).join('+')}`);
            continue;
          }
          const sv = await callText('lyric_check', {
            lines,
            groups: STRUCT_GROUPS,
            structures: `B:${ALLIT_STRUCTURE}`,
          });
          if (
            sv.exit_code === 2 &&
            JSON.stringify(sv.coverage.refused_obligations) ===
              JSON.stringify([STRUCT_B_OBLIGATION])
          ) {
            // The refusal is the catalog's pass-over of a pair it cannot place.
            // A word with more than one reading is a different, undecided
            // refusal (a fact about the drawn words); with one reading each
            // the refusal is the no-coordinates one, and the report must name
            // the structure whichever way it was refused.
            const readings = dictionaryReadings([w3, w4]);
            assert.ok(
              sv.report.includes(ALLIT_STRUCTURE),
              `the refusal names the declared structure '${ALLIT_STRUCTURE}' (${w3}/${w4}, seed ${DRAWN.liveAllit.seed})`
            );
            stPassed.push(
              `${w3}/${w4} [${readings.get(w3.toLowerCase()).length}+${readings.get(w4.toLowerCase()).length} readings]: ${refusalWording(sv.report)}`
            );
            continue;
          }
          stLines = lines;
          plain = v;
          structured = sv;
          break;
        }
        assert.ok(
          plain,
          `drawn structure lines with no other flag (seed ${DRAWN.liveAllit.seed}, passed over [${stPassed.join('; ')}])`
        );
        console.log(`  ..  structure pair: passed over [${stPassed.join('; ')}]`);
        assert.equal(plain.exit_code, 3, 'a judged pair that breaks its scheme is a flag: exit 3');
        // REPINNED 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule
        // 5; measured, as test_verbs.py §39): an alliterating end pair is
        // JUDGED under the broad default now — no whole reading of the two
        // words holds any relation — so the plain run certifies with a
        // SCHEME_VIOLATION on [3, 4], and the declared alliteration below is
        // still what removes it.
        // superseded: certified false, refused_obligations ['rhyme:3:4:1'].
        assert.equal(plain.certified, true, 'the end pair is judged under the broad default');
        assert.equal(plain.coverage.certified, true);
        assert.deepEqual(plain.coverage.refused_obligations, []);
        assert.deepEqual(
          plain.findings
            .filter((f) => f.severity === 'flag')
            .map((f) => [f.code, f.locations])
            .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)),
          [
            ['HOMEOTELEUTON', [1, 2]],
            ['SCHEME_VIOLATION', [3, 4]],
          ],
          'and judged a violation under the default'
        );
        assert.ok(
          !structured.report.includes('SCHEME_VIOLATION'),
          'and NOT one under the declared alliteration — the field is read, not dropped'
        );
        assert.equal(structured.exit_code, 3, 'the ban on lines 1 and 2 still stands');
        assert.deepEqual(
          structured.findings
            .filter((f) => f.severity === 'flag')
            .map((f) => [f.code, f.locations]),
          [['HOMEOTELEUTON', [1, 2]]]
        );
        assert.equal(structured.coverage.certified, true);
        assert.equal(structured.coverage.pairs_judged, 2);
        const narrowed = await callText('lyric_check', {
          lines: stLines,
          groups: STRUCT_GROUPS,
          relation: 'class:RHYME',
        });
        assert.equal(narrowed.exit_code, 3, 'a definite violation is exit 3');
        assert.equal(narrowed.coverage.certified, true);
        assert.deepEqual(
          narrowed.findings
            .filter((f) => f.severity === 'flag')
            .map((f) => [f.code, f.locations])
            .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)),
          [
            ['HOMEOTELEUTON', [1, 2]],
            ['SCHEME_VIOLATION', [3, 4]],
          ]
        );
        // The non-rhyme structured group B is not asked for a writing ban. The
        // verdict names it without hiding group A's actual ban.
        assert.deepEqual(
          structured.ban_not_asked.map((row) => row.lines),
          [[3, 4]],
          'the structured group B is named as not asked'
        );
        assert.equal(structured.banned_pairs, 1, 'group A retains its one writing ban');
        const allStructured = await callText('lyric_check', {
          lines: stLines,
          groups: STRUCT_GROUPS,
          structures: `A:${ALLIT_STRUCTURE},B:${ALLIT_STRUCTURE}`,
        });
        assert.equal(allStructured.banned_pairs, null, 'no pair asked: null, never a clean zero');
        assert.match(allStructured.banned_pairs_reason, /not asked/);
        assert.ok(
          structured.structures_uncalibrated &&
            structured.structures_uncalibrated.includes(ALLIT_STRUCTURE),
          'the verdict carries structures_uncalibrated, naming the row'
        );
        assert.ok(
          /correctness is graded/i.test(structured.structures_uncalibrated) &&
            /laziness is NOT graded/i.test(structured.structures_uncalibrated),
          'the authenticated finding itself says correctness is graded and laziness is not'
        );
        // A label absent from the declared vocabulary, made by rule: two declared
        // structure names joined by a hyphen, picked by the draw seed, and proved
        // absent from the catalog's own names and aliases by asking the catalog
        // to resolve it. The refusal's wording and counts are the catalog's own.
        const catalog = JSON.parse(
          execFileSync(
            process.env.LYRIC_PYTHON || 'python3',
            [
              '-c',
              'import json; from quality import structures as S; ' +
                'print(json.dumps({"names": S.names(), "aliases": ' +
                'sorted({a for r in S.STRUCTURES.values() for a in r.aliases})}))',
            ],
            { cwd: new URL('../lyric-harness', import.meta.url).pathname, encoding: 'utf8' }
          )
        );
        const declaredKeys = new Set([...catalog.names, ...catalog.aliases]);
        const labelSeed = Number(DRAWN.liveAllit.seed);
        let bogusLabel = null;
        for (let step = 0; step < catalog.names.length && bogusLabel === null; step++) {
          const first = catalog.names[(labelSeed + step) % catalog.names.length];
          const second = catalog.names[(labelSeed * 7 + step * 3 + 1) % catalog.names.length];
          if (!declaredKeys.has(`${first}-${second}`)) bogusLabel = `${first}-${second}`;
        }
        assert.ok(bogusLabel, 'PREMISE: a joined pair of declared names that is not in the list');
        const refusalOf = JSON.parse(
          execFileSync(
            process.env.LYRIC_PYTHON || 'python3',
            [
              '-c',
              'import json, sys; from quality import structures as S\n' +
                'try:\n S.resolve(sys.argv[1]); print(json.dumps({"declared": True}))\n' +
                'except S.StructureRefused as e:\n print(json.dumps({"declared": False, "message": str(e)}))',
              bogusLabel,
            ],
            { cwd: new URL('../lyric-harness', import.meta.url).pathname, encoding: 'utf8' }
          )
        );
        assert.equal(
          refusalOf.declared,
          false,
          `PREMISE: the generated label '${bogusLabel}' is not in the declared structure list`
        );
        // The part of the catalog's refusal before its listing of names: the
        // wording and the structure and alias counts.
        const refusalHead = refusalOf.message.split(' Structures: ')[0];
        assert.ok(refusalHead.includes(`${catalog.names.length} structures`));
        const bogus = await callText('lyric_check', {
          lines: stLines,
          groups: '1,2',
          structures: `A:${bogusLabel}`,
        });
        assert.equal(bogus.exit_code, 2, 'an unknown row REFUSES rather than defaulting');
        assert.ok(
          bogus.report.includes(refusalHead),
          "...through the catalog's own message, with the vocabulary size in it"
        );
        // M-309: a group may require a relation AND a structure; both are
        // judged and both must hold (M-102's refusal is retired).
        const collide = await callText('lyric_check', {
          lines: stLines,
          groups: STRUCT_GROUPS,
          structures: `B:${ALLIT_STRUCTURE}`,
          relation: 'type:pararhyme',
        });
        assert.notEqual(collide.exit_code, 2, 'a song-wide relation beside a structure is JUDGED');
        assert.ok(
          collide.report.includes('pararhyme') && collide.report.includes(ALLIT_STRUCTURE),
          '...under both the declared relation and the declared structure'
        );
        console.log(
          '  ok  lyric_check live: --structures reaches the mandate, with its disclosure'
        );
        passed++;

        // `lyric_sweep` — the seed search, bounded. The claims this tool makes
        // that nothing else checks are: the bound is real, the windows COMPOSE
        // (which is what makes a bound pagination rather than truncation), the
        // vocabulary description is a checked restatement rather than a second
        // copy, and it does not rank.
        // The predicate is TIGHT so accepted_count > 0 keeps the checks
        // non-vacuous. It does NOT promise to sit under the harness's printed
        // ACCEPTED cap of 40: this comment used to say "240 seeds accept 28
        // here, under the cap", and the 2026-08-28 seed remap (M-52's patter
        // row) moved that to 41 — one over the cap on the spanning window while
        // both halves fit, which is exactly the remembered-rate staleness the
        // two-block check above was rebuilt to end. The membership check below
        // therefore reads the verdict's own truncation disclosure instead of
        // assuming the rate.
        // THE CEILING IS READ FROM THE CONNECTOR, NOT RETYPED HERE (doctrine 1):
        // a second copy of a derived bound is the copy that goes stale, which is
        // exactly what the 2026-09-05 re-derivation found in this file.
        const toolsSrc = readFileSync(new URL('./lyric_tools.js', import.meta.url), 'utf8');
        const sweepCeil = /const MAX_SWEEP_SEEDS = (\d+);/.exec(toolsSrc);
        assert.ok(sweepCeil, 'lyric_tools.js declares the sweep ceiling');
        const MAX_SWEEP = Number(sweepCeil[1]);
        assert.ok(MAX_SWEEP >= 8, `the ceiling is a usable window (got ${MAX_SWEEP})`);
        const HALF = Math.floor(MAX_SWEEP / 2);
        // REPINNED 2026-09-05 (`MISSING.md` M-239): the windows were
        // ~~120 / 120 / 240~~ and the predicate ~~['lines>=24', 'lines<=28']~~.
        // Both moved for the same reason and neither is a taste: the sweep's
        // ceiling is 28 seeds now (a plan draws a median 201 lines under the
        // derived envelope, so a seed costs ~510ms and the window that answers
        // inside the client's clock is that much smaller), so a 120-seed call
        // is REFUSED; and a five-value band out of 436 accepts ~1% of seeds,
        // which over 28 draws is a coin toss rather than a check — the
        // `accepted_count > 0` line above exists precisely so this block is not
        // vacuous, and a predicate that usually accepts nothing would make it
        // vacuous by luck. `lines>=24` rejects 12..23 and accepts the rest, so
        // it is still a predicate doing work and the composition claim is
        // unchanged.
        const sweepA = await callText('lyric_sweep', {
          seed_from: 1,
          count: HALF,
          want: ['lines>=24'],
        });
        assert.equal(sweepA.swept, HALF, 'the window is the one that was asked for');
        assert.ok(sweepA.accepted_count > 0, 'and it found seeds, so this check is not vacuous');
        assert.equal(
          sweepA.window.next_seed_from,
          1 + HALF,
          'the next window starts where this one ended'
        );
        // A sweep that names no form draws a catalog setting afresh (#902),
        // so the next two windows name the setting this one drew: all three
        // then plan one function of the seed, which is what composition asks.
        const drawn = sweepA.catalog_selection;
        assert.equal(typeof drawn?.catalog_form, 'string', 'the sweep names the setting it drew');
        const sweepB = await callText('lyric_sweep', {
          ...drawn,
          seed_from: 1 + HALF,
          count: HALF,
          want: ['lines>=24'],
        });
        const sweepAB = await callText('lyric_sweep', {
          ...drawn,
          seed_from: 1,
          count: 2 * HALF,
          want: ['lines>=24'],
        });
        // COMPOSITION IS THE LOAD-BEARING CLAIM. A plan is a pure function of
        // its seed, so two windows must equal the one that spans them — counts
        // and membership both. Without this the bound is just truncation with a
        // friendly name.
        assert.equal(
          sweepA.accepted_count + sweepB.accepted_count,
          sweepAB.accepted_count,
          'two windows accept exactly what the window spanning them accepts'
        );
        assert.equal(
          sweepA.planned + sweepB.planned,
          sweepAB.planned,
          '...and the planned counts add'
        );
        // MEMBERSHIP, under the disclosed cap. Every shown list is a PREFIX of
        // its window's accepted seeds in seed order, so the span's shown list
        // must be a prefix of its halves' concatenation whatever the cap cuts —
        // strict equality is the cap-free special case, not a separate claim.
        // The flag is charged per window against the two counts it relates, so
        // a truncation can neither hide nor be claimed idly.
        const concatShown = [...sweepA.accepted_shown, ...sweepB.accepted_shown];
        assert.deepEqual(
          concatShown.slice(0, sweepAB.accepted_shown.length),
          sweepAB.accepted_shown,
          '...and the shown seeds are the same, in the same order (the span is a prefix of its halves)'
        );
        for (const [label, w] of [
          ['A', sweepA],
          ['B', sweepB],
          ['AB', sweepAB],
        ])
          assert.equal(
            w.accepted_truncated === true,
            w.accepted_shown.length < w.accepted_count,
            `window ${label}'s truncation flag agrees with its own two counts`
          );
        if (!sweepAB.accepted_truncated)
          assert.equal(
            concatShown.length,
            sweepAB.accepted_shown.length,
            'no truncation claimed, so the halves and the span show identical lists'
          );
        // IT DOES NOT RANK, and the report says so in its own words.
        assert.ok(
          sweepAB.report.includes('does NOT rank') && sweepAB.report.includes('doctrine 19'),
          'the report carries its own not-ranked disclosure'
        );
        for (const k of ['best', 'top', 'score', 'ranked'])
          assert.ok(!(k in sweepAB), `the verdict carries no '${k}' key`);
        assert.deepEqual(
          [...sweepAB.accepted_shown].sort((x, y) => x - y),
          sweepAB.accepted_shown,
          'and the accepted seeds are in seed order'
        );
        // THE BOUND IS REAL AND NAMED.
        const over = await client.callTool(
          // REPINNED 2026-09-05 (M-239): ~~513~~, one past the old 512 ceiling.
          { name: 'lyric_sweep', arguments: { seed_from: 1, count: MAX_SWEEP + 1 } },
          undefined,
          LIVE_OPTS
        );
        assert.ok(over.isError, 'a window past the ceiling is refused');
        // THE VOCABULARY DESCRIPTION IS CHECKED, NOT TRUSTED. The harness prints
        // the whole closed table when it refuses an undeclared name; every name
        // it lists must appear in this tool's own `want` description, or the
        // description is a second copy that has drifted.
        const bogusWant = await callText('lyric_sweep', {
          seed_from: 1,
          count: 4,
          want: ['zzz<=1'],
        });
        assert.equal(bogusWant.exit_code, 2, 'an undeclared predicate name REFUSES');
        const declared = (bogusWant.report.match(/Declared: ([^.]*)\./) || [])[1];
        assert.ok(declared, 'and the refusal prints the whole declared vocabulary');
        // Read the ADVERTISED schema, not the module's export: what a client
        // sees is what has to agree with the harness, and the SDK rewrites the
        // schema on the way out.
        const sweepTool = tools.find((t) => t.name === 'lyric_sweep');
        const described = sweepTool.inputSchema.properties.want.description || '';
        const missing = declared
          .split(',')
          .map((x) => x.trim())
          .filter((x) => x && !described.includes(x));
        assert.deepEqual(
          missing,
          [],
          `every declared predicate name appears in the tool description (missing: ${missing})`
        );
        // TRUNCATION IS DISCLOSED, NOT SILENT. A no-predicate window accepts
        // every seed that plans, so the printed list is cut at 40 and the count
        // is not — a field holding 40 of N with no flag would be the silent
        // substitution this repo refuses.
        // REPINNED 2026-09-05 (M-239): ~~a 64-seed window, whose accepted list
        // ran past the harness's printed cap of 40 and exercised the truncation
        // disclosure live~~. THE CAP IS NOW OUT OF REACH THROUGH ONE CALL: the
        // derived ceiling is 28 seeds, so no single window can accept 41, and
        // the live surface can no longer show a truncated list. What is still
        // checkable live is the SAME INVARIANT the three windows above are
        // charged with — the flag agrees with the two counts — so it is checked
        // here too rather than dropped, and the unreachability is stated rather
        // than left as a check that quietly always passes (doctrine 48).
        const wide = await callText('lyric_sweep', { seed_from: 1, count: MAX_SWEEP });
        // A sweep that names no form draws a catalog setting (#902), and that
        // setting can turn some seeds down, so the window is the seeds swept
        // and the accepted ones are the seeds that planned.
        assert.equal(wide.swept, MAX_SWEEP, 'the whole window is swept');
        assert.ok(wide.planned > 0, 'some seed in the window plans');
        assert.equal(
          wide.planned + wide.planner_refused,
          MAX_SWEEP,
          'each seed plans or is refused'
        );
        assert.equal(
          wide.accepted_count,
          wide.planned,
          'with no predicate every seed that plans is accepted'
        );
        assert.equal(
          wide.accepted_truncated === true,
          wide.accepted_shown.length < wide.accepted_count,
          "the full window's truncation flag agrees with its own two counts"
        );
        assert.equal(
          wide.accepted_truncated,
          false,
          `and at the derived ceiling nothing is cut: ${MAX_SWEEP} accepted seeds sit under the harness cap of 40`
        );
        console.log('  ok  lyric_sweep live: bounded, composes, and does not rank');
        passed++;

        // `lyric_verify` — the other half of a revision round. The claims that
        // needed their own checks are the two that would have been silently
        // wrong under a reused verdictOf: the exit code does NOT carry the
        // verdict, and this verb reports no banned pairs BY CONSTRUCTION.
        //
        // RELATION DECLARED 2026-08-26 (M-116 repin): under the
        // whole-vocabulary default the fixture's broken pair SATISFIES — its lines
        // stand in the chain-rhyme schema — so the "violation" these checks
        // revise stopped existing and the fix was correctly rejected as
        // repairing nothing. These are LOOP-MECHANICS checks (accepted,
        // fixed_count, targeted), so they declare class:RHYME, the same
        // narrowing every loop-mechanics fixture in quality/ took: a declared
        // relation silences the vocabulary default (M-126 defers to it), and
        // it also makes `relation` a READ field on this verb rather than a
        // parsed one. Validated at the CLI: violation restored, fix ACCEPTED
        // (fixed 1, changed only [2]), no-op REJECTED, targeted flips the
        // untargeted-rewrite verdict.
        const V_RELATION = 'class:RHYME';
        // DRAWN (the owner's rule, 1 Dec 2026). ~~A mechanical fixture of
        // seeded dictionary words before three typed end words.~~ The fix is a
        // drawn rhyme pair the screen finds rhyming under the declared relation
        // with no writing ban; the broken pair keeps its first line and ends
        // the second on a drawn line whose end word the screen finds in no
        // relation with the first's. Each is the first drawn candidate with the
        // property, and running out fails.
        const tail = (line) => line.match(/[A-Za-z]+(?:'[A-Za-z]+)*/g).at(-1);
        // A pair the screen accepts is graded alone first, under the group and
        // relation the verify below declares: one whose lines carry only flags
        // in PASSABLE (a word-share count of two drawn lines) is passed over,
        // since verify would reject the fix for that new flag; any other flag
        // fails.
        let vPair = null;
        let vPairAlone = null;
        const vPassed = [];
        for (let at = 100; at < DRAWN.livePairs.pairs.length && !vPair; at += 6) {
          const chunk = DRAWN.livePairs.pairs.slice(at, at + 6);
          const pairs = await screenWords(chunk.flatMap(([x, y]) => [endWord(x), endWord(y)]));
          for (const [x, y] of chunk) {
            const hit = screenedPair(pairs, endWord(x), endWord(y));
            if (hit.named !== true || hit.codes.length > 0) {
              vPassed.push(
                `${endWord(x)}/${endWord(y)}: the screen ${hit.named !== true ? 'does not name the declared relation' : `names ${hit.codes.join('+')}`}`
              );
              continue;
            }
            const alone = await callText('lyric_check', {
              lines: [x, y],
              groups: '1,2',
              relation: V_RELATION,
            });
            if (flagCodes(alone).length === 0) {
              vPair = [x, y];
              vPairAlone = alone;
              break;
            }
            assert.ok(
              passable(alone),
              `verify pair ${endWord(x)}/${endWord(y)} graded alone carries ` +
                `${JSON.stringify(flagCodes(alone))}: only a flag in PASSABLE may pass it over`
            );
            vPassed.push(`${endWord(x)}/${endWord(y)}: ${flagCodes(alone).join('+')}`);
          }
        }
        assert.ok(
          vPair,
          `PREMISE: pool exhausted, no drawn rhyme pair the screen accepts (seed ${DRAWN.livePairs.seed}; ` +
            `passed over [${vPassed.join('; ')}])`
        );
        const vEnd = endWord(vPair[0]);
        const vSpares = [
          ...new Map(
            FILL_LINES.slice(-12)
              .filter((line) => endWord(line) !== vEnd)
              .map((line) => [endWord(line), line])
          ).values(),
        ].slice(0, 11);
        const vScreen = await screenWords([vEnd, ...vSpares.map(endWord)]);
        // The broken draft is graded alone too, under the same group and
        // relation, before verify runs: its pair must carry SCHEME_VIOLATION,
        // the one finding the fix is for. Verify counts every finding the fix
        // clears, so a spare whose draft also carries a flag in PASSABLE (a
        // whole-draft count the fix can clear as well, as FUNCTION_WORD_HEAVY
        // did at draw seed 8) is passed over and printed; any other flag fails.
        // Verify counts notes too: a spare whose draft carries a note the
        // fixed pair does not (UNIFORM_LINE_LENGTH, a whole-draft count of
        // its two lines' lengths) would have that note counted as fixed as
        // well, so it is passed over and printed the same way.
        const findingCodes = (v) => (v.findings || []).map((f) => f.code);
        const vGoodCodes = new Set(findingCodes(vPairAlone));
        let vBroken = null;
        for (const line of vSpares) {
          const hit = screenedPair(vScreen, vEnd, endWord(line));
          if (hit.refused || hit.relations.length > 0 || hit.coarse_relations.length > 0) {
            vPassed.push(
              `spare ${endWord(line)}: ${hit.refused ? 'the screen cannot place the pair' : 'the screen finds a relation'}`
            );
            continue;
          }
          const alone = await callText('lyric_check', {
            lines: [vPair[0], line],
            groups: '1,2',
            relation: V_RELATION,
          });
          const codes = flagCodes(alone);
          const vNotes = findingCodes(alone).filter(
            (code) => !codes.includes(code) && !vGoodCodes.has(code)
          );
          if (
            alone.certified === true &&
            codes.length > 0 &&
            codes.every((code) => code === 'SCHEME_VIOLATION') &&
            vNotes.length === 0
          ) {
            vBroken = line;
            break;
          }
          if (
            alone.certified === true &&
            codes.length > 0 &&
            codes.every((code) => code === 'SCHEME_VIOLATION')
          ) {
            // A note the fixed pair does not carry would be counted as fixed
            // too, so verify's count would not be the one violation: a
            // premise of this draft, passed over with the notes named.
            vPassed.push(`spare ${endWord(line)}: also carries the note(s) ${vNotes.join('+')}`);
            continue;
          }
          assert.ok(
            passable(alone, ['SCHEME_VIOLATION']),
            `verify spare ${endWord(line)} after ${vEnd} graded alone carries ` +
              `${JSON.stringify(codes)}: only a flag in PASSABLE beside the violation may pass it over`
          );
          vPassed.push(`spare ${endWord(line)}: ${codes.join('+')}`);
        }
        if (vPassed.length) console.log(`  verify pair passed over: ${vPassed.join('; ')}`);
        assert.ok(
          vBroken,
          `PREMISE: pool exhausted, no drawn line whose draft with L1 carries the violation alone (seed ${LIVE_SEED}; ` +
            `passed over [${vPassed.join('; ')}])`
        );
        const vBefore = [vPair[0], vBroken];
        const vGood = [vPair[0], vPair[1]];
        const ok = await callText('lyric_verify', {
          before: vBefore,
          after: vGood,
          groups: '1,2',
          relation: V_RELATION,
        });
        assert.equal(ok.accepted, true, 'a revision that fixes the violation is ACCEPTED');
        assert.equal(ok.fixed_count, 1, '...and the fixed count is reported');
        // THE EXIT CODE IS 0 EITHER WAY. A connector reading exit_code would
        // call a refused revision "no flag stands".
        const bad = await callText('lyric_verify', {
          before: vBefore,
          after: vBefore,
          groups: '1,2',
          relation: V_RELATION,
        });
        assert.equal(bad.accepted, false, 'a no-op revision is REJECTED');
        assert.equal(bad.exit_code, ok.exit_code, 'and BOTH exit with the same code');
        assert.equal(bad.exit_code, 0, '...which is 0 — the verdict is an answer, not an error');
        assert.ok(
          /read accepted and reasons/i.test(bad.meaning) &&
            /exit zero means the comparison answered/i.test(bad.meaning),
          'the meaning distinguishes the comparison answer from accepting the change'
        );
        // IT IS A DIFF AND SAYS SO. verify cannot speak about a defect that
        // survived the change untouched, so it must not carry banned_pairs —
        // an absent banned_pairs here would read as "no banned pairs".
        assert.ok(!('banned_pairs' in ok), 'no banned_pairs field: verify cannot answer that');
        assert.ok(
          /one that survived the change untouched is not reported/i.test(ok.scope) &&
            /lyric_grade/.test(ok.scope),
          '...and the scope field says so, pointing at the verb that can'
        );
        // TARGETED IS THE SOLE GATE on the untargeted-rewrite rejection, and
        // the only shape that proves it is read is OPPOSITE verdicts on one diff.
        // An untargeted rewrite of L1: another drawn line ending on L1's own
        // end word, so the rhyme the fix made still holds.
        const vOther = FILL_LINES.slice(-24, -12).find((line) => line !== vGood[0]);
        const untargeted = [endingOn(vOther, tail(vGood[0])), vGood[1]];
        const free = await callText('lyric_verify', {
          before: vBefore,
          after: untargeted,
          groups: '1,2',
          relation: V_RELATION,
        });
        const scoped = await callText('lyric_verify', {
          before: vBefore,
          after: untargeted,
          groups: '1,2',
          relation: V_RELATION,
          targeted: [2],
        });
        assert.notEqual(
          free.accepted,
          scoped.accepted,
          'declaring targeted changes the verdict on the identical diff — the field is read'
        );
        assert.equal(
          scoped.accepted,
          false,
          '...and the run that named line 2 refuses the L1 rewrite'
        );
        console.log('  ok  lyric_verify live: accepted is the verdict, and targeted is read');
        passed++;
      }
    }
  } catch (err) {
    if (!PART && /Cannot find package|Cannot find module/.test(err.message)) {
      console.log('  --  lyric family checks skipped (SDK not installed in-container)');
    } else {
      console.error(`FAIL  lyric family\n      ${err.stack || err.message}`);
      process.exitCode = 1;
    }
  }
}

// GHSA-mrhx-c7xc-m3w5: an array whose items all fail makes zod build one issue
// per item, and the refusal grows with it (measured: 20,000 bad items -> a
// 2.8 MB error and +300 MiB per 4.2 MiB request, on zod 4.4.3 and 4.6.7 alike).
// A maxItems cap is checked first, so the refusal is one issue whatever the
// size. Issue counts and response sizes, not RSS, so the check is deterministic.
await check(
  'oversized arrays and free-text queries are refused before the work they would cost (GHSA-mrhx-c7xc-m3w5)',
  async () => {
    const here = new URL('.', import.meta.url).pathname;
    const sdkPath = (m) => import(createRequire(import.meta.url).resolve(m, { paths: [here] }));
    const { Client } = await sdkPath('@modelcontextprotocol/sdk/client/index.js');
    const { InMemoryTransport } = await sdkPath('@modelcontextprotocol/sdk/inMemory.js');
    const { buildServer } = await import('./tools.js');
    const { buildWorkflowServer } = await import('./workflow_tools.js');
    const { WorkflowSessions } = await import('./workflow_sessions.js');
    const { JobStore } = await import('./job_store.js');
    const { TOOL_SCHEMAS } = await import('./schemas.js');
    const { SEARCH_TYPES } = E;
    const { MAX_LINES } = await import('./lyric_tools.js');
    const connect = async (server) => {
      const [c, s] = InMemoryTransport.createLinkedPair();
      const client = new Client({ name: 'array-caps', version: '0' }, { capabilities: {} });
      await Promise.all([server.connect(s), client.connect(c)]);
      return client;
    };
    const text = (r) => r.content?.[0]?.text ?? '';
    const HUGE = 20000;

    const parse = (types) => TOOL_SCHEMAS.search_catalog.safeParse({ query: 'q', types });
    assert.ok(parse([...SEARCH_TYPES]).success, 'one of each record type is accepted');
    for (const types of [[...SEARCH_TYPES, 'room'], Array(HUGE).fill('x')]) {
      const issues = parse(types).error.issues;
      assert.deepEqual(
        issues.map((i) => i.code),
        ['too_big'],
        `${types.length} items: one issue`
      );
    }

    const raw = await connect(buildServer());
    const search = (types) =>
      raw.callTool({ name: 'search_catalog', arguments: { query: 'bluegrass', types } });
    assert.ok(
      !(await search([...SEARCH_TYPES])).isError,
      `${SEARCH_TYPES.length} types are answered`
    );
    for (const types of [[...SEARCH_TYPES, 'room'], Array(HUGE).fill('x')]) {
      const r = await search(types);
      assert.ok(
        r.isError && /Too big/.test(text(r)),
        `${types.length} types are refused as too big`
      );
      assert.ok(text(r).length < 1000, `${types.length} types: ${text(r).length}-char refusal`);
    }

    // A free-text query is bounded in characters (the schema) and in words (the
    // engine): each word is one more pass over every row, on a synchronous
    // single-process server, so an unbounded query held /health for seconds.
    const { MAX_QUERY_CHARS, MAX_QUERY_TERMS } = E;
    const words = (n) => Array.from({ length: n }, (_, k) => `w${k}`).join(' ');
    for (const tool of ['search_catalog', 'search_prefaces']) {
      const ask = (query) => raw.callTool({ name: tool, arguments: { query } });
      assert.ok(
        !(await ask(words(MAX_QUERY_TERMS))).isError,
        `${tool}: ${MAX_QUERY_TERMS} words answer`
      );
      const many = await ask(words(MAX_QUERY_TERMS + 1));
      assert.ok(
        many.isError && text(many).includes(`limit is ${MAX_QUERY_TERMS}`),
        `${tool}: ${MAX_QUERY_TERMS + 1} words are refused by name: ${text(many)}`
      );
      for (const query of ['a'.repeat(MAX_QUERY_CHARS + 1), 'x '.repeat(HUGE)]) {
        const r = await ask(query);
        assert.ok(r.isError && /Too big/.test(text(r)), `${tool}: ${query.length} chars refused`);
        assert.ok(text(r).length < 1000, `${tool}: ${text(r).length}-char refusal`);
      }
    }
    // Both bounds count code points: 150 emoji are 300 UTF-16 units.
    const emoji = '\u{1F3B5}'.repeat(150);
    assert.equal(TOOL_SCHEMAS.search_catalog.safeParse({ query: emoji }).success, true);
    assert.doesNotThrow(
      () => E.searchCatalog({ query: emoji }),
      'the engine agrees with the schema'
    );
    assert.throws(
      () => E.searchCatalog({ query: words(MAX_QUERY_TERMS + 1) }),
      new RegExp(`limit is ${MAX_QUERY_TERMS}`),
      'the engine refuses past the bound for callers that skip the schema'
    );

    const sessions = new WorkflowSessions({ store: new JobStore() });
    const flow = await connect(await buildWorkflowServer({ sessions }));
    const read = (lines) =>
      flow.callTool({
        name: 'get_operation',
        arguments: { operation_id: 'a'.repeat(64), detail: 'findings', lines },
      });
    const atCap = await read(Array.from({ length: MAX_LINES }, (_, i) => i + 1));
    // Past validation, the handler answers for the unknown id.
    assert.match(text(atCap), /^SESSION_UNAVAILABLE:/, `${MAX_LINES} lines reach the handler`);
    for (const lines of [
      Array.from({ length: MAX_LINES + 1 }, (_, i) => i + 1),
      Array(HUGE).fill(-1),
      Array(HUGE).fill('x'),
    ]) {
      const r = await read(lines);
      assert.ok(
        r.isError && /Too big/.test(text(r)),
        `${lines.length} lines are refused as too big`
      );
      assert.ok(text(r).length < 1000, `${lines.length} lines: ${text(r).length}-char refusal`);
    }
    await raw.close();
    await flow.close();
  }
);

console.log(
  `SUITE COST ${((performance.now() - suiteStarted) / 1000).toFixed(3)}s ${PART || 'whole'}`
);
if (PART && passed === 0) {
  console.error(`FAIL  part ${PART} executed no checks`);
  process.exitCode = 1;
}
console.log(
  `\n${passed} checks passed${PART ? ` (part ${PART})` : ''}${process.exitCode ? ' (with failures)' : ''}`
);
