#!/usr/bin/env node
// Local browser regression. All non-local requests, including /chat, are blocked.
/* global document, $ui, uiSaveLyrics, pushHistory, lyRefresh, LY_ACTIONS, lyDeclarationsOf, LY, UI */
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const { chromium } = require('playwright');
const { start } = require('./_pages_server');
const { drawnLines, wordsOf } = require('./_drawn_lines');
const { chromiumPath } = require('./_chromium_path');
const ROOT = path.join(__dirname, '..');

// THE TWO LINES ARE DRAWN (the owner's rule, 1 Dec 2026: no typed writing in
// tests): bare lines from the song collection (scripts/_drawn_lines.js) that
// open on the same word, as the members of an anaphora group do. The first
// line's third word sits again inside the second line, neither first nor last
// there, so the placement `1.T3,2.endword` is seen to mark a place and not
// every copy of a word. No line repeats a word, and the four words the page is
// asked for (the opening word, the first line's third and last words, the
// second line's last word) are distinct with none holding another, so each
// check of the page's text names one word.
const DRAW = drawnLines({ n: 6000, tag: 'type-placement/lines', words: '4-6', bare: true });
const SAID = `draw seed=${DRAW.seed} tag=type-placement/lines`;
const PAIR = (() => {
  const lower = (line) => wordsOf(line).map((w) => w.toLowerCase());
  const plain = DRAW.lines.filter((line) => new Set(lower(line)).size === lower(line).length);
  for (const one of plain) {
    const a = wordsOf(one);
    const [head, , third] = a;
    const last = a[a.length - 1];
    for (const two of plain) {
      const b = wordsOf(two);
      const end = b[b.length - 1];
      const named = [head, third, last, end].map((w) => w.toLowerCase());
      if (two === one || b[0] !== head || !b.slice(1, -1).includes(third)) continue;
      if (named.some((w, i) => named.some((x, j) => i !== j && x.includes(w)))) continue;
      return { one, two, head, third, last, end };
    }
  }
  return assert.fail(`no two drawn lines have the shape this check reads (${SAID})`);
})();
const DRAFT = `[VERSE]\n${PAIR.one}\n${PAIR.two}`;
async function checkTypePlacement() {
  const server = await start({ root: ROOT, port: 0 });
  // A launch that fails (no browser found) closes the server it started, so
  // the error ends the run instead of leaving the process listening.
  let browser;
  try {
    browser = await chromium.launch({
      executablePath:
        process.env.CHROMIUM_PATH ||
        chromiumPath() ||
        (fs.existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined),
      args: ['--no-sandbox'],
    });
  } catch (err) {
    await server.close();
    throw err;
  }
  try {
    const page = await browser.newPage();
    await page.route('**/*', (r) =>
      r.request().url().startsWith(server.url) && !r.request().url().includes('/chat')
        ? r.continue()
        : r.abort()
    );
    const historical = process.argv.find((a) => a.startsWith('--html='))?.slice(7);
    if (historical)
      await page.route('**/codex.html', (r) =>
        r.fulfill({ path: historical, contentType: 'text/html' })
      );
    await page.goto(server.url + '/codex.html#lyrics');
    await page.waitForFunction(() => typeof lyRefresh === 'function' && $ui('lyrics-draft'));
    await page.evaluate((draft) => {
      $ui('lyrics-draft').value = draft;
      uiSaveLyrics();
      pushHistory();
      lyRefresh(true);
      LY_ACTIONS['ly-tool']('rhymes');
    }, DRAFT);
    await page.locator('#ly-type-new option[value="43"]').waitFor({ state: 'attached' });
    await page.selectOption('#ly-link-line', '1');
    await page.click('[data-ui="ly-link-add"]');
    await page.selectOption('#ly-link-line', '2');
    await page.click('[data-ui="ly-link-add"]');
    await page.selectOption('#ly-type-new', '43');
    assert.deepEqual(await page.locator('.ly-members strong').allTextContents(), [
      `“${PAIR.head}”`,
      `“${PAIR.head}”`,
    ]);
    const highlights = () => page.locator('#ly-overlay .ly-end').allTextContents();
    // The saved links name each member as its line, a dot, then its word.
    const linked = async (first, second) =>
      assert.match(
        await page.locator('.ly-links').innerText(),
        new RegExp(`Line 1 · ${first}\\b.*Line 2 · ${second}\\b`, 's')
      );
    assert.deepEqual(await highlights(), [PAIR.head, PAIR.head]);
    await page.click('[data-ui="ly-draft-apply"][data-id="rhymes"]');
    await linked(PAIR.head, PAIR.head);
    const data = await page.evaluate(() => lyDeclarationsOf(LY.model));
    assert.equal(data.groups, '1,2');
    assert.deepEqual(data.group_types, [{ group: 1, type: 43 }]);
    assert.deepEqual(await highlights(), [PAIR.head, PAIR.head]);
    console.log('PASS: pending members, saved links and unchanged declarations');
    await page.locator('input[name="ly-link-group"]').first().check();
    await page.selectOption('#ly-type-group', '0');
    await linked(PAIR.last, PAIR.end);
    assert.deepEqual(await highlights(), [PAIR.last, PAIR.end]);
    await page.locator('#ly-type-group').focus();
    await page.selectOption('#ly-type-group', '43');
    await page.locator('#ly-type-group').dispatchEvent('change');
    await page.waitForFunction(
      () => lyDeclarationsOf(LY.model).group_types?.[0]?.type === 43,
      null,
      { timeout: 10000 }
    );
    await page.evaluate(() => LY_ACTIONS['ly-tool'](''));
    await page.waitForTimeout(500);
    await page.reload();
    await page.waitForFunction(() => UI.ready && !!LY.model);
    assert.equal(await page.evaluate(() => LY.tool), '');
    await page.waitForFunction(
      (marked) =>
        [...document.querySelectorAll('#ly-overlay .ly-end')]
          .map((e) => e.textContent)
          .join('|') === marked,
      `${PAIR.head}|${PAIR.head}`,
      { timeout: 10000 }
    );
    console.log('PASS: cold reload highlights typed links with Rhymes closed');
    await page.evaluate(() => LY_ACTIONS['ly-tool']('rhymes'));
    await page.locator('.ly-links').waitFor({ timeout: 10000 });
    await page.waitForFunction(
      (word) => document.querySelector('.ly-links')?.textContent.includes(word),
      PAIR.head,
      { timeout: 10000 }
    );
    assert.deepEqual(await highlights(), [PAIR.head, PAIR.head]);
    console.log('PASS: change type and reload');
    await page.evaluate((draft) => {
      $ui('lyrics-draft').value =
        '[SETUP — rhyme groups — 1.T3,2.endword — cut v2]\n[SETUP — group types — 1.T3,2.endword=43]\n' +
        draft;
      uiSaveLyrics();
      pushHistory();
      lyRefresh(true);
    }, DRAFT);
    assert.deepEqual(await highlights(), [PAIR.third, PAIR.end]);
    await linked(PAIR.third, PAIR.end);
    assert.equal(await page.evaluate(() => lyDeclarationsOf(LY.model).groups), '1.T3,2.endword');
    console.log('PASS: explicit token and endword placements override anaphora');
  } finally {
    await browser.close();
    await server.close();
  }
}
// A failure names the draw it ran on, so the same two lines can be drawn again.
async function checkTypePlacementDrawn() {
  try {
    await checkTypePlacement();
  } catch (err) {
    err.message = `${err.message} (${SAID})`;
    throw err;
  }
}
module.exports = checkTypePlacementDrawn;
if (require.main === module)
  checkTypePlacementDrawn().catch((err) => {
    console.error(SAID);
    console.error(err);
    process.exitCode = 1;
  });
