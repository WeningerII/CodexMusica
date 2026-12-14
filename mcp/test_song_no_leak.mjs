// test_song_no_leak.mjs — nothing one song did reaches another song's output
// (the owner's ruling, 14 Dec 2026), with the real engine and a warm worker.
//
// Two server processes run the same target songs through lyric sessions:
//   clean    — the targets alone, in one drawn order;
//   history  — earlier songs first, then the targets in another drawn order,
//              with more earlier songs between them. Some earlier songs run in
//              sessions and some as raw calls (no session), which use the
//              worker's shared memos.
// Every target's every output (the full detail read and the read that
// get_operation delivers, report text included) must be the same in both,
// once the private ids, the expiry time and the run's timings, which are
// drawn or clocked per call, are set aside. Any difference fails and names
// the target's seed.
//
// The proof that the comparison can see a leak: one raw lyric_revise runs in
// both processes, last in `history` and alone in `clean`. Raw calls share
// the worker's memos, so its memo lines must differ between the two; if they
// did not, a leak through the memos could not show here either.
//
// Nothing is typed: the songs are rhyme pairs drawn by seed from the song
// collection (corpus_lines.mjs), each song's seed and the orders are drawn
// from one run seed, and each song's scheme is derived from its pairs (lines
// of one drawn pair share a letter). The run seed is SONG_LEAK_SEED when set,
// else fresh from the system, and is printed: SONG_LEAK_SEED=<seed> replays.
// The bounds on how many songs run are the test's time budget, not lyrics.
//
// Usage: node --test --test-timeout=3600000 mcp/test_song_no_leak.mjs

import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createHash, randomInt } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { drawBatch } from './corpus_lines.mjs';

const MCP = path.dirname(fileURLToPath(import.meta.url));
const RUN_SEED = Number(process.env.SONG_LEAK_SEED ?? randomInt(2 ** 31));
assert.ok(Number.isSafeInteger(RUN_SEED) && RUN_SEED >= 0, 'SONG_LEAK_SEED is a whole number');
console.log(`song no-leak run seed ${RUN_SEED} (replay with SONG_LEAK_SEED=${RUN_SEED})`);

// Draws from the run seed: an unsigned 32-bit number per label.
const drawn = (label) =>
  parseInt(createHash('sha256').update(`${RUN_SEED}:${label}`).digest('hex').slice(0, 8), 16);
const between = (label, lo, hi) => lo + (drawn(label) % (hi - lo + 1));
const shuffled = (xs, label) =>
  xs
    .map((x, i) => [drawn(`${label}:${i}`), x])
    .sort((a, b) => a[0] - b[0])
    .map(([, x]) => x);

const TARGETS = between('targets', 4, 6);
const HISTORY = between('history', 3, 5);
const names = [
  ...Array.from({ length: TARGETS }, (_, i) => `target-${i}`),
  ...Array.from({ length: HISTORY }, (_, i) => `history-${i}`),
  'witness',
];
const seedOf = (name) => drawn(`song:${name}`) % 2 ** 31;
const draws = drawBatch(
  Object.fromEntries(
    names.map((name) => [
      name,
      {
        n: between(`pairs:${name}`, 2, 3),
        tag: 'song-no-leak',
        seed: seedOf(name),
        pairs: 'rhyme',
        plain: true,
      },
    ])
  )
);
// A song: its drawn pairs' lines in a drawn order, and the scheme that says
// which lines were drawn as a pair.
const songs = Object.fromEntries(
  names.map((name) => {
    const pairs = draws[name].pairs;
    assert.ok(pairs.length >= 2, `${name}: rhyme pairs drawn (seed ${seedOf(name)})`);
    const rows = shuffled(
      pairs.flatMap((pair, k) =>
        pair.map((line) => ({ line, letter: String.fromCharCode(65 + k) }))
      ),
      `order:${name}`
    );
    return [
      name,
      {
        name,
        lines: rows.map((r) => r.line),
        scheme: rows.map((r) => r.letter).join(''),
        seed: seedOf(name),
      },
    ];
  })
);
const targets = names.filter((n) => n.startsWith('target-'));
const history = names.filter((n) => n.startsWith('history-'));
// clean: the targets alone, then the witness alone. history: one earlier
// song first, the rest of the earlier songs and the targets in a drawn order,
// then the witness. The first earlier song and the witness are raw calls, so
// the worker's shared memos hold something when the witness runs; each other
// earlier song is raw or in a session by draw.
const cleanOrder = [...shuffled(targets, 'clean'), 'witness'];
const [first, ...rest] = shuffled(history, 'first');
const via = (name) =>
  name === 'witness' || name === first
    ? 'raw'
    : name.startsWith('history-') && drawn(`via:${name}`) % 2
      ? 'raw'
      : 'session';
const historyOrder = [first, ...shuffled([...rest, ...targets], 'history'), 'witness'];
const planOf = (order) => ({ songs: order.map((n) => ({ ...songs[n], via: via(n) })) });
console.log(`clean order: ${cleanOrder.join(' ')}`);
console.log(`history order: ${historyOrder.map((n) => `${n}(${via(n)})`).join(' ')}`);

