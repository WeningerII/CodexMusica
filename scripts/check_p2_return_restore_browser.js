/* global lyRefresh, LY_ACTIONS, lyDraft, LY, lyDeclarationsOf, lyAnalysis:writable, $ui, window, UI, lyLibraryStore, lyContext, chatState, readListStrict, saveWS, uiAutosave, restoreSavedWorkspace:writable, loadWS, lyLibraryImport, CMLibraryImport, lyMeta, lyLibraryCapture, indexedDB, lyLibraryActivate:writable, uiSaveLyrics */
/* #676 production-browser restore integration; train F, no provider.
 * node scripts/check_p2_return_restore_browser.js
 * CHROMIUM_EXECUTABLE_PATH, TEST_EVIDENCE, LYRIC_PYTHON and optionally
 * P2_TRANSPORT_ROOT (a disposable copy with the SAME mcp/scripts sources and
 * locked npm dependencies) configure the environment. No outcome is fabricated.
 * Reuses the real transport from lyrics_inspection_transport_fixture.mjs and
 * the browser/restore patterns in check_lyrics_page.js steps 9e/J14.
 * Exit 0: all assertions and real review; 1: assertion/setup failure;
 * 2: persistence passed but real review unavailable. JSON retains exact replies.
 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { spawnSync } = require('node:child_process');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');
const { drawnLines, wordsOf } = require('./_drawn_lines');
const root = path.resolve(__dirname, '..');
const out = process.env.TEST_EVIDENCE || '/tmp/p2-return-browser';
const transportRoot = process.env.P2_TRANSPORT_ROOT || root;
// The song is drawn from the song collection (LYRIC_DRAW_SEED picks the seed):
// lines 1 and 3 are one drawn line, the declared Return, and lines 2 and 4 are
// two other drawn lines. The edit puts in line 1's place another line of the
// collection that differs from it in exactly one word, so the Return no
// longer comes back word for word.
const DRAW = drawnLines({ n: 6000, tag: 'return-restore/lines', words: '3-5', bare: true });
const SAID = `corpus draw seed ${DRAW.seed}, tag return-restore/lines`;
const RETURN = (() => {
  const seen = new Map();
  for (const line of DRAW.lines) {
    const words = wordsOf(line);
    for (let at = 0; at < words.length; at++) {
      const key = words.map((word, i) => (i === at ? '_' : word)).join(' ');
      const kept = seen.get(key);
      if (kept === undefined) seen.set(key, line);
      // Not a pair: two lines whose one differing word differs by a capital
      // letter only, or where one line holds the other (the fault below
      // replaces the first place the kept line stands).
      else if (
        wordsOf(kept)[at].toLowerCase() !== words[at].toLowerCase() &&
        !kept.includes(line) &&
        !line.includes(kept)
      )
        return { kept, changed: line };
    }
  }
  return assert.fail(`no two drawn lines differ in exactly one word (${SAID})`);
})();
const OTHERS = DRAW.lines.filter(
  (line) => line !== RETURN.changed && !line.includes(RETURN.kept) && !RETURN.kept.includes(line)
);
// How many drawn songs the setup counts before it gives up. At the default
// seed and seeds 1 to 60, 6 or more of the 48 are under the bound.
const SONG_TRIES = 48;
const drawnSong = (n) =>
  '[SETUP — returns — 1,3 — cut v2]\n[Verse]\n' +
  [RETURN.kept, OTHERS[2 * n], RETURN.kept, OTHERS[2 * n + 1]].join('\n');
assert.ok(OTHERS.length >= 2 * SONG_TRIES, `${2 * SONG_TRIES} other drawn lines (${SAID})`);
// Song 0 stands until the setup has counted each song's share (chooseSong below).
let song = drawnSong(0);
let edited = song.replace(RETURN.kept, RETURN.changed);
const sha = (p) => crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const results = [];
const receipts = [];
let backend, browser;
let firstModelReply = false;
let modelCalls = 0;
const contexts = new WeakMap();
const recoveryReceipts = [];
const assertText = (s, text) => {
  assert.equal(
    s.text,
    text,
    'restore must preserve exact text, including one-occurrence divergence'
  );
  assert.equal(s.returns, '1,3', 'restore must preserve the explicit Return');
  assert.deepEqual(s.sung, text.split('\n').slice(2));
};
async function view(p) {
  await p.evaluate(() => {
    lyRefresh(true);
    LY_ACTIONS['ly-tab']('review');
  });
  return p.evaluate(() => ({
    text: lyDraft().value,
    sung: LY.model.sung.map((r) => r.text),
    returns: lyDeclarationsOf(LY.model).returns,
    state: lyAnalysis().state,
    badge: $ui('ly-badge').innerText,
    review: $ui('ly-panel-review').innerText,
    hasRun: !!LY.run,
    baseId: LY.run?.baseId ?? null,
    resultId: LY.run?.resultId ?? null,
    recoveredId: LY.run?.relationEvidence?.requestId ?? null,
    pending: chatState.pending,
    baseModelNull: LY.run?.baseModel === null,
    resultModelNull: LY.run?.resultModel === null,
    runTools: LY.run?.tools ?? null,
    runAssessment: LY.run?.assessment ?? null,
    relationBinding: LY.run?.relationEvidence?.binding ?? null,
    reviewEnabled: !$ui('ly-panel-review').querySelector('[data-ui="ly-run-review"]').disabled,
    runBase: LY.run?.baseModel?.text || null,
    runResult: LY.run?.resultModel?.text || null,
    storageBackend: window.storage.backend,
  }));
}
async function setText(p, text) {
  // Genuine textarea input, never a synthetic reviewed outcome.
  await p.locator('#lyrics-draft').fill(text);
  await p.evaluate(() => lyRefresh(true));
}
async function boot() {
  const ctx = await browser.newContext();
  const control = { gate: null };
  contexts.set(ctx, control);
  const posts = [],
    replies = [],
    errors = [];
  await ctx.route('**/*', async (route) => {
    const req = route.request(),
      u = new URL(req.url());
    if (u.hostname === 'mcp.codexmusica.com') {
      if (u.pathname === '/chat' && req.method() === 'POST') {
        const body = JSON.parse(req.postData());
        posts.push(body);
        if (!backend)
          return route.fulfill({
            status: 503,
            json: { error: 'Local real transport unavailable' },
          });
        const response = await backend.fetch(backend.url + '/chat', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify(body),
        });
        const text = await response.text();
        replies.push({ status: response.status, payload: JSON.parse(text) });
        return route.fulfill({
          status: response.status,
          contentType: 'application/json',
          body: text,
        });
      }
      if (u.pathname.startsWith('/chat/') && backend) {
        const gate = !u.search && u.pathname.startsWith('/chat/jobs/') && control.gate;
        if (gate) {
          gate.arrived();
          const deliver = await gate.wait;
          if (!deliver) return route.abort();
        }
        const response = await backend.fetch(backend.url + u.pathname + u.search, {
          method: req.method(),
        });
        const body = await response.text();
        if (gate) {
          const receipt = JSON.parse(body);
          assert.equal(receipt.request_id, gate.id);
          assert.equal(receipt.state, 'completed');
          gate.receipt = receipt;
          gate.body = body;
        }
        return route.fulfill({
          status: response.status,
          contentType: response.headers.get('content-type'),
          body,
        });
      }
      // Availability probe only, not a grading outcome (same as existing browser helper).
      return route.fulfill({ json: { ok: true, enabled: true } });
    }
    if (u.hostname === '127.0.0.1') {
      const f = path.resolve(root, '.' + decodeURIComponent(u.pathname));
      if (f.startsWith(root + path.sep) && fs.existsSync(f) && fs.statSync(f).isFile())
        return route.fulfill({ path: f });
      return route.fulfill({ status: 404 });
    }
    return route.abort();
  });
  const p = await ctx.newPage();
  p.setDefaultTimeout(15000);
  p.on('pageerror', (e) => errors.push(e.message));
  await p.goto('http://127.0.0.1/codex.html#lyrics');
  await ready(p);
  control.posts = posts;
  return { ctx, p, posts, replies, errors };
}
async function ready(p) {
  await p.waitForFunction(
    () =>
      typeof UI !== 'undefined' &&
      UI.ready &&
      typeof LY !== 'undefined' &&
      LY.model &&
      lyLibraryStore,
    null,
    { timeout: 60000 }
  );
}
// This classifies observed transport/UI state; it never changes either.
// Synthetic controls below test this accounting only, not product behavior.
function reviewAccounting(payload, tool, after) {
  const checkInvoked = !!tool && !tool.not_run && Number.isInteger(tool.exit_code);
  const completedCheck = checkInvoked && [0, 3].includes(tool.exit_code) && !tool.error;
  if (payload?.stopped === 'MAX_STEPS') {
    assert.equal(after.state, 'failed', 'MAX_STEPS must remain an incomplete current UI review');
    assert.equal(
      after.badge.trim(),
      'Review incomplete',
      'MAX_STEPS badge must disclose incompleteness'
    );
    assert.match(
      after.review,
      /Review incomplete/,
      'Review panel must disclose MAX_STEPS incompleteness'
    );
    return { checkInvoked, completedCheck, uiReviewComplete: false, transportIncomplete: true };
  }
  if (completedCheck) {
    assert(!payload?.stopped, 'unexpected transport stop cannot count as completed UI review');
    assert(
      ['assessed_clear', 'assessed_findings', 'input'].includes(after.state),
      'real review must answer the current version'
    );
    assert.equal(
      after.state,
      payload?.assessment?.status,
      'current UI must match actual assessment'
    );
  }
  return {
    checkInvoked,
    completedCheck,
    uiReviewComplete: completedCheck && after.state !== 'input',
    transportIncomplete: false,
  };
}
function accountingControls() {
  const tool = { exit_code: 0, not_run: false };
  const payload = {
    stopped: 'MAX_STEPS',
    assessment: { status: 'assessed_clear', certified: false },
  };
  const after = { state: 'failed', badge: 'Review incomplete', review: 'Review incomplete' };
  const got = reviewAccounting(payload, tool, after);
  assert(got.completedCheck && !got.uiReviewComplete && got.transportIncomplete);
  assert(!reviewAccounting(payload, { exit_code: 2 }, after).completedCheck);
  assert.throws(() => reviewAccounting({ ...payload, stopped: null }, tool, after), {
    code: 'ERR_ASSERTION',
  });
  assert.throws(() => reviewAccounting({ ...payload, stopped: 'OTHER_STOP' }, tool, after), {
    code: 'ERR_ASSERTION',
  });
  assert.throws(() => reviewAccounting(payload, tool, { ...after, state: 'assessed_clear' }), {
    code: 'ERR_ASSERTION',
  });
  assert.throws(() => reviewAccounting(payload, tool, { ...after, badge: 'Reviewed' }), {
    code: 'ERR_ASSERTION',
  });
  assert.throws(() => reviewAccounting(payload, tool, { ...after, review: 'Reviewed' }), {
    code: 'ERR_ASSERTION',
  });
  assert(
    reviewAccounting({ assessment: { status: 'assessed_clear' } }, tool, {
      state: 'assessed_clear',
    }).uiReviewComplete
  );
  assert(
    !reviewAccounting({ assessment: { status: 'input' } }, tool, { state: 'input' })
      .uiReviewComplete
  );
  return {
    passed: 9,
    scope: 'Synthetic accounting-only controls; not browser or harness acceptance',
  };
}
async function review(env, stage) {
  const { p, posts, replies } = env;
  const before = await view(p);
  const context = await p.evaluate(() => lyContext(LY.model));
  backend.setArgs({ lines: before.sung, ...context.declarations });
  firstModelReply = true;
  const n = posts.length;
  await p.locator('#ly-panel-review [data-ui="ly-run-review"]').click();
  await p.waitForFunction(() => !chatState.busy && !!LY.run, null, { timeout: 120000 });
  assert.equal(posts.length, n + 1, 'one real request per review');
  assert(
    !posts.slice(0, n).some((r) => r.request_id === posts[n].request_id),
    'new review must have a distinct request id'
  );
  assert.deepEqual(
    posts[n].lyric_context,
    { ...context, intent: 'review' },
    'review carries the restored document and Return'
  );
  const reply = replies.at(-1);
  const after = await view(p);
  assertText(after, before.text);
  const tool = reply?.payload?.tools?.find((t) => t.name === 'lyric_check');
  const record = { stage, before, context, request: posts[n], reply, after };
  receipts.push(record);
  // Preserve tool facts, but leave UI completion false until all assertions pass.
  // A failed assertion must not leave the stage falsely marked complete.
  Object.assign(record, {
    checkInvoked: !!tool && !tool.not_run && Number.isInteger(tool.exit_code),
    completedCheck: !!tool && [0, 3].includes(tool.exit_code) && !tool.not_run && !tool.error,
    uiReviewComplete: false,
    transportIncomplete: false,
  });
  const accounting = reviewAccounting(reply?.payload, tool, after);
  // The check's exit is its verdict: 0 when nothing stands, 3 when a flag does.
  // The restored-divergent stage has edited one line of the Return, so the
  // Return no longer comes back word for word and a flag stands there.
  if (accounting.completedCheck)
    assert.equal(
      tool.exit_code,
      stage.endsWith(':restored-divergent') ? 3 : 0,
      `this fixture completes lyric_check at exit 0, and at exit 3 once its Return diverges (song: ${song.split('\n').slice(2).join(' / ')}; ${SAID})`
    );
  if (accounting.completedCheck) {
    assert.equal(
      tool.coverage?.obligations?.find((o) => o.id === 'return:1:3')?.status,
      'answered'
    );
  }
  assert.equal(
    after.runBase,
    before.text,
    'review remains bound to the submitted current document'
  );
  Object.assign(record, accounting);
  return record;
}
async function saveSession(p) {
  return p.evaluate(async () => {
    const before = new Set((await readListStrict()).map((r) => r.key));
    await saveWS('P2 browser restore');
    const added = (await readListStrict()).filter((r) => !before.has(r.key));
    if (added.length !== 1) throw Error('saveWS did not persist one new session');
    const record = JSON.parse((await window.storage.get(added[0].key)).value);
    return { key: added[0].key, record };
  });
}
async function cleanupResources(resources, failures) {
  for (const [name, resource] of resources) {
    if (!resource) continue;
    try {
      await resource.close();
    } catch (error) {
      failures.push({ name: name + ' cleanup', pass: false, error: error?.stack || String(error) });
    }
  }
}
async function waitForRecoveryRequest(arrived, p) {
  let timer;
  try {
    await Promise.race([
      arrived,
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error('Recovery GET was not dispatched')), 15000);
      }),
    ]);
  } catch (error) {
    const state = await p.evaluate(() => ({ busy: chatState.busy, pending: chatState.pending }));
    throw new Error(error.message + ': ' + JSON.stringify(state));
  } finally {
    clearTimeout(timer);
  }
}
async function restoreSession(p, key, noOp = false) {
  const sentinel = '[Verse]\nDifferent autosaved document';
  await setText(p, sentinel);
  await p.evaluate(() => uiAutosave());
  const control = contexts.get(p.context());
  const id = control.posts.at(-1)?.request_id;
  let gate, arrived;
  const calls = modelCalls;
  const postCount = backend?.requests?.filter((r) => r.method === 'POST').length;
  const stored = id ? JSON.stringify(backend.store.get(id)) : null;
  if (id) {
    gate = { id };
    arrived = new Promise((resolve) => {
      gate.arrived = resolve;
    });
    gate.wait = new Promise((resolve) => {
      gate.release = resolve;
    });
    control.gate = gate;
  }
  try {
    await p.reload();
    await ready(p);
    if (gate) {
      await waitForRecoveryRequest(arrived, p);
      // Withhold the actual receipt once: no fabricated status/body or pending reset.
      gate.release(false);
      await p.waitForFunction(() => !chatState.busy && !!chatState.pending);
      const withheld = await view(p);
      assert(!withheld.reviewEnabled);
      assert.match(withheld.review, /Outcome unknown/);
      assert.equal(withheld.pending.request_id, id);
      arrived = new Promise((resolve) => {
        gate.arrived = resolve;
      });
      gate.wait = new Promise((resolve) => {
        gate.release = resolve;
      });
      await p.locator('[data-ui="ly-retrieve"]').first().click();
      await waitForRecoveryRequest(arrived, p);
      gate.release(true);
      await p.waitForFunction(() => !chatState.busy && !chatState.pending && !!LY.run);
      const recovered = await view(p);
      assert.equal(recovered.recoveredId, id);
      assert.equal(recovered.baseId, null);
      assert.equal(recovered.resultId, null);
      assert.equal(recovered.state, 'none');
      assert.equal(recovered.baseModelNull, true);
      assert.equal(recovered.resultModelNull, true);
      assert.equal(recovered.runBase, null);
      assert.equal(recovered.runResult, null);
      assert.equal(recovered.relationBinding, null);
      assert.deepEqual(recovered.runTools, gate.receipt.response.body.tools);
      assert.deepEqual(recovered.runAssessment, gate.receipt.response.body.assessment);
      assert(recovered.reviewEnabled);
      assert.equal(modelCalls, calls, 'recovery must not call the model');
      assert.equal(backend.requests.filter((r) => r.method === 'POST').length, postCount);
      assert.equal(
        JSON.stringify(backend.store.get(id)),
        stored,
        'recovery must not advance tools or rewrite the receipt'
      );
      assert.deepEqual(gate.receipt.response.body.tools, JSON.parse(stored).response.body.tools);
      recoveryReceipts.push({
        id,
        withheld,
        recovered,
        receipt: gate.receipt,
        body: gate.body,
        modelCalls: modelCalls - calls,
        newPosts: 0,
      });
      control.gate = null;
    }
    assert.equal(
      await p.locator('#lyrics-draft').inputValue(),
      sentinel,
      'reload must start from a distinct autosave, not the restore target'
    );
    await p.evaluate(
      async ({ key, noOp }) => {
        const original = restoreSavedWorkspace;
        try {
          if (noOp) restoreSavedWorkspace = async () => {};
          await loadWS(key);
          lyRefresh(true);
        } finally {
          restoreSavedWorkspace = original;
        }
      },
      { key, noOp }
    );
  } finally {
    if (gate) gate.release(false);
    control.gate = null;
  }
}
async function importLibrary(p, text) {
  return p.evaluate(async (text) => {
    const meta = {
      version: 1,
      libraryOrigin: {
        version: 1,
        handoffId: 'handoff:' + crypto.randomUUID(),
        digest: '0'.repeat(64),
        title: 'P2 browser fixture',
        language: 'eng',
        scope: 'whole',
        provenance: {
          snapshotId: 'p2',
          unitId: 'p2',
          workId: 'p2',
          editionId: 'p2',
          revisionId: 'p2',
        },
        lineage: [],
        declarations: [],
      },
    };
    await lyLibraryImport(await CMLibraryImport.makeWorkingCopyEnvelope(text, meta));
    return lyMeta().draftId;
  }, text);
}
async function saveLibrary(p, id) {
  return p.evaluate(async (id) => {
    await lyLibraryStore.saveDraft(lyLibraryCapture());
    // Read via a separate real IndexedDB connection, not the page's cached record.
    const db = await new Promise((resolve, reject) => {
      const req = indexedDB.open('codex-musica-library-drafts', 1);
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    try {
      return await new Promise((resolve, reject) => {
        const tx = db.transaction('drafts', 'readonly');
        const req = tx.objectStore('drafts').get(id);
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => reject(req.error);
      });
    } finally {
      db.close();
    }
  }, id);
}
async function restoreLibrary(p, id) {
  await importLibrary(p, '[Verse]\nA different draft');
  await p.reload();
  await ready(p);
  await p.evaluate(async (id) => {
    await LY_ACTIONS['ly-library-restore'](id);
    lyRefresh(true);
  }, id);
}
// The stages below assert the check's exit: 0 on the song as drawn, 3 once its
// Return diverges. A drawn song can carry a flag of its own: lyric_check flags
// a song of this length when more than about 0.52 of its words are function
// words. So the setup counts that share for each drawn song, with the
// harness's own tagger and tag list (quality/features.py), and this run uses
// the first song whose share is under SHARE_BOUND. The check's verdict is not
// asked here: a song under the bound that the check still flags fails the
// stage that asserts exit 0, which names the song. When the count cannot be
// made here, song 0 stands unscreened, so the exit-2 outcome (persistence
// passed, real review unavailable) stays reachable.
const SHARE_BOUND = 0.45;
function chooseSong() {
  const py = `
import sys, json
sys.path.insert(0, sys.argv[1])
from quality import features as F
qf = F.QualityFeatures(features=("function_word_ratio",))
print(json.dumps([qf.extract(lines, features=("function_word_ratio",))["function_word_ratio"]
                  for lines in json.load(sys.stdin)]))`;
  const songs = Array.from({ length: SONG_TRIES }, (_, n) => drawnSong(n).split('\n').slice(2));
  const counted = spawnSync('python3', ['-c', py, path.join(transportRoot, 'lyric-harness')], {
    input: JSON.stringify(songs),
    encoding: 'utf8',
  });
  const record = { seed: DRAW.seed, tag: 'return-restore/lines', ...RETURN, bound: SHARE_BOUND };
  if (counted.status !== 0)
    return { ...record, song: 0, unscreened: `the share was not counted: ${counted.stderr}` };
  const shares = JSON.parse(counted.stdout).map((share) => Number(share.toFixed(3)));
  const n = shares.findIndex((share) => share < SHARE_BOUND);
  return {
    ...record,
    shares: shares.slice(0, n === -1 ? SONG_TRIES : n + 1),
    song: n === -1 ? null : n,
  };
}
async function expectKilled(label, action) {
  try {
    await action();
  } catch (e) {
    if (e.code !== 'ERR_ASSERTION') throw e;
    results.push({ name: label, mutationKilled: true, assertion: e.message });
    return;
  }
  throw Error('Mutation survived: ' + label);
}
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const accountingRegression = accountingControls();
  const provenance = {
    node: process.version,
    root,
    transportRoot,
    files: Object.fromEntries(
      [
        'scripts/check_p2_return_restore_browser.js',
        'codex.html',
        'src/app.js',
        'src/pages/lyrics.js',
        'src/library-import.js',
        'scripts/lyrics_inspection_transport_fixture.mjs',
        'mcp/package-lock.json',
      ].map((p) => [p, sha(path.join(root, p))])
    ),
  };
  const assets = spawnSync(
    process.env.LYRIC_PYTHON || 'python3',
    [
      '-B',
      '-c',
      'import sys,json; sys.path.insert(0,"lyric-harness"); import nltk; from quality.release_assets import verify_asset; result={"python":sys.version,"nltk":nltk.__version__,"assets":{}}\nfor name in ["cmudict","tagger_eng"]:\n try: verify_asset(name); result["assets"][name]="verified"\n except Exception as e: result["assets"][name]=str(e)\nprint(json.dumps(result))',
    ],
    { cwd: root, encoding: 'utf8', timeout: 30000 }
  );
  provenance.assetCheck = { status: assets.status, stdout: assets.stdout, stderr: assets.stderr };
  try {
    // Refuse a different helper or MCP source behind an isolated dependency install.
    for (const dir of ['mcp', 'scripts']) {
      for (const file of fs.readdirSync(path.join(root, dir))) {
        if (!/\.(?:js|mjs|json)$/.test(file) || file === path.basename(__filename)) continue;
        const a = path.join(root, dir, file),
          b = path.join(transportRoot, dir, file);
        if (fs.statSync(a).isFile())
          assert.equal(sha(b), sha(a), 'isolated source differs: ' + dir + '/' + file);
      }
    }
    assert.equal(
      sha(path.join(transportRoot, 'mcp/worker.py')),
      sha(path.join(root, 'mcp/worker.py')),
      'isolated Python worker differs'
    );
    assert.equal(
      fs.realpathSync(path.join(transportRoot, 'lyric-harness')),
      fs.realpathSync(path.join(root, 'lyric-harness')),
      'isolated transport must execute this exact harness tree'
    );
    provenance.pythonWorkerSha256 = sha(path.join(root, 'mcp/worker.py'));
    provenance.harnessRealpath = fs.realpathSync(path.join(root, 'lyric-harness'));
    const mod = await import(
      pathToFileURL(path.join(transportRoot, 'scripts/lyrics_inspection_transport_fixture.mjs'))
    );
    backend = await mod.createOfflineChat({ jobs: true });
    assert(
      backend.store && Array.isArray(backend.requests),
      'requires the reviewed jobs fixture (#808)'
    );
    // The existing helper chooses one tool in a single model hop. A review
    // requires recover THEN check (gemini_agent.js reviewContext guard).
    // Extend only that already-stubbed model selection, in-order within the
    // same hop; the real server supplies both tools' authoritative arguments
    // from the bound page context and consumes the actual recovery result.
    // Never alter a tool result, HTTP reply, request binding or assessment.
    const selectModelTools = globalThis.fetch;
    globalThis.fetch = async (...args) => {
      modelCalls++;
      const rewrite = firstModelReply;
      firstModelReply = false;
      const response = await selectModelTools(...args);
      if (!rewrite) return response;
      return {
        ...response,
        json: async () => {
          const selected = await response.json();
          selected.candidates[0].content.parts = [
            { functionCall: { name: 'lyric_recover', args: {} } },
            { functionCall: { name: 'lyric_check', args: {} } },
          ];
          return selected;
        },
      };
    };
    provenance.transport =
      'Existing offline helper; only the first model reply of each review expanded to ordered lyric_recover then lyric_check; later model hops and real tool/HTTP replies unchanged';
  } catch (e) {
    provenance.transportBlocker = e.stack;
  }
  try {
    provenance.song = chooseSong();
  } catch (e) {
    provenance.song = { seed: DRAW.seed, song: 0, unscreened: e.stack };
  }
  // Each song passed over is printed here, where the choice is made, as well
  // as kept in the evidence file.
  (provenance.song.shares || []).forEach((share, n) => {
    if (n !== provenance.song.song)
      console.log(
        `passed over drawn song ${n}: function-word share ${share}, bound ${SHARE_BOUND} (${SAID})`
      );
  });
  if (provenance.song.unscreened)
    console.log(`song 0 stands unscreened (${SAID}): ${provenance.song.unscreened}`);
  try {
    assert.notEqual(
      provenance.song.song,
      null,
      `each of the first ${SONG_TRIES} drawn songs has a function-word share of ${SHARE_BOUND} or more (${SAID})`
    );
    song = drawnSong(provenance.song.song);
    edited = song.replace(RETURN.kept, RETURN.changed);
    browser = await chromium.launch({
      headless: true,
      executablePath: process.env.CHROMIUM_EXECUTABLE_PATH || '/usr/bin/chromium',
      args: ['--no-sandbox', '--disable-dev-shm-usage'],
    });
    provenance.chromium = browser.version();
    for (const { kind, attemptReview } of [
      { kind: 'session', attemptReview: false },
      { kind: 'library', attemptReview: false },
      { kind: 'session', attemptReview: true },
      { kind: 'library', attemptReview: true },
    ]) {
      const label = kind + (attemptReview ? ' after real review attempt' : ' without prior review');
      const env = await boot();
      const { p } = env;
      try {
        let id;
        if (kind === 'library') id = await importLibrary(p, song);
        else await setText(p, song);
        assertText(await view(p), song);
        let initialReview;
        if (attemptReview && backend) initialReview = await review(env, kind + ':original');
        const original = kind === 'session' ? await saveSession(p) : await saveLibrary(p, id);
        assert(original, 'actual storage record exists');
        if (kind === 'session') {
          assert.equal(
            original.record.pageReview,
            undefined,
            'saved sessions do not store page review'
          );
          await restoreSession(p, original.key);
        } else await restoreLibrary(p, id);
        const pristine = await view(p);
        assertText(pristine, song);
        if (kind === 'session') {
          assert.equal(pristine.hasRun, attemptReview);
          assert.equal(pristine.baseId, null);
          assert.equal(pristine.resultId, null);
          assert.match(pristine.review, /Not reviewed/);
        } else if (initialReview) {
          assert.equal(pristine.hasRun, true, 'Library restores the genuine prior run');
          assert.equal(pristine.state, initialReview.after.state);
        }
        // For session, obtain a new genuine run before editing; the saved copy itself has none.
        if (attemptReview && kind === 'session' && backend && pristine.reviewEnabled)
          await review(env, 'session:restored-original');
        await setText(p, edited);
        const beforeRestore = await view(p);
        assertText(beforeRestore, edited);
        if (beforeRestore.hasRun) assert.match(beforeRestore.review, /Edited since review/);
        const saved = kind === 'session' ? await saveSession(p) : await saveLibrary(p, id);
        if (kind === 'session') await restoreSession(p, saved.key);
        else await restoreLibrary(p, id);
        const restored = await view(p);
        assertText(restored, edited);
        assert(
          restored.reviewEnabled,
          'restored document offers review or explicitly names pending recovery'
        );
        if (kind === 'session') {
          assert.equal(restored.hasRun, attemptReview);
          assert.equal(restored.baseId, null);
          assert.equal(restored.resultId, null);
          assert.equal(restored.pending, null);
          assert(restored.reviewEnabled);
          assert.match(restored.review, /Not reviewed/);
        } else if (initialReview) {
          assert.equal(restored.hasRun, true);
          assert.match(restored.review, /Edited since review/);
        }
        if (!attemptReview) {
          assert.equal(restored.hasRun, false);
          assert.match(restored.review, /Not reviewed/);
          assert(restored.reviewEnabled, 'unreviewed restored draft offers Run review');
        }
        results.push({
          name: label + ' actual persistence',
          pass: true,
          pristine,
          beforeRestore,
          restored,
        });
        // Fault-inject the real restore boundary, then run the same oracle.
        // Stored input remains valid: these controls model broken restore code.
        for (const fault of ['lost Return declaration', 'silent resynchronization']) {
          await p.evaluate(
            async ({ kind, key, id, fault, kept, changed }) => {
              const original = kind === 'session' ? restoreSavedWorkspace : lyLibraryActivate;
              const corrupt = async (...args) => {
                await original(...args);
                const d = lyDraft();
                d.value =
                  fault === 'lost Return declaration'
                    ? d.value.replace(/\[SETUP[^\n]+\n/, '')
                    : d.value.replace(kept, changed);
                uiSaveLyrics();
                lyRefresh(true);
              };
              try {
                if (kind === 'session') {
                  restoreSavedWorkspace = corrupt;
                  await loadWS(key);
                } else {
                  lyLibraryActivate = corrupt;
                  await LY_ACTIONS['ly-library-restore'](id);
                }
              } finally {
                if (kind === 'session') restoreSavedWorkspace = original;
                else lyLibraryActivate = original;
              }
            },
            { kind, key: saved.key, id, fault, ...RETURN }
          );
          await expectKilled(label + ' ' + fault, async () => assertText(await view(p), edited));
          await setText(p, edited);
          if (kind === 'library') await saveLibrary(p, id);
        }
        if (kind === 'library' && initialReview) {
          await p.evaluate(() => {
            window.p2OriginalAnalysis = lyAnalysis;
            lyAnalysis = () => ({
              state: 'assessed_clear',
              label: 'Reviewed for this version',
              tone: 'info',
            });
            lyRefresh(true);
          });
          await expectKilled('Library stale state hidden', async () =>
            assert.match((await view(p)).review, /Edited since review/)
          );
          await p.evaluate(() => {
            lyAnalysis = window.p2OriginalAnalysis;
            delete window.p2OriginalAnalysis;
            lyRefresh(true);
          });
          await p.evaluate(async (id) => {
            window.p2Activate = lyLibraryActivate;
            lyLibraryActivate = async (...args) => {
              await window.p2Activate(...args);
              LY.run = null;
            };
            try {
              await LY_ACTIONS['ly-library-restore'](id);
            } finally {
              lyLibraryActivate = window.p2Activate;
              delete window.p2Activate;
            }
            lyRefresh(true);
          }, id);
          await expectKilled('Library dropped saved review history', async () =>
            assert.equal((await view(p)).hasRun, true)
          );
          await p.evaluate(async (id) => {
            await LY_ACTIONS['ly-library-restore'](id);
            lyRefresh(true);
          }, id);
        }
        if (kind === 'session') {
          await restoreSession(p, saved.key, true);
          await expectKilled(label + ' no-op saved-session restore', async () =>
            assertText(await view(p), edited)
          );
          await restoreSession(p, saved.key);
          assertText(await view(p), edited);
        }
        if (attemptReview && backend && restored.reviewEnabled)
          await review(env, kind + ':restored-divergent');
        assert.deepEqual(env.errors, [], 'no browser exceptions');
      } finally {
        await cleanupResources([['context', env.ctx]], results);
      }
    }
  } catch (e) {
    results.push({ name: 'integration', pass: false, error: e.stack });
  } finally {
    await cleanupResources(
      [
        ['browser', browser],
        ['backend', backend],
      ],
      results
    );
    const failed = results.some((r) => r.pass === false);
    const requiredStages = [
      'session:original',
      'session:restored-original',
      'session:restored-divergent',
      'library:original',
      'library:restored-divergent',
    ];
    const reviewStages = requiredStages.map((stage) => ({
      stage,
      complete: receipts.some((r) => r.stage === stage && r.uiReviewComplete),
      toolCheckComplete: receipts.some((r) => r.stage === stage && r.completedCheck),
      transportIncomplete: receipts.some((r) => r.stage === stage && r.transportIncomplete),
      attempted: receipts.some((r) => r.stage === stage),
    }));
    const reviewComplete = reviewStages.every((r) => r.complete);
    const report = {
      provenance,
      results,
      receipts,
      reviewStages,
      reviewComplete,
      accountingRegression,
      recoveryReceipts,
      exitCode: failed ? 1 : reviewComplete ? 0 : 2,
    };
    fs.writeFileSync(path.join(out, 'results.json'), JSON.stringify(report, null, 2) + '\n');
    for (const r of results)
      console.log(
        r.name,
        r.pass === false ? r.error : r.mutationKilled ? 'MUTATION KILLED' : 'PASS'
      );
    console.log(
      'Real review complete:',
      reviewComplete,
      'Evidence:',
      path.join(out, 'results.json')
    );
    process.exitCode = report.exitCode;
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
