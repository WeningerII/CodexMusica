#!/usr/bin/env node
'use strict';
/* global document, window, requestAnimationFrame, Catalog */
// A press that spans the arrival of the descriptions file (api/browse_prose.json).
//
// A search typed before the file lands is drawn from names alone and redrawn
// whole when it lands, and that redraw replaces every control in the list, an
// open genre's tabs included. A person who has the button down when the file
// arrives then releases over a new element: the browser gives no click and the
// press is lost. scripts/check_genre_hydration_browser.js holds its cases until
// the file is in, so it does not cover this; this check holds the file back,
// presses, lets it land during the press, and releases.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const { chromium } = require('playwright');
const root = path.resolve(__dirname, '..');
const server = http.createServer((req, res) => {
  const file = path.resolve(root, '.' + req.url.split('?')[0]);
  if (
    !file.startsWith(root + path.sep) ||
    !fs.existsSync(file) ||
    fs.statSync(file).isDirectory()
  ) {
    res.writeHead(404);
    res.end();
    return;
  }
  res.setHeader(
    'Content-Type',
    file.endsWith('.html')
      ? 'text/html'
      : file.endsWith('.json')
        ? 'application/json'
        : 'application/javascript'
  );
  fs.createReadStream(file).pipe(res);
});
(async () => {
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const browser = await chromium.launch({
    ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}),
  });
  try {
    for (const width of [390, 1280]) {
      const context = await browser.newContext({ viewport: { width, height: 900 } });
      let release;
      const ready = new Promise((resolve) => {
        release = resolve;
      });
      const prose = fs.readFileSync(path.join(root, 'api/browse_prose.json'), 'utf8');
      await context.route('**/api/browse_prose.json', async (route) => {
        await ready;
        await route.fulfill({ contentType: 'application/json', body: prose });
      });
      await context.route('**/api/tradition_images.json', (route) =>
        route.fulfill({ contentType: 'application/json', body: '{}' })
      );
      await context.route('https://mcp.codexmusica.com/**', (route) =>
        route.fulfill({ contentType: 'application/json', body: '{"ok":true,"enabled":true}' })
      );
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', (error) => errors.push(error.message));
      await page.addInitScript(() => {
        window.clicks = [];
        document.addEventListener('click', (e) => window.clicks.push(e.target.id), true);
      });
      try {
        await page.goto(`http://127.0.0.1:${server.address().port}/codex.html#genre`);
        await page.locator('#genre-search').fill('Delta blues');
        assert.equal(
          await page.evaluate(() => Catalog.proseLoaded()),
          false,
          'the descriptions are still held back'
        );
        await page.locator('.cm-tile-name[data-id="delta_blues"]').first().click();
        const tab = page.locator('#gp-tab-instruments');
        await tab.scrollIntoViewIfNeeded();
        const box = await tab.boundingBox();
        await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
        await page.mouse.down();
        release();
        await page.waitForFunction(() => Catalog.proseLoaded());
        await page.evaluate(
          () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
        );
        await page.mouse.up();
        assert.ok(
          (await page.evaluate(() => window.clicks)).includes('gp-tab-instruments'),
          `${width}: the press that spanned the descriptions arriving still clicks`
        );
        assert.equal(
          await page.locator('#gp-tab-instruments').getAttribute('aria-selected'),
          'true',
          `${width}: Instruments is open after that press`
        );
        // The redraw the press held back still happens, after the release.
        await page.waitForFunction(
          () => !document.querySelector('#gp-count')?.textContent.includes('names only')
        );
        assert.deepEqual(errors, []);
        console.log(`PASS genre press across the descriptions arriving ${width}`);
      } finally {
        release();
        await context.close();
      }
    }
  } finally {
    await browser.close();
    server.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
