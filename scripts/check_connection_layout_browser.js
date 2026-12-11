#!/usr/bin/env node
'use strict';
/* global window, document, getComputedStyle, requestAnimationFrame, MouseEvent, KeyboardEvent */
// The poem geometry lifecycle with the real pieces in Chromium: the actual
// connection views (layoutPoem, 3PO's contract), marks and interaction model,
// mounted by the actual bindings (src/library/connection-bindings.js), which
// own when layout runs. The poem's font arrives late, from a route held back
// on purpose, and is much wider than the fallback, so a mark measured before
// it arrived sits visibly off its word.
//
//   node scripts/check_connection_layout_browser.js
//
// Needs one local font file for the late font: the first of FONT_FILES that
// exists, or CONNECTION_SLOW_FONT=/path/to/font.ttf. Never skips: a missing
// font is a failure that says so.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const { drawnLines } = require('./_drawn_lines.js');

const read = (p) =>
  fs.readFileSync(
    p === 'src/library/connection-bindings.js' && process.env.CONNECTION_BINDINGS_SOURCE
      ? process.env.CONNECTION_BINDINGS_SOURCE
      : path.join(__dirname, '..', p),
    'utf8'
  );
const FONT_FILES = [
  process.env.CONNECTION_SLOW_FONT,
  '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf',
  '/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf',
  '/System/Library/Fonts/Supplemental/Courier New.ttf',
].filter(Boolean);
const fontFile = FONT_FILES.find((f) => fs.existsSync(f));
if (!fontFile) {
  console.error(
    'CONNECTION LAYOUT: FAIL — no font file for the late font; set CONNECTION_SLOW_FONT'
  );
  process.exit(1);
}
// The views' own authored fixture, taken from their test so this check never
// drifts from it; its poem has exact UTF-16 ranges and no fixture boxes.
const viewsTest = read('scripts/test_connection_views.js');
const start = viewsTest.indexOf('function authoredFixture(I, pool) {');
const fixture = viewsTest.slice(start, viewsTest.indexOf('\n}\n', start) + 2);
assert.ok(start > 0 && fixture.length > 200, 'authoredFixture found in the views test');
// The poem is drawn by seed from the song collection (LYRIC_DRAW_SEED picks
// the seed); the fixture picks its four lines and six marks from this pool by
// spelling rules and fails by name when the pool cannot meet them. Its marks
// are named by role: the ids are the fixture's own, declared in the views test.
const POOL = drawnLines({
  tag: 'connection-layout/poem',
  n: 400,
  words: '6-10',
  maxChars: 56,
  bare: true,
}).lines;
const ID = { end1: 'o1', end4: 'o2', end2: 'o3', second4: 'o4', first1: 'o5', dup4: 'o6' };

const DELAY = 1200;
const PAGE = `<!doctype html><html data-theme="light"><head><style>
@font-face { font-family: "Late Wide"; src: url("/late.ttf"); }
.cv-poem-line { font-family: "Late Wide", serif !important; }
</style></head><body><main id="surface-library"></main></body></html>`;

async function open(browser, { preload }) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  let release;
  const held = new Promise((r) => (release = r));
  await page.route('**/late.ttf', async (route) => {
    await held;
    route.fulfill({ body: fs.readFileSync(fontFile), contentType: 'font/ttf' });
  });
  await page.route('http://cm.test/', (route) =>
    route.fulfill({ body: PAGE, contentType: 'text/html' })
  );
  await page.goto('http://cm.test/');
  await page.addStyleTag({ content: read('src/theme.css') });
  await page.addScriptTag({ content: read('src/connection-interaction.js') });
  await page.addScriptTag({
    content: `window.marks = (function(){${read('src/library/marks.js')}\n})();
window.views = (function(){${read('src/library/connection-views.js')}\n})();
window.bindings = (function(){${read('src/library/connection-bindings.js')}\n})();
window.ID = ${JSON.stringify(ID)};
window.POOL = ${JSON.stringify(POOL)};
window.fixture = (function(){ const f = ${fixture}; return (I) => f(I, window.POOL); })();`,
  });
  // preload: the font is already being fetched when the bindings mount, so
  // they take the fonts.ready path; otherwise they lay out at once with the
  // fallback and the late font's loadingdone lays the poem out again.
  await page.evaluate((expected) => {
    const ids = window.fixture(window.CMConnectionInteraction).occurrences.map((o) => o.entity_id);
    if (JSON.stringify(ids.slice().sort()) !== JSON.stringify(expected.slice().sort()))
      throw new Error('PREMISE: the fixture names its marks ' + ids + ', not ' + expected);
  }, Object.values(ID));
  await page.evaluate((preload) => {
    if (preload) document.fonts.load('16px "Late Wide"');
    const I = window.CMConnectionInteraction;
    window.m = window.bindings.mount(document.getElementById('surface-library'), {
      ci: I,
      marks: window.marks,
      createViews: window.views.createViews,
      model: window.fixture(I),
      current: {
        analysisIdentity: 'fixture',
        hasEntity: () => true,
        hasMethod: () => true,
        hasEvidence: () => false,
      },
      view: 'poem',
      narrow: () => false,
    });
  }, preload);
  return { page, errors, release: () => release() };
}

