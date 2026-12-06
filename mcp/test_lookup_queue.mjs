// A lookup does not wait behind a grade (song runs A and B, 2026-09-30:
// `lyric_types` passed the caller's 60 s limit while a grade or revise held
// the one serial Python queue). The real tool handlers, a stand-in Python:
// every verb but `types` takes 3 s, `types` answers at once.
import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, writeFile, chmod, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';

const dir = await mkdtemp(path.join(tmpdir(), 'lookup-queue-'));
const fake = path.join(dir, 'python');
await writeFile(
  fake,
  '#!/bin/sh\n' +
    '# argv: -u lyric_harness.py [GLOBALS...] VERB ... (the lexicon basis rides ahead of the verb)\n' +
    'case " $* " in *" types "*) echo "  types answered"; exit 0;; esac\n' +
    'sleep 3; echo "  slow verb answered"; exit 0\n'
);
await chmod(fake, 0o755);
process.env.LYRIC_PYTHON = fake;
process.env.LYRIC_WORKER = '0';
const { registerLyricTools } = await import('./lyric_tools.js');
const { drawBatch } = await import('./corpus_lines.mjs');
// Drawn by seed from the song collection (the owner's rule, 1 Dec 2026: no
// typed writing in tests). The stand-in answers at once on the word "types",
// so a drawn line holding that word is passed over.
const DRAWN = drawBatch({
  lines: { n: 6, tag: 'lookup-queue/lines', words: '3-8', plain: true },
  words: { n: 2, tag: 'lookup-queue/words', wordList: true },
});
const LINES = DRAWN.lines.lines
  .map((d) => d.line)
  .filter((line) => {
    const holds = /\btypes\b/i.test(line);
    if (holds)
      console.log(`lookup queue draw (seed ${DRAWN.lines.seed}) passed over: a line holds "types"`);
    return !holds;
  })
  .slice(0, 2);
assert.equal(
  LINES.length,
  2,
  `two drawn lines without the word "types" (seed ${DRAWN.lines.seed})`
);
const [WORD_A, WORD_B] = DRAWN.words.words.map((d) => d.word);
const handlers = {};
registerLyricTools({}, (_server, name, _config, fn) => {
  handlers[name] = fn;
});

test('lyric_types answers while a grade holds the lyric queue', async (t) => {
  t.after(() => rm(dir, { recursive: true, force: true }));
  let slowDone = false;
  const slow = handlers
    .lyric_check({ lines: LINES, scheme: 'AA' })
    .catch((error) => error)
    .finally(() => {
      slowDone = true;
    });
  // Let the slow verb reach the queue first.
  await new Promise((resolve) => setTimeout(resolve, 300));
  const t0 = performance.now();
  const types = await handlers.lyric_types({ word_a: WORD_A, word_b: WORD_B });
  const ms = performance.now() - t0;
  assert.equal(slowDone, false, 'the grade is still running when the lookup answers');
  assert.ok(ms < 2000, `the lookup took ${Math.round(ms)} ms behind a 3 s grade`);
  assert.match(JSON.stringify(types), /types answered/);
  await slow;
});
