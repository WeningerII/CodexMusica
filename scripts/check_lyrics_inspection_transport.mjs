/* global app, UI, LY, lyDraft, uiSaveLyrics, pushHistory, lyRefresh, LY_ACTIONS, chatState, lyRelationEvidenceView, lyIdentity, LY_TOKEN_SCHEME */
// Ordinary page Run review -> local HTTP/chat -> authenticated MCP/Python -> lyReceive.
// Only model tool choice is stubbed. Positive replies are forwarded unchanged.
// One labelled negative corrupts an authenticated projection to verify rejection.
// Run review is review-only (#636): the agent builds lyric_recover and
// lyric_check from the signed page context and never rewrites the draft. The
// cases that once sent the model different declarations or lines now assert
// that those model arguments are discarded (the evidence still binds as
// current); mismatch rejection itself is pinned by
// mcp/test_lyrics_evidence_binding.mjs and scripts/test_lyrics_evidence.js.
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { createOfflineChat } from './lyrics_inspection_transport_fixture.mjs';
import { drawBatch, dictionaryReadings } from '../mcp/corpus_lines.mjs';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const root = path.resolve(process.env.TEST_ROOT || '.');
const html = process.env.TEST_HTML || path.join(root, 'codex.html');
const out = process.env.TEST_EVIDENCE || '/tmp/lyrics-inspection-transport';
fs.mkdirSync(out, { recursive: true });
// The words are drawn by seed from the song collection (the owner's rule,
// 1 Dec 2026: no typed writing in tests): a pair of last words of sung lines
// that rhyme on the dictionary, which the real check holds to group 1,2, and
// one more word for the middle of a line. A word is passed over unless it is
// letters only, at least 2 letters, holds no other word taken, sits in none,
// and sits in none of the fixed text the cases write around it, so a search
// for it finds only the places a case put it. A word is also passed over when
// the dictionary's first row for it marks no vowel stressed: the draw pairs
// such a word on its last vowel, and a rhyme is counted from a stressed one.
// Each pair passed over is printed.
const DRAWN = drawBatch({
  rhyme: {
    n: 24,
    tag: 'inspection-transport/rhyme',
    wordPairs: 'rhyme',
    spread: true,
    unlikeSpelling: true,
  },
});
const SAID = `corpus draw seed ${DRAWN.rhyme.seed}, tag inspection-transport/rhyme`;
// Section labels READ FROM THE PROGRAM: the page's section table
// (LY_SECTION_NAMES in src/pages/lyrics.js), its first two names in table
// order, upper-cased as the page's Add section writes a header
// ('ly-add-section' -> lyInsertSection(name.toUpperCase()) -> "[NAME]").
const [SEC1, SEC2] = (() => {
  const src = fs.readFileSync(path.join(root, 'src/pages/lyrics.js'), 'utf8');
  const table = /const LY_SECTION_NAMES = \[([^\]]*)\]/.exec(src);
  if (!table) throw new Error('PREMISE: src/pages/lyrics.js holds LY_SECTION_NAMES');
  const names = [...table[1].matchAll(/'([^']*)'/g)].map((m) => m[1].toUpperCase());
  if (names.length < 2) throw new Error('PREMISE: the section table names two sections');
  return names;
})();
const FIXED = `SETUP rhyme groups head ${SEC1} ${SEC2}`;
const READINGS = dictionaryReadings(DRAWN.rhyme.word_pairs.flat());
const WORDS = [];
for (const pair of DRAWN.rhyme.word_pairs) {
  const fits = (w, taken) =>
    /^[a-z]{2,}$/.test(w) &&
    /[12]/.test(READINGS.get(w)[0]) &&
    !FIXED.toLowerCase().includes(w) &&
    !taken.some((x) => x.includes(w) || w.includes(x));
  const taken = [...WORDS];
  if (!fits(pair[0], taken) || !fits(pair[1], [...taken, pair[0]])) {
    console.log(`passed over the drawn pair ${JSON.stringify(pair)} (${SAID})`);
    continue;
  }
  WORDS.push(...pair);
  if (WORDS.length === 4) break;
}
assert.equal(WORDS.length, 4, `four usable drawn words (${SAID})`);
// A and B rhyme; C is the other word a line holds.
const [A, B, C] = WORDS;
const A_PHONES = READINGS.get(A)[0].split(' ');
console.log(`drawn words ${JSON.stringify([A, B, C])} (${SAID})`);
const backend = await createOfflineChat();
const browser = await chromium.launch({
  headless: true,
  executablePath: process.env.CHROMIUM_PATH,
  args: ['--no-sandbox', '--disable-dev-shm-usage'],
});
const cases = [
  {
    name: 'headerless',
    text: `[SETUP — rhyme groups — 1,2]\n${A}\n${B}`,
    args: { lines: [A, B], groups: '1,2' },
    current: true,
  },
  {
    name: 'ordinary-sections',
    text: `[SETUP — rhyme groups — 1,2]\n[${SEC1}]\n${A}\n[${SEC2}]\n${B}`,
    args: { lines: [A, B], groups: '1,2' },
    current: true,
  },
  {
    name: 'sections-whitespace-repeated-utf16',
    text: `[SETUP — rhyme groups — 1,2]\n[${SEC1} 😀]\n\n \t${A} ${C} ${A}  \n\n[${SEC2}]\n  ${B}\t `,
    args: { lines: [`${A} ${C} ${A}`, B], groups: '1,2' },
    current: true,
  },
  {
    name: 'sections-blanks-repeated-utf16-go',
    text: `[SETUP — rhyme groups — 1,2]\n[${SEC1} 😀]\n\n${A} ${C} ${A}\n\n[${SEC2}]\n${B}`,
    args: { lines: [`${A} ${C} ${A}`, B], groups: '1,2' },
    current: true,
    exactGo: true,
  },
  {
    name: 'tampered-projection',
    text: `[SETUP — rhyme groups — 1,2]\n[${SEC1}]\n${A}\n[${SEC2}]\n${B}`,
    args: { lines: [A, B], groups: '1,2' },
    current: false,
    tamper: true,
  },
  {
    name: 'changed-groups',
    text: `[SETUP — rhyme groups — 1,2]\n${A}\n${B}`,
    args: { lines: [A, B], groups: '1.head,2' },
    current: true,
    modelArgsIgnored: true,
  },
  {
    name: 'changed-readings',
    text: `[SETUP — rhyme groups — 1,2]\n${A}\n${B}`,
    args: {
      lines: [A, B],
      groups: '1,2',
      pronunciations: [
        {
          line: A,
          token: 1,
          word: A,
          phones: A_PHONES,
          basis: 'declared',
          source: 'offline differing declaration',
        },
      ],
    },
    current: true,
    modelArgsIgnored: true,
  },
  {
    name: 'unsupported-text-transformation',
    text: `[SETUP — rhyme groups — 1,2]\n${A}\n${B}`,
    args: { lines: [C, B], groups: '1,2' },
    current: true,
    modelArgsIgnored: true,
  },
];
// What each case's name promises, held as a PREMISE on its own input (the
// drawn words set inside the case's text), checked before anything runs.
const rowsOf = (text) => text.split('\n');
const sung = (row) => row.trim() && !/^\[.*\]$/.test(row.trim());
const PROMISES = {
  headerless: (c) => !rowsOf(c.text).some((r) => /^\[(?!SETUP)/.test(r)),
  sections: (c) => rowsOf(c.text).some((r) => /^\[(?!SETUP).*\]$/.test(r)),
  blanks: (c) => rowsOf(c.text).slice(1, -1).includes(''),
  whitespace: (c) => rowsOf(c.text).some((r) => sung(r) && r !== r.trim()),
  repeated: (c) =>
    rowsOf(c.text).some((r) => {
      const w = r.trim().split(/\s+/);
      return sung(r) && w.some((x, i) => w.indexOf(x) !== i);
    }),
  utf16: (c) => /[\uD800-\uDBFF][\uDC00-\uDFFF]/.test(c.text),
  tampered: (c) => c.tamper === true,
  groups: (c) => c.args.groups !== '1,2' && c.text.includes('rhyme groups — 1,2'),
  readings: (c) => Array.isArray(c.args.pronunciations) && c.args.pronunciations.length > 0,
  transformation: (c) =>
    JSON.stringify(c.args.lines) !==
    JSON.stringify(
      rowsOf(c.text)
        .filter(sung)
        .map((r) => r.trim())
    ),
};
const results = [];
try {
  // Inside the try, so a failed premise still closes the browser and backend.
  for (const c of cases)
    for (const [word, holds] of Object.entries(PROMISES))
      if (c.name.split('-').includes(word) && !holds(c))
        throw new Error(`PREMISE: case ${c.name} promises ${word} (${SAID})`);
  for (const scenario of cases.filter(
    (c) => !process.env.TEST_CASE || c.name === process.env.TEST_CASE
  )) {
    backend.setArgs(scenario.args);
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const posts = [],
      replies = [],
      pageErrors = [];
    await context.route('**/*', async (route) => {
      const request = route.request(),
        url = new URL(request.url());
      if (url.hostname === 'mcp.codexmusica.com') {
        if (url.pathname === '/chat' && request.method() === 'POST') {
          const body = request.postData();
          posts.push(JSON.parse(body));
          const response = await backend.fetch(backend.url + '/chat', {
            method: 'POST',
            headers: { 'content-type': 'application/json' },
            body,
          });
          const responseText = await response.text();
          const payload = JSON.parse(responseText);
          replies.push(payload);
          let delivered = responseText;
          if (scenario.tamper) {
            const changed = structuredClone(payload);
            const evidence = changed.tools.find(
              (t) => t.schema_instance_evidence
            )?.schema_instance_evidence;
            assert(
              evidence?.request_binding?.source_projection,
              'tamper starts with authenticated projection'
            );
            evidence.request_binding.source_projection.rows.find((r) => r.kind === 'sung')
              .text_start++;
            delivered = JSON.stringify(changed);
          }
          return route.fulfill({
            status: response.status,
            contentType: 'application/json',
            body: delivered,
          });
        }
        return route.fulfill({ json: { ok: true, enabled: true } });
      }
      if (url.hostname === '127.0.0.1') {
        const file =
          url.pathname === '/codex.html'
            ? html
            : path.resolve(root, '.' + decodeURIComponent(url.pathname));
        if (
          (file === html || file.startsWith(root + path.sep)) &&
          fs.existsSync(file) &&
          fs.statSync(file).isFile()
        )
          return route.fulfill({ path: file });
        return route.fulfill({ status: 404 });
      }
      return route.abort();
    });
    const page = await context.newPage();
    page.on('pageerror', (e) => pageErrors.push(e.message));
    const record = { name: scenario.name };
    try {
      await page.goto('http://127.0.0.1/codex.html#lyrics');
      await page.waitForFunction(() => typeof UI !== 'undefined' && UI.ready && LY.model);
      await page.evaluate((text) => {
        lyDraft().value = text;
        uiSaveLyrics();
        pushHistory();
        lyRefresh(true);
        LY_ACTIONS['ly-tab']('review');
      }, scenario.text);
      record.beforeClick = await page.evaluate(() => ({
        text: LY.model.text,
        draft: lyDraft().value,
        appLyrics: app.lyrics,
        semanticId: lyIdentity(LY.model),
      }));
      await page.locator('#ly-panel-review [data-ui="ly-run-review"]').click();
      await page.waitForFunction(() => !chatState.busy && !!LY.run, null, { timeout: 120000 });
      assert.equal(posts.length, 1, 'ordinary button makes exactly one page request');
      assert.equal(replies.length, 1, 'actual local HTTP response delivered');
      const state = await page.evaluate(
        ([first, second]) => {
          const saved = LY.run.relationEvidence;
          const view = lyRelationEvidenceView(saved?.evidence, {
            requestId: saved?.requestId,
            binding: saved?.binding,
            document: {
              semanticId: lyIdentity(LY.model),
              text: LY.model.text,
              readerScheme: LY_TOKEN_SCHEME,
              voices: LY.model.voices,
            },
          });
          // A pair that joins the two drawn words: one side has a part inside
          // the last copy of the first word, the other inside the second word.
          const text = LY.model.text;
          const span = (word) => [text.lastIndexOf(word), text.lastIndexOf(word) + word.length];
          const inside = (o, [from, to]) =>
            (view.occurrences[o]?.parts || []).some((part) => part.start >= from && part.end <= to);
          const [one, two] = [span(first), span(second)];
          const joins = (p) =>
            (inside(p.a, one) && inside(p.b, two)) || (inside(p.a, two) && inside(p.b, one));
          return {
            evidence: !!saved?.evidence,
            requestBinding: !!saved?.evidence?.request_binding,
            binding: !!saved?.binding,
            freshness: view.freshness,
            canGo: view.pairs.some((p) => p.canGo),
            canGoAcross: view.pairs.some((p) => p.canGo && joins(p)),
            submittedContext: UI.lyricRequest?.submittedContext,
            run: LY.run.id,
            currentText: LY.model.text,
            currentId: lyIdentity(LY.model),
            requestText: UI.lyricRequest?.text,
            draftText: lyDraft().value,
            savedBinding: saved?.binding,
          };
        },
        [A, B]
      );
      Object.assign(record, state);
      assert.deepEqual(
        state.submittedContext,
        posts[0].lyric_context,
        'page preserved exact submitted context'
      );
      assert(state.evidence, 'authenticated real producer evidence reached lyReceive');
      // A review never rewrites the draft (#636).
      assert.equal(state.draftText, record.beforeClick.draft, 'review leaves the draft unchanged');
      if (scenario.modelArgsIgnored) {
        // The model asked for other declarations or lines; the agent ran the
        // real check from the page context instead (not refused, not skipped).
        const tools = replies[0].tools || [];
        assert.deepEqual(
          tools.map((t) => [t.name, !!t.isError]),
          [
            ['lyric_recover', false],
            ['lyric_check', false],
          ],
          'recover then the real check ran'
        );
      }
      if (scenario.current) {
        assert.equal(state.freshness, 'current', SAID);
        assert(state.binding, SAID);
        assert(state.canGo, `a pair can be gone to (${SAID})`);
        // Not any pair: the evidence for a one-word line of two syllables or
        // more can hold a figure of its own, which joins no two lines.
        assert(state.canGoAcross, `a pair joining ${A} and ${B} can be gone to (${SAID})`);
      } else {
        assert.equal(state.binding, false);
        assert.equal(state.canGo, false);
        assert.equal(state.canGoAcross, false);
        assert.notEqual(state.freshness, 'current');
      }
      if (scenario.exactGo) {
        const target = await page.evaluate(
          ([word, other]) => {
            const saved = LY.run.relationEvidence;
            const view = lyRelationEvidenceView(saved.evidence, {
              requestId: saved.requestId,
              binding: saved.binding,
              document: {
                semanticId: lyIdentity(LY.model),
                text: LY.model.text,
                readerScheme: LY_TOKEN_SCHEME,
                voices: LY.model.voices,
              },
            });
            const text = LY.model.text;
            const start = text.lastIndexOf(word);
            const from = text.lastIndexOf(other),
              to = from + other.length;
            const inOther = (o) =>
              (view.occurrences[o]?.parts || []).some((p) => p.start >= from && p.end <= to);
            // Only a pair whose other side is the second drawn word.
            for (const pair of view.pairs.filter((p) => p.canGo))
              for (const side of ['a', 'b']) {
                if (!inOther(pair[side === 'a' ? 'b' : 'a'])) continue;
                const part = view.occurrences[pair[side]].parts.findIndex(
                  (p) => p.start === start && p.end === start + word.length
                );
                if (part >= 0)
                  return { pair: pair.id, side, part, start, end: start + word.length };
              }
            return null;
          },
          [A, B]
        );
        assert(
          target,
          `genuine report places the second ${A} at independently calculated UTF-16 offsets (${SAID})`
        );
        await page.evaluate((start) => {
          const draft = lyDraft();
          draft.focus();
          draft.setSelectionRange(start, start);
          draft.dispatchEvent(new Event('select', { bubbles: true }));
        }, target.start);
        await page.locator('[data-ui="ly-relations"]:visible').first().click();
        const all = page.locator('[data-ui="ly-relation-source"][data-id=""]:visible');
        if (await all.count()) await all.click();
        const expand = page.locator('[data-ui="ly-relation-expand"]:visible');
        if (await expand.count()) await expand.click();
        await page
          .locator(
            `[data-ui="ly-relation-go"][data-pair="${target.pair}"][data-side="${target.side}"][data-part="${target.part}"]:visible`
          )
          .click();
        const landed = await page.evaluate(() => {
          const d = lyDraft();
          return {
            start: d.selectionStart,
            end: d.selectionEnd,
            text: d.value.slice(d.selectionStart, d.selectionEnd),
          };
        });
        assert.deepEqual(landed, { start: target.start, end: target.end, text: A }, SAID);
        record.exactGo = { target, landed };
      }
      assert.deepEqual(pageErrors, []);
      record.pass = true;
    } catch (error) {
      record.pass = false;
      record.error = error.stack;
    }
    fs.writeFileSync(
      path.join(out, scenario.name + '.json'),
      JSON.stringify({ draw: SAID, record, posts, replies, pageErrors }, null, 2)
    );
    results.push(record);
    await context.close();
  }
} finally {
  await browser.close();
  await backend.close();
}
fs.writeFileSync(path.join(out, 'summary.json'), JSON.stringify({ draw: SAID, results }, null, 2));
for (const result of results)
  console.log(
    `${result.pass ? 'PASS' : 'FAIL'} ${result.name}: ${result.freshness || ''}${
      result.pass ? '' : ' ' + result.error?.split('\n')[0]
    }`
  );
process.exitCode = results.every((r) => r.pass) ? 0 : 1;