// Every occurrence mark against its word's rendered extent, now.
const offsets = (page) =>
  page.evaluate(() => {
    const I = window.CMConnectionInteraction;
    const root = document.querySelector('#surface-library .cv-root');
    const model = window.m.model();
    return model.occurrences.map((o) => {
      const line = root.querySelectorAll('.cv-poem-line')[o.line - 1];
      const r = model.poem.ranges[o.entity_id];
      const first = line.getExtentOfChar(r.start),
        last = line.getExtentOfChar(r.end - 1);
      const g = [...root.querySelectorAll('g[data-selection]')].find(
        (n) => n.dataset.selection === I.selectionKey(I.occurrence(o.entity_id))
      );
      const rect = g && g.querySelector('rect');
      return {
        id: o.entity_id,
        dx: rect ? Math.abs(+rect.getAttribute('x') - first.x) : Infinity,
        dw: rect
          ? Math.abs(+rect.getAttribute('width') - (last.x + last.width - first.x))
          : Infinity,
      };
    });
  });
const fontsIn = (page) =>
  page.evaluate(() => document.fonts.ready.then(() => document.fonts.check('16px "Late Wide"')));
const frames = (page) =>
  page.evaluate(
    () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r())))
  );
const focused = (page) => page.evaluate(() => document.activeElement.dataset.selection || '');
const keyOf = (page, id) =>
  page.evaluate(
    (id) =>
      window.CMConnectionInteraction.selectionKey(window.CMConnectionInteraction.occurrence(id)),
    id
  );
const press = async (page, id) => {
  const key = await keyOf(page, id);
  await page.evaluate((key) => {
    const n = [...document.querySelectorAll('[data-selection]')].find(
      (n) => n.dataset.selection === key
    );
    // Before the late font the poem has no marks yet: select as the URL or
    // another view would, and the bindings owe that mark focus once drawn.
    if (!n) return window.m.select(window.CMConnectionInteraction.selectionFromKey(key));
    n.focus();
    n.dispatchEvent(new MouseEvent('click', { bubbles: true }));
  }, key);
  return key;
};
function aligned(list, label) {
  for (const o of list) {
    assert.ok(o.dx < 0.5, `${label}: ${o.id} box x is ${o.dx.toFixed(2)} off its word`);
    assert.ok(o.dw < 0.5, `${label}: ${o.id} box width is ${o.dw.toFixed(2)} off its word`);
  }
}

