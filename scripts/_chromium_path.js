'use strict';
// Test helper, not shipped: the Chromium the browser checks launch.
//
// A preinstalled Chromium may be a different build than the pinned
// playwright, which then looks for a `chromium_headless_shell-<pin>` that is
// not there and dies at launch. This walks the `chromium-<build>` folders
// under PLAYWRIGHT_BROWSERS_PATH, newest build first, and returns the first
// `chrome-linux64/chrome` or `chrome-linux/chrome` there (Playwright has
// shipped both layouts). Undefined when there is none, letting playwright
// resolve its own default.
const fs = require('fs');
const path = require('path');

function chromiumPath(base = process.env.PLAYWRIGHT_BROWSERS_PATH) {
  if (!base || !fs.existsSync(base)) return undefined;
  const builds = fs
    .readdirSync(base)
    .filter((d) => /^chromium-\d+$/.test(d))
    .sort((a, b) => Number(b.split('-')[1]) - Number(a.split('-')[1]));
  for (const d of builds)
    for (const layout of ['chrome-linux64', 'chrome-linux']) {
      const exe = path.join(base, d, layout, 'chrome');
      if (fs.existsSync(exe)) return exe;
    }
  return undefined;
}

module.exports = { chromiumPath };
