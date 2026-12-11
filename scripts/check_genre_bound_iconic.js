#!/usr/bin/env node
'use strict';
// check_genre_bound_iconic.js — a genre-bound signature binds a descriptor
// only when the descriptor carries the signature itself (#671).
//
// translate.js splits a descriptor on hyphens and spaces before asking whether
// it carries a genre-bound signature, so "four-on-floor" reaches the check as
// the tokens four, on, floor. The list used to hold those three words singly,
// which bound every descriptor that merely contained one of them: an
// orchestra's viola lost "four layer system", carimbó lost "four voice
// polyphonic" and post-bop lost "clip on" (Jony's pass 2 on #671; a sweep of
// all 7,755 traditions found 14 such recipes and no other change). Hyphenated
// signatures now match as consecutive tokens.
//
//   node scripts/check_genre_bound_iconic.js

const fs = require('node:fs');
const path = require('node:path');
const { translate, hasGenreBoundIconic } = require('./translate.js');
const { RECIPE_CHAR_CEILING } = require('./_api_contract.js');

const root = path.resolve(__dirname, '..');
const problems = [];
let checks = 0;
const expect = (ok, what) => {
  checks++;
  if (!ok) problems.push(what);
};
const tokens = (d) => d.toLowerCase().split(/[-\s]/);

// The signatures are translate.js's own tables, read from its source (it does
// not export them): the single tokens and the phrases that match as
// consecutive tokens. Nothing here is typed again.
const src = fs.readFileSync(path.join(__dirname, 'translate.js'), 'utf8');
const table = (name, open, close) => {
  const m = src.match(new RegExp(`const ${name} = ${open === '(' ? 'new Set\\(' : ''}\\[([\\s\\S]*?)\\]${open === '(' ? '\\)' : ''};`));
  return m ? m[1] : '';
};
const singles = [...table('GENRE_BOUND_ICONIC_TOKENS', '(').matchAll(/'([a-z]+)'/g)].map((m) => m[1]);
const phrases = [...table('GENRE_BOUND_ICONIC_PHRASES', '[').matchAll(/\[([^\[\]]*)\]/g)].map((m) =>
  [...m[1].matchAll(/'([a-z]+)'/g)].map((x) => x[1])
);
expect(singles.length > 0, 'PREMISE: no single-token signature read from translate.js');
expect(phrases.length > 0 && phrases.every((p) => p.length > 1), 'PREMISE: no phrase signature read from translate.js');
const signatureWords = new Set([...singles, ...phrases.flat()]);

// The catalog: every tradition's recipe, as the static API ships it.
const all = JSON.parse(fs.readFileSync(path.join(root, 'api', 'all.json'), 'utf8')).items;
expect(all.length > 1000, 'PREMISE: api/all.json holds too few recipes');
// A recipe is split into descriptors at its own punctuation; a descriptor's
// tokens are split as translate.js splits them.
const segments = [];
const wordsSeen = new Set();
for (const { recipe } of all)
  for (const seg of recipe.split(/[,.;:]/)) {
    const t = tokens(seg.trim()).filter(Boolean);
    if (t.length) segments.push(t);
    for (const w of t) wordsSeen.add(w);
  }
const consecutive = (t, phrase) => t.some((_, i) => phrase.every((w, j) => t[i + j] === w));

// Filler: ordinary words of the catalog's own recipes (this check is recipe-side,
// so it draws from the recipe data, never the lyric collection), picked by the
// run's seed (LYRIC_DRAW_SEED), none of them a signature word.
const { createHash } = require('node:crypto');
const seedOf = process.env.LYRIC_DRAW_SEED || 'default';
const seeded = (w) => createHash('sha256').update(`${seedOf}/genre-bound-iconic/${w}`).digest('hex');
const filler = [...wordsSeen]
  .filter((w) => /^[a-z]{3,}$/.test(w) && !signatureWords.has(w))
  .sort((a, b) => (seeded(a) < seeded(b) ? -1 : 1))
  .slice(0, 40);
expect(filler.length >= 8, 'PREMISE: the draw gave fewer than 8 filler words');
const pick = (k) => filler[k % filler.length];

