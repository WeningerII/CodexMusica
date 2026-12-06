'use strict';
// Test helper, not shipped: the lines the saved-choice tests read under the
// reader's two word cuts (the earlier cut kept a dash run inside a word and
// passed over a numeral; the current one splits at the run and counts the
// numeral), with every word drawn by seed from the song collection (the
// owner's rule, 1 Dec 2026: no typed writing in tests).
//
// Each line keeps the shape the tests' token numbers were counted on. Only
// the dash runs, the digit and the wordless `U--h` are typed. The collection
// has real lines of two of the shapes only in ones and twos (a dash pair
// whose second word is said again straight after: 15 lines; said twice: 2),
// fewer than the 50 files the draw tool asks of a pool, so the shapes are
// built from drawn words:
//
//   PLAIN   a drawn five-word line, as the collection has it
//   OH      Up--up, up c d         (`up` a drawn word, `Up` it capitalized)
//   OHS     Up--up, up, up c d
//   NUMERAL g 4 g, g h i
//   SPLIT   j:--k l m
//   LONE    U--h, N                (`N` a drawn word, capitalized)
//
// `tag` names the caller's draw, so no caller's words move another's.
const assert = require('node:assert/strict');
const LT = require('../src/lyric-tokens.js');
const { drawnLines, wordsOf } = require('./_drawn_lines');

const capital = (word) => word[0].toUpperCase() + word.slice(1);
// "characters a–b", counted from 1, of `length` characters after `before`.
const place = (before, length) => `characters ${before + 1}–${before + length}`;
const earlier = (line) => LT.v1GraderSpans(line, false).map((span) => span.text);
const current = (line) => LT.lineTokens(line, false);

function cutLines(tag) {
  const draw = drawnLines({ n: 600, tag, words: '5-5', bare: true });
  const said = `corpus draw seed ${draw.seed}, tag ${tag}`;
  const fold = (word) => word.toLowerCase();
  const distinct = (words) => new Set(words.map(fold)).size === words.length;
  const at = draw.lines.findIndex((line) => distinct(wordsOf(line)));
  assert.notEqual(at, -1, `a drawn five-word line with no word said twice (${said})`);
  const PLAIN = draw.lines[at];
  const plain = wordsOf(PLAIN);
  // The other eleven words: lower-case words of the lines drawn after it, in
  // draw order, each a different word from every word already taken.
  const taken = new Set(plain.map(fold));
  const words = [];
  for (const line of draw.lines.slice(at + 1))
    for (const word of wordsOf(line))
      if (words.length < 11 && /^[a-z]{2,}$/.test(word) && !taken.has(word)) {
        taken.add(word);
        words.push(word);
      }
  assert.equal(words.length, 11, `eleven more drawn words (${said})`);
  const [up, c, d, g, h, i, j, k, l, m, n] = words;
  const Up = capital(up);
  const lone = capital(n);
  const lines = {
    PLAIN,
    OH: `${Up}--${up}, ${up} ${c} ${d}`,
    OHS: `${Up}--${up}, ${up}, ${up} ${c} ${d}`,
    NUMERAL: `${g} 4 ${g}, ${g} ${h} ${i}`,
    SPLIT: `${j}:--${k} ${l} ${m}`,
    LONE: `U--h, ${lone}`,
  };
  // Each line reads, under each cut, as the words its shape says: a drawn
  // word the reader would cut another way fails here, naming the seed.
  const reads = {
    PLAIN: [plain, plain],
    OH: [
      [`${Up}--${up}`, up, c, d],
      [Up, up, up, c, d],
    ],
    OHS: [
      [`${Up}--${up}`, up, up, c, d],
      [Up, up, up, up, c, d],
    ],
    NUMERAL: [
      [g, g, g, h, i],
      [g, '4', g, g, h, i],
    ],
    SPLIT: [
      [j, `--${k}`, l, m],
      [j, k, l, m],
    ],
    LONE: [
      ['U--h', lone],
      ['U', 'h', lone],
    ],
  };
  for (const [name, [v1, v2]] of Object.entries(reads)) {
    assert.deepEqual(earlier(lines[name]), v1, `${name} under the earlier cut (${said})`);
    assert.deepEqual(current(lines[name]), v2, `${name} under the current cut (${said})`);
  }
  return {
    ...lines,
    seed: draw.seed,
    said,
    // PLAIN's first and last words.
    first: plain[0],
    last: plain[4],
    // OH and OHS: the word said again, its capital form, and the two after.
    Up,
    up,
    third: c,
    fourth: d,
    // NUMERAL's repeated word, SPLIT's two words at the dash, LONE's word.
    thrice: g,
    left: j,
    right: k,
    lone,
    // Where the word a saved number names stands under each cut, as the page
    // prints a place: OH's token 2 is the `up` after the comma under the
    // earlier cut and the one inside the dash pair under the current one;
    // OHS's token 3 is the last `up` under the earlier cut and the one before
    // it under the current one.
    ohEarlier: place(2 * up.length + 4, up.length),
    ohCurrent: place(up.length + 2, up.length),
    ohsEarlier: place(3 * up.length + 6, up.length),
    ohsCurrent: place(2 * up.length + 4, up.length),
  };
}

module.exports = { cutLines };