function probe(label, order, dir) {
  const planFile = path.join(dir, `${label}-plan.json`);
  const outFile = path.join(dir, `${label}-out.json`);
  fs.writeFileSync(planFile, JSON.stringify(planOf(order)));
  // Each process keeps its own runtime files, so nothing reaches the other
  // through the disk.
  const runtime = fs.mkdtempSync(path.join(dir, `${label}-runtime-`));
  return new Promise((resolve, reject) => {
    const child = spawn(
      process.execPath,
      [path.join(MCP, 'song_leak_probe.mjs'), planFile, outFile],
      {
        env: { ...process.env, LYRIC_RUNTIME_DIR: runtime },
        stdio: ['ignore', 'inherit', 'pipe'],
      }
    );
    let stderr = '';
    child.stderr.on('data', (d) => {
      stderr = (stderr + d).slice(-20000);
    });
    child.on('error', reject);
    child.on('close', (code) => {
      if (code !== 0) return reject(new Error(`${label} probe exited ${code}:\n${stderr}`));
      resolve(JSON.parse(fs.readFileSync(outFile, 'utf8')));
    });
  });
}

// What is private or clocked per call: the ids (drawn per call), the expiry
// time, and the run's own timings (how long the engine took, and the deadline
// left when it started, which counts down from the call). Everything else is
// compared as it stands. A tool's text that is JSON is compared field by
// field, so its timings are set aside there too and nothing else is.
const SET_ASIDE = new Set([
  'operation_id',
  'session_id',
  'successor_id',
  'expires_at',
  'ms',
  'elapsed_ms',
  'caller_deadline_ms',
  'cap_ms',
  'remaining_ms',
  'proposer_ms',
]);
const opened = (v) => {
  if (typeof v !== 'string' || !/^\s*[[{]/.test(v)) return v;
  try {
    return { json_text: JSON.parse(v) };
  } catch {
    return v;
  }
};
const comparable = (x) =>
  JSON.stringify(x, (k, v) => (SET_ASIDE.has(k) ? undefined : opened(v)), 2);
// The memo lines a raw call printed: every line of every text the result
// holds, the text of a JSON block's fields included (the report is one).
const textsOf = (v) =>
  typeof v === 'string'
    ? [v, ...textsOf(opened(v) === v ? null : opened(v).json_text)]
    : v && typeof v === 'object'
      ? Object.values(v).flatMap(textsOf)
      : [];
const memoLines = (outputs) =>
  outputs
    .flatMap((o) => (o.content || []).flatMap(textsOf))
    .flatMap((text) => text.split('\n'))
    .filter((l) => /\bMEMO\b/.test(l) && !/^\s*[[{]/.test(l));
// What a result holds, in brief, for a failure message.
const shapeOf = (outputs) =>
  outputs
    .map(
      (o) =>
        `${o.step}: ` +
        (o.content || [])
          .map((t) => {
            const j = opened(t);
            return j === t
              ? JSON.stringify(String(t).slice(0, 300))
              : `JSON keys ${Object.keys(j.json_text || {}).join(',')}; exit ${j.json_text?.exit_code}; status ${j.json_text?.status}`;
          })
          .join(' | ')
    )
    .join('\n');

test(`no song's output depends on the songs before it (run seed ${RUN_SEED})`, async (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'song-no-leak-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const [clean, after] = await Promise.all([
    probe('clean', cleanOrder, dir),
    probe('history', historyOrder, dir),
  ]);

  const differ = [];
  for (const name of targets) {
    const a = comparable(clean[name]);
    const b = comparable(after[name]);
    if (a === b) continue;
    const al = a.split('\n');
    const bl = b.split('\n');
    const at = al.findIndex((l, i) => l !== bl[i]);
    // The window around the first differing character, so a long line (a
    // report) shows what differs, not only how it starts.
    const x = al[at] ?? '';
    const y = bl[at] ?? '';
    let c = 0;
    while (c < x.length && x[c] === y[c]) c++;
    const from = Math.max(0, c - 300);
    differ.push(
      `${name} (song seed ${songs[name].seed}, run seed ${RUN_SEED}): first difference at line ${at + 1}, character ${c + 1}\n` +
        `  clean:   …${x.slice(from, c + 300)}\n  history: …${y.slice(from, c + 300)}`
    );
  }
  for (const name of targets) {
    const steps = clean[name].map((s) => s.step).join(', ');
    console.log(
      `${name} (song seed ${songs[name].seed}): ${steps}; same in both: ${!differ.some((d) => d.startsWith(name + ' '))}`
    );
  }
  assert.deepEqual(differ, [], `outputs that differ after earlier songs:\n${differ.join('\n')}`);

  // Each target did run the engine: a session result, not a refusal of the
  // session itself.
  for (const name of targets) {
    const check = clean[name][0];
    assert.equal(check.step, 'lyric_check');
    assert.ok(check.delivered.tool_result, `${name}: the check returned a result`);
  }

  // The witness: shared memos do show earlier songs, so a leak would show.
  // The witness's revision ran (its check gave it a brief): a refused call
  // prints no memo lines, and would prove nothing.
  for (const [label, out] of [
    ['clean', clean],
    ['history', after],
  ]) {
    const revise = out.witness.find((s) => s.step === 'raw lyric_revise');
    assert.ok(
      revise && !revise.is_error,
      `${label}: the witness's raw lyric_revise ran:\n${String(revise?.content?.[0]).slice(0, 2000)}`
    );
  }
  const cleanMemo = memoLines(clean.witness);
  const afterMemo = memoLines(after.witness);
  console.log(
    `witness memo lines, clean:\n${cleanMemo.join('\n')}\nafter earlier songs:\n${afterMemo.join('\n')}`
  );
  assert.ok(
    cleanMemo.length > 0,
    `the raw revision prints its memo lines; the witness returned:\n${shapeOf(clean.witness)}`
  );
  assert.notDeepEqual(
    afterMemo,
    cleanMemo,
    "a raw call's memo lines show the songs before it (the comparison above can see a leak)"
  );
});
