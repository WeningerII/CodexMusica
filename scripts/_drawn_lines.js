'use strict';
// Test helper, not shipped: sung lines for the Lyrics page scripts, drawn by
// seed from the song collection through mcp/corpus_lines.mjs (the owner's
// rule, 1 Dec 2026: no typed writing in tests). LYRIC_DRAW_SEED picks the
// seed, and each script's draw has its own tag, so no draw moves another.
//
// Every line is as the collection has it. A bare line is letters and single
// spaces only (no mark, apostrophe or digit), so its tokens are its words as
// written: a script can name a word by its place, set the line inside a
// declaration, and compare what the page shows with the word itself.
// require() of an ES module needs Node 22.12 or later, which CI's Node 22
// is; scripts/check_lyrics_page.js loads the same module the same way.
const { drawLines } = require('../mcp/corpus_lines.mjs');

const BARE = /^[A-Za-z]+(?: [A-Za-z]+)*$/;

// -> { lines, seed }: the draw's distinct lines in draw order, bare ones only
// when `bare` is set. `words` is a 'MIN-MAX' word count, `maxChars` a length.
function drawnLines({ tag, n, words, maxChars, bare = false }) {
  const drawn = drawLines({ n, tag, letters: true, plain: true, words, maxChars });
  const lines = [];
  for (const { line } of drawn.lines)
    if ((!bare || BARE.test(line)) && !lines.includes(line)) lines.push(line);
  return { lines, seed: drawn.seed };
}

// A bare line's words, as written.
const wordsOf = (line) => line.split(' ');

module.exports = { drawnLines, wordsOf };