(async () => {
  const browser = await chromium.launch({
    headless: true,
    args: ['--no-sandbox'],
    executablePath: process.env.CHROMIUM_PATH || undefined,
  });
  let passed = 0;
  const ok = (name) => {
    passed++;
    console.log('PASS ' + name);
  };
  try {
    for (const preload of [true, false]) {
      const how = preload ? 'fonts.ready' : 'loadingdone';
      // 1. The late font: marks follow it, and the focused mark keeps focus.
      {
        const { page, errors, release } = await open(browser, { preload });
        const key = await press(page, ID.dup4);
        setTimeout(release, DELAY);
        assert.equal(await fontsIn(page), true, 'the late font arrived');
        await frames(page);
        aligned(await offsets(page), `${how}: after the late font`);
        assert.equal(await focused(page), key, `${how}: focus stays on the replaced mark`);
        assert.deepEqual(errors, []);
        ok(`${how}: marks follow the late font; focus kept on the replaced mark`);
        await page.close();
      }
      // 2. Two renders before the font: only the current one is laid out, right.
      {
        const { page, errors, release } = await open(browser, { preload });
        await press(page, ID.first1);
        const key = await press(page, ID.end4);
        setTimeout(release, DELAY);
        await fontsIn(page);
        await frames(page);
        aligned(await offsets(page), `${how}: newest render`);
        assert.equal(await focused(page), key);
        assert.deepEqual(errors, []);
        ok(`${how}: a newer render before the font is the one laid out`);
        await page.close();
      }
      // 3. Destroyed before the font: nothing runs on the detached tree.
      {
        const { page, errors, release } = await open(browser, { preload });
        await page.evaluate(() => window.m.destroy());
        setTimeout(release, DELAY);
        await fontsIn(page);
        await frames(page);
        assert.equal(await page.locator('#surface-library .cv-root').count(), 0);
        assert.deepEqual(errors, []);
        ok(`${how}: destroy before the font measures nothing and throws nothing`);
        await page.close();
      }
    }
    // 5. Phone matrix: the row's button and the hidden desktop cell share a
    // selection key. Tapping a row pair opens the inspector sheet; closing it
    // returns focus to the row button on screen, never to the page.
    {
      const { page, errors, release } = await open(browser, { preload: false });
      release();
      await fontsIn(page);
      await page.setViewportSize({ width: 390, height: 800 });
      const got = await page.evaluate(async () => {
        const I = window.CMConnectionInteraction;
        window.m.destroy();
        window.m = window.bindings.mount(document.getElementById('surface-library'), {
          ci: I,
          marks: window.marks,
          createViews: window.views.createViews,
          model: window.fixture(I),
          current: {
            analysisIdentity: 'fixture',
            hasEntity: () => true,
            hasMethod: () => true,
            hasEvidence: () => false,
          },
          view: 'matrix',
          narrow: () => true,
        });
        window.m.select(I.occurrence(ID.second4));
        const row = document.querySelectorAll('.cv-phone-row button[data-selection]')[1];
        const key = row.dataset.selection;
        row.focus();
        row.click();
        const opened = document.activeElement.tagName;
        document.activeElement.dispatchEvent(
          new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })
        );
        const a = document.activeElement;
        return {
          key,
          opened,
          active: a.dataset.selection || a.tagName,
          visible: a.getClientRects().length > 0,
          inRow: !!a.closest('.cv-phone-row'),
        };
      });
      assert.equal(got.opened, 'H2', 'the sheet takes focus to its heading');
      assert.equal(got.active, got.key, 'Esc returns focus to the tapped pair');
      assert.equal(got.visible && got.inRow, true, 'on the phone row button, not the hidden cell');
      assert.deepEqual(errors, []);
      ok('phone matrix: closing the inspector returns focus to the row button on screen');
      await page.close();
    }
    // 6. Phone matrix with nothing selected offers a word chooser; choosing a
    // word replaces the chooser with that word's row. Closing the inspector
    // then returns focus to the row (a pair with that word), not the page.
    {
      const { page, errors, release } = await open(browser, { preload: false });
      release();
      await fontsIn(page);
      await page.setViewportSize({ width: 390, height: 800 });
      const got = await page.evaluate(() => {
        const I = window.CMConnectionInteraction;
        window.m.destroy();
        window.m = window.bindings.mount(document.getElementById('surface-library'), {
          ci: I,
          marks: window.marks,
          createViews: window.views.createViews,
          model: window.fixture(I),
          current: {
            analysisIdentity: 'fixture',
            hasEntity: () => true,
            hasMethod: () => true,
            hasEvidence: () => false,
          },
          view: 'matrix',
          narrow: () => true,
        });
        const choices = [...document.querySelectorAll('.cv-phone-row button[data-selection]')];
        const pick = choices.find(
          (b) => b.dataset.selection === I.selectionKey(I.occurrence(ID.second4))
        );
        pick.focus();
        pick.click();
        document.activeElement.dispatchEvent(
          new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })
        );
        const a = document.activeElement;
        const sel = a.dataset.selection && I.selectionFromKey(a.dataset.selection);
        return {
          choices: choices.length,
          inRow: !!a.closest('.cv-phone-row'),
          visible: a.getClientRects().length > 0,
          withMark: !!sel && I.selectionOccurrences(sel).includes(ID.second4),
        };
      });
      assert.ok(got.choices > 0, 'the empty phone matrix offers words to choose');
      assert.deepEqual(
        { inRow: got.inRow, visible: got.visible, withMark: got.withMark },
        { inRow: true, visible: true, withMark: true },
        "Esc returns focus to a pair in the chosen word's row"
      );
      assert.deepEqual(errors, []);
      ok('phone matrix: choosing a word keeps focus with its row after the inspector closes');
      await page.close();
    }
    {
      const { page, release } = await open(browser, { preload: false });
      release();
      await fontsIn(page);
      await page.click('[data-view="matrix"]');
      await page.click('.cv-controls summary');
      for (const selector of [
        'input[data-method]',
        '[data-view="matrix"]',
        '.lib-cb-cellshows select',
      ]) {
        const kept = await page.evaluate((selector) => {
          document.querySelector(selector).focus();
          if (!document.activeElement.matches(selector))
            throw Error('control was not focusable before update');
          window.m.update({
            model: window.m.model(),
            current: {
              analysisIdentity: 'fixture',
              hasEntity: () => true,
              hasMethod: () => true,
              hasEvidence: () => false,
            },
          });
          return document.activeElement.matches(selector);
        }, selector);
        assert.ok(kept, `${selector} survives evidence redraw`);
      }
      await page.evaluate(() =>
        window.m.select(
          window.CMConnectionInteraction.pair('schema:alliteration@fixture', ID.second4, ID.dup4)
        )
      );
      await page.uncheck('input[data-method="schema:alliteration@fixture"]');
      const kept = await page.evaluate(() => {
        document.querySelector('.lib-cb-hidden button').focus();
        window.m.update({
          model: window.m.model(),
          current: {
            analysisIdentity: 'fixture',
            hasEntity: () => true,
            hasMethod: () => true,
            hasEvidence: () => false,
          },
        });
        return document.activeElement.matches('.lib-cb-hidden button');
      });
      assert.ok(kept, 'Show survives evidence redraw');
      await page.click('.lib-cb-hidden button');
      assert.equal(
        await page.evaluate(() => document.activeElement.dataset.selection),
        await page.evaluate(() =>
          window.CMConnectionInteraction.selectionKey(window.m.model().selection)
        ),
        'removed Show falls back to selected evidence'
      );
      ok('actual controls retain focus through evidence redraws');
      await page.close();
    }
    // The same container mode must govern the matrix and inspector.
    for (const width of [620, 600, 601, 648, 649]) {
      const { page, errors, release } = await open(browser, { preload: false });
      release();
      await fontsIn(page);
      await page.evaluate((width) => {
        window.m.destroy();
        const host = document.getElementById('surface-library');
        host.style.width = width + 'px';
        window.m = window.bindings.mount(host, {
          ci: window.CMConnectionInteraction,
          marks: window.marks,
          createViews: window.views.createViews,
          model: window.fixture(window.CMConnectionInteraction),
          current: {
            analysisIdentity: 'fixture',
            hasEntity: () => true,
            hasMethod: () => true,
            hasEvidence: () => false,
          },
          view: 'matrix',
        });
      }, width);
      const got = await page.evaluate(() => {
        const pane = document.querySelector('.cv-inspector');
        const row = document.querySelector('.cv-phone-row');
        const body = document.querySelector('.cv-body') || document.querySelector('.cv-root');
        return {
          phone: getComputedStyle(row).display !== 'none',
          sheet: !!pane.closest('.lib-cb-sheet'),
          padding: getComputedStyle(body).paddingLeft,
        };
      });
      assert.deepEqual(
        got,
        { phone: width <= 600, sheet: width <= 600, padding: width <= 600 ? '16px' : '24px' },
        `container width ${width}`
      );
      if (width === 600) {
        await page.evaluate(() => {
          window.resizeErrors = [];
          window.addEventListener('error', (event) => window.resizeErrors.push(event.message));
        });
        await page.click('.cv-phone-row button:visible');
        assert.equal(await page.locator('.lib-cb-sheet-body').isVisible(), true);
        await page.evaluate(
          () => (document.getElementById('surface-library').style.width = '620px')
        );
        await page.waitForFunction(() => !document.querySelector('.lib-cb-sheet'));
        assert.equal(await page.locator('.cv-desktop-matrix').isVisible(), true);
        assert.equal(await page.evaluate(() => document.activeElement === document.body), false);
        await page.evaluate(
          () => (document.getElementById('surface-library').style.width = '600px')
        );
        await page.waitForSelector('.lib-cb-sheet');
        assert.equal(await page.locator('.cv-phone-row').isVisible(), true);
        assert.equal(await page.evaluate(() => document.activeElement === document.body), false);
      }
      if (width === 600) {
        await frames(page);
        assert.deepEqual(
          await page.evaluate(() => window.resizeErrors),
          [],
          'host crossings have no ResizeObserver loop errors'
        );
      }
      assert.deepEqual(errors, []);
      ok(`container ${width}px: matrix, inspector and padding agree`);
      await page.close();
    }
    // Breakpoint redraws preserve controls, or fall back within the stage only.
    {
      const { page, errors, release } = await open(browser, { preload: false });
      release();
      await fontsIn(page);
      await page.evaluate(() => {
        window.m.destroy();
        window.m = window.bindings.mount(document.getElementById('surface-library'), {
          ci: window.CMConnectionInteraction,
          marks: window.marks,
          createViews: window.views.createViews,
          model: window.fixture(window.CMConnectionInteraction),
          view: 'matrix',
          current: {
            analysisIdentity: 'fixture',
            hasEntity: () => true,
            hasMethod: () => true,
            hasEvidence: () => false,
          },
        });
      });
      const failures = [];
      for (const target of ['handle', 'summary', 'empty', 'outside', 'outside-open']) {
        await page.evaluate(() => {
          document.getElementById('surface-library').style.width = '600px';
          window.m.select(window.CMConnectionInteraction.occurrence(ID.second4));
        });
        await page.waitForSelector('.lib-cb-sheet');
        await page.click('.cv-root [data-view="matrix"]');
        await page.locator('.cv-phone-row button[data-selection]').nth(1).click();
        if (target !== 'outside-open') await page.keyboard.press('Escape');
        if (target === 'empty') await page.evaluate(() => window.m.select(null));
        const key = await page.evaluate(() =>
          window.CMConnectionInteraction.selectionKey(window.m.model().selection)
        );
        if (target.startsWith('outside'))
          await page.evaluate(() => {
            document.getElementById('outside')?.remove();
            const button = document.createElement('button');
            button.id = 'outside';
            button.textContent = 'Outside';
            document.body.append(button);
            button.focus();
          });
        else
          await page.focus(target === 'summary' ? '.cv-controls summary' : '.lib-cb-sheet-handle');
        await page.evaluate(
          () => (document.getElementById('surface-library').style.width = '620px')
        );
        await page.waitForFunction(() => !document.querySelector('.lib-cb-sheet'));
        const got = await page.evaluate(() => ({
          key: document.activeElement.dataset.selection,
          summary: document.activeElement.matches('summary'),
          outside: document.activeElement.id === 'outside',
          empty: document.activeElement.dataset.view === 'matrix',
          visible: document.activeElement.getClientRects().length > 0,
          body: document.activeElement === document.body,
        }));
        if (
          !(
            got.visible &&
            !got.body &&
            (target === 'handle'
              ? got.key === key
              : got[target.startsWith('outside') ? 'outside' : target])
          )
        )
          failures.push({ target, got });
      }
      assert.deepEqual(
        failures,
        [],
        'handle falls back to selected evidence, summary survives, outside focus stays outside'
      );
      assert.deepEqual(errors, []);
      ok('breakpoint: inspector handle, method summary and outside focus');
      await page.close();
    }
    // Whole rendered lines, not token ports or character-count estimates, set the canvas.
    {
      const { page, errors, release } = await open(browser, { preload: false });
      release();
      await fontsIn(page);
      // Drawn lines glued with sentence punctuation until the prefix is as long as
      // eighteen of the old typed pieces: far wider than the old 850 canvas.
      let prefix = '';
      for (const line of POOL) if (prefix.length < 324) prefix += `${line}?! `;
      assert.ok(prefix.length >= 324, 'PREMISE: the drawn pool reaches a 324-character prefix');
      await page.evaluate((prefix) => {
        const model = window.m.model();
        model.poem.lines[0].text = prefix + model.poem.lines[0].text;
        // The prefix deliberately has no ports; known words keep exact ranges
        // and the supplied line-final occurrence remains at the line ending.
        for (const o of model.occurrences.filter((o) => o.line === 1)) {
          model.poem.ranges[o.entity_id].start += prefix.length;
          model.poem.ranges[o.entity_id].end += prefix.length;
        }
        window.m.update({
          model,
          current: {
            analysisIdentity: 'fixture',
            hasEntity: () => true,
            hasMethod: () => true,
            hasEvidence: () => false,
          },
        });
      }, prefix);
      await frames(page);
      const got = await page.evaluate(() => {
        const canvas = document.querySelector('.cv-poem');
        const right = Math.max(
          ...[...canvas.querySelectorAll('text')].map((line) => {
            const b = line.getBBox();
            return b.x + b.width;
          })
        );
        const arc = [...canvas.querySelectorAll('.lib-mk-arc')].find(
          (g) => g.querySelectorAll('path').length === 3
        );
        const margin = +arc
          .querySelector('path')
          .getAttribute('d')
          .match(/^M([^,]+)/)[1];
        return {
          right,
          margin,
          width: canvas.viewBox.baseVal.width,
          actual: canvas.width.baseVal.value,
          overflow: document.documentElement.scrollWidth > window.innerWidth,
        };
      });
      assert.ok(got.right > 850, 'the actual rendered line exceeds the old canvas');
      assert.ok(got.margin >= got.right + 24, 'end arcs clear the whole rendered line');
      assert.ok(got.width >= got.margin + 90, 'canvas retains the full arc bow and outer gutter');
      assert.equal(got.actual, got.width);
      assert.equal(got.overflow, false);
      await press(page, ID.end1);
      await frames(page);
      assert.equal(
        await page.evaluate(() => document.activeElement?.dataset.selection),
        await keyOf(page, ID.end1)
      );
      assert.deepEqual(errors, []);
      ok('long rendered lines: text, margin arcs and focus remain inside the scrollable canvas');
      await page.close();
    }
    // 4. A poem with a missing range says so once, after the selection words.
    {
      const { page, errors, release } = await open(browser, { preload: false });
      release();
      await fontsIn(page);
      await page.evaluate(() => {
        const I = window.CMConnectionInteraction;
        const model = window.fixture(I);
        delete model.poem.ranges[ID.second4];
        window.m.destroy();
        window.m = window.bindings.mount(document.getElementById('surface-library'), {
          ci: I,
          marks: window.marks,
          createViews: window.views.createViews,
          model,
          current: {
            analysisIdentity: 'fixture',
            hasEntity: () => true,
            hasMethod: () => true,
            hasEvidence: () => false,
          },
          view: 'poem',
          narrow: () => false,
        });
      });
      await frames(page);
      const live = page.locator('#surface-library .lib-cb-live');
      // The program's own sentence, read from its source (the template in
      // wordsOf, not exported): one word missing of the six the fixture holds.
      const said = /`(Poem: \$\{missing\} of \$\{placed \+ missing\} words[^`]*)`/.exec(
        read('src/library/connection-bindings.js')
      );
      assert.ok(said, 'PREMISE: the bindings source no longer holds the placement sentence');
      const sentence = said[1].replace('${missing}', 1).replace('${placed + missing}', 6);
      assert.equal(await live.textContent(), sentence);
      await press(page, ID.first1);
      await frames(page);
      assert.notEqual(await live.textContent(), sentence, 'not said again');
      assert.deepEqual(errors, []);
      ok('a missing range is announced once; redraws stay quiet');
      await page.close();
    }
    console.log(
      `CONNECTION LAYOUT: PASS — ${passed} checks with real views and bindings (${path.basename(fontFile)})`
    );
  } catch (e) {
    console.error('CONNECTION LAYOUT: FAIL —', e.message);
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
})();