// 1. Positives: every signature, written the ways a descriptor writes it
// (hyphenated, spaced, any case), alone and among filler, binds.
const joins = ['-', ' '];
const cases = [(w) => w, (w) => w.toUpperCase(), (w) => w[0].toUpperCase() + w.slice(1)];
const sigs = [...singles.map((w) => [w]), ...phrases];
sigs.forEach((sig, si) => {
  for (const j of joins)
    for (const c of cases) {
      const core = sig.map(c).join(j);
      for (const d of [core, `${pick(si)} ${core}`, `${core} ${pick(si + 1)} ${pick(si + 2)}`, `${pick(si)}-${core}-${pick(si + 3)}`])
        expect(hasGenreBoundIconic(tokens(d)), `"${d}" should carry a genre-bound signature`);
    }
});

// 2. Negatives, derived from the catalog. (a) A descriptor that holds a word of a
// phrase but not the phrase as consecutive tokens must not bind (the sweep the
// header cites). (b) A token that merely contains a single-token signature
// inside a longer word must not bind.
let swept = 0;
for (const t of segments) {
  for (const phrase of phrases) {
    if (!phrase.some((w) => t.includes(w)) || consecutive(t, phrase)) continue;
    swept++;
    // Another signature in the descriptor is allowed to bind it.
    if (singles.some((s) => t.includes(s)) || phrases.some((p) => consecutive(t, p))) continue;
    expect(!hasGenreBoundIconic(t), `"${t.join(' ')}" holds a word of a signature phrase but not the signature`);
  }
}
expect(swept > 0, 'PREMISE: no catalog descriptor holds a signature phrase\'s word without the phrase');
let longer = 0;
for (const w of wordsSeen)
  for (const s of singles)
    if (w !== s && w.includes(s)) {
      longer++;
      expect(!hasGenreBoundIconic([w]), `"${w}" contains a signature as part of a longer word`);
    }
expect(longer > 0, 'PREMISE: no catalog word contains a single-token signature inside a longer word');
// A constructed split case, built here (not in translate.js): one word of a
// signature phrase, and no other signature, must not bind.
expect(!hasGenreBoundIconic(['four', 'layer', 'cake']), '"four layer cake" holds a word of a signature phrase but not the phrase');
// A phrase with a filler word between its words, or its words reversed or cut short.
phrases.forEach((phrase, pi) => {
  for (let cut = 1; cut < phrase.length; cut++) {
    const d = [...phrase.slice(0, cut), pick(pi), ...phrase.slice(cut)].join(' ');
    expect(!hasGenreBoundIconic(tokens(d)), `"${d}" splits a signature and should not bind`);
  }
  const rev = [...phrase].reverse();
  if (rev.join(' ') !== phrase.join(' ') && !phrases.some((p) => p.join(' ') === rev.join(' ')))
    expect(!hasGenreBoundIconic(rev), `"${rev.join(' ')}" reverses a signature and should not bind`);
  const head = phrase.slice(0, -1);
  if (!phrases.some((p) => consecutive(head, p)))
    expect(!hasGenreBoundIconic(head), `"${head.join(' ')}" is a signature cut short and should not bind`);
});

// 3. The recipes the split tokens used to cut keep their descriptors: a
// recipe's descriptor that holds a phrase's word alone survives translate
// (checked on the first few catalog hits of 2(a), from the tradition's own
// committed arrangement).
const config = (id) =>
  JSON.parse(fs.readFileSync(path.join(root, 'api', 'traditions', `${id}.json`), 'utf8')).config;
let kept = 0;
for (const { id, recipe } of all) {
  if (kept >= 5) break;
  for (const seg of recipe.split(/[,.;:]/)) {
    const t = tokens(seg.trim()).filter(Boolean);
    if (!phrases.some((p) => p.some((w) => t.includes(w)))) continue;
    if (singles.some((s) => t.includes(s)) || phrases.some((p) => consecutive(t, p))) continue;
    kept++;
    const out = translate(config(id), { ceiling: RECIPE_CHAR_CEILING });
    expect(out.includes(seg.trim()), `${id}: recipe lost "${seg.trim()}"`);
    break;
  }
}
expect(kept > 0, 'PREMISE: no tradition recipe holds a signature phrase\'s word without the phrase');

if (problems.length) {
  console.error(`check_genre_bound_iconic: FAIL — ${problems.length} of ${checks} checks`);
  for (const p of problems) console.error(`  ✗ ${p}`);
  process.exit(1);
}
console.log(`check_genre_bound_iconic: ${checks}/${checks} checks pass`);
