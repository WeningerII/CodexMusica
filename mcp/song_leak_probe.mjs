// song_leak_probe.mjs — runs songs through lyric sessions in ONE process, in
// the order given, and writes what each song's calls returned. A helper of
// test_song_no_leak.mjs, which runs it twice (with and without earlier songs)
// and compares the outputs. Not a test on its own.
//
// Usage: node mcp/song_leak_probe.mjs <plan.json> <out.json>
// plan: { songs: [{ name, lines, scheme, via }] }, in the order to run.
//   via 'session': the song runs in its own lyric session (begin_lyrics,
//   phase edit): lyric_check, then lyric_revise when the check did not end the
//   song, each read with detail 'full' and then as get_operation delivers it.
//   via 'raw': lyric_check, then lyric_revise, each called once without a
//   session.
// out: { [name]: [{ step, ... }] }

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { JobStore } from './job_store.js';
import { buildServer } from './tools.js';
import { WorkflowSessions } from './workflow_sessions.js';

const [planFile, outFile] = process.argv.slice(2);
const plan = JSON.parse(fs.readFileSync(planFile, 'utf8'));
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'song-leak-probe-'));
const sessions = new WorkflowSessions({ store: new JobStore(dir), log: () => {} });
const server = buildServer({});
const client = new Client({ name: 'song-leak-probe', version: '1' }, { capabilities: {} });
const [ct, st] = InMemoryTransport.createLinkedPair();
await Promise.all([server.connect(st), client.connect(ct)]);

const BUDGET = { attempts: 1, backtrack: 0, max_rounds: 1 };
const read = (id, options) => {
  try {
    return sessions.status(id, 'lyrics', options);
  } catch (error) {
    return { read_error: error.message };
  }
};
async function step(sessionId, tool, args) {
  const q = sessions.submit(sessionId, 'lyrics', tool, args);
  await sessions.wait(q.operation_id);
  const full = read(q.operation_id, { detail: 'full' });
  // The read get_operation makes: a final result here deletes the song.
  const delivered = read(q.operation_id, { deliver: true });
  return { step: tool, full, delivered };
}

const out = {};
for (const song of plan.songs) {
  const record = (out[song.name] = []);
  if (song.via === 'raw') {
    // The raw calls are the positive control. Run the real revision assessment
    // without requesting writer proposals: a suspended interview hides the
    // memo disclosure, even when the worker populated its shared caches.
    for (const [name, args] of [
      ['lyric_check', { lines: song.lines, scheme: song.scheme }],
      ['lyric_revise', { draft: song.lines, scheme: song.scheme, ...BUDGET, attempts: 0 }],
    ]) {
      const r = await client.callTool({ name, arguments: args }, undefined, { timeout: 600_000 });
      record.push({
        step: `raw ${name}`,
        is_error: r.isError === true,
        content: (r.content || []).map((c) => c.text),
      });
    }
    continue;
  }
  const opened = sessions.open('lyrics', { phase: 'edit' });
  const check = await step(opened.session_id, 'lyric_check', {
    lines: song.lines,
    scheme: song.scheme,
  });
  record.push(check);
  const next = check.delivered.session_id;
  if (!next) continue;
  record.push(
    await step(next, 'lyric_revise', { draft: song.lines, scheme: song.scheme, ...BUDGET })
  );
}
fs.writeFileSync(outFile, JSON.stringify(out));
await client.close();
fs.rmSync(dir, { recursive: true, force: true });
process.exit(0);
