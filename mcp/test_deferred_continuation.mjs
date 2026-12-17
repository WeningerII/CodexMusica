// Actual worker, staged lexicon and MCP handler; the caller supplies lyrics.
// No provider or model credentials are used.
import assert from 'node:assert/strict';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { buildServer } from './tools.js';
import { withExecutionContext } from './execution_context.js';
import { BRIEFS, _workerInternals } from './lyric_tools.js';
import { encodeState, decodeState } from './state_codec.js';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const server = buildServer();
const client = new Client({ name: 'deferred-continuation', version: '1' }, { capabilities: {} });
const [clientTransport, serverTransport] = InMemoryTransport.createLinkedPair();
await Promise.all([server.connect(serverTransport), client.connect(clientTransport)]);
const tool = (name, args) =>
  client.callTool({ name, arguments: args }, undefined, { timeout: 120000 });
const call = (args) => tool('lyric_revise', args);
const verdict = (result) => {
  for (const part of result.content) {
    try {
      const v = JSON.parse(part.text);
      if (typeof v.exit_code === 'number') return v;
    } catch {
      /* human brief */
    }
  }
  assert.fail(JSON.stringify(result));
};
const PASSABLE = new Set(['MODAL_RHYME', 'HOMEOTELEUTON', 'LEXICAL_MONOTONY']);
const WORD = /[A-Za-z]+(?:'[A-Za-z]+)*/g;
const endWord = (line) => line.match(WORD).at(-1).toLowerCase();
const DECL = {
  scheme: 'AAA',
  relation: 'class:RHYME',
  writer: 'interview',
  attempts: 1,
  backtrack: 0,
  max_rounds: 1,
};
// Rhyme triples from the drawing module's own index: a line drawn file
// first, then two partner words drawn evenly over the words that rhyme with
// it, each with its own onset and spelled ending, each from another file.
const TRIPLES = String.raw`
import json, random, sys
sys.path.insert(0, ".")
from quality import corpus_lines as CL
tag, n = sys.argv[1], int(sys.argv[2])
s = CL.seed()
where = CL.filter_from(words="3-8", is_readable=True, plain=True, keyed=True)
by_key, usable = CL._pairable("rhyme", where)
files = sorted(usable)
rng = random.Random(f"{s}/{tag}/triple")
out, order, tries = [], [], 0
while len(out) < n and tries < 100 * n + 1000:
    tries += 1
    if not order:
        order = rng.sample(files, len(files))
    name = order.pop()
    line = rng.choice(usable[name])
    k, lw = CL.end_key(line, "rhyme"), CL._last_word(line)
    by_word = {}
    for f, ls in by_key[k].items():
        if f == name:
            continue
        for l in ls:
            w = CL._last_word(l)
            if CL._ident(l, "rhyme") != CL._ident(line, "rhyme") and CL.spelled_end(w) != CL.spelled_end(lw):
                by_word.setdefault(w, {}).setdefault(f, []).append(l)
    w1 = rng.choice(sorted(by_word)) if by_word else None
    rest = sorted(w for w in by_word if w1 and CL.onset(w) != CL.onset(w1)
                  and CL.spelled_end(w) != CL.spelled_end(w1))
    if not rest:
        continue
    w2 = rng.choice(rest)
    f1 = rng.choice(sorted(by_word[w1]))
    f2s = [f for f in sorted(by_word[w2]) if f != f1]
    if not f2s:
        continue
    f2 = rng.choice(f2s)
    out.append([line, rng.choice(by_word[w1][f1]), rng.choice(by_word[w2][f2])])
print(json.dumps({"seed": s, "triples": out}))
`;
async function chooseTriple() {
  const drawn = JSON.parse(
    execFileSync('python3', ['-B', '-c', TRIPLES, 'deferred-continuation/triple', '10'], {
      cwd: fileURLToPath(new URL('../lyric-harness/', import.meta.url)),
      encoding: 'utf8',
    })
  );
  const draw = `corpus draw seed ${drawn.seed}`;
  const passedOver = [];
  let chosen = null;
  try {
    for (let i = 0; i < drawn.triples.length && !chosen; i++) {
      const [lead, a1, a2] = drawn.triples[i];
      const input = [lead, 'Dog', 'Sun'];
      const [e1, e2, e3] = [lead, a1, a2].map(endWord);
      const screened = JSON.parse(
        (
          await tool('lyric_screen', { words: [e1, e2, e3, 'dog', 'sun'], relation: DECL.relation })
        ).content.at(-1).text
      ).pairs;
      const pairOf = (x, y) =>
        screened.find((p) => (p.a === x && p.b === y) || (p.a === y && p.b === x));
      const must = [
        [e1, e2, true],
        [e1, e3, true],
        [e2, e3, true],
        [e1, 'dog', false],
        [e1, 'sun', false],
      ];
      const off = must.find(([x, y, named]) => {
        const hit = pairOf(x, y);
        return !hit || hit.named !== named || hit.codes.length > 0;
      });
      if (off) {
        const hit = pairOf(off[0], off[1]);
        passedOver.push(
          `${i}: the screen finds ${off[0]}/${off[1]} ${hit ? `named ${hit.named} ${hit.codes.join('+')}` : 'unlisted'}`
        );
        continue;
      }
      // The same calls the test makes, without the interruption: each answer
      // must be accepted.
      BRIEFS.resetForTests();
      let v = verdict(await call({ ...DECL, draft: input }));
      assert.equal(v.exit_code, 4, `${draw}, candidate ${i}: ${JSON.stringify(v).slice(0, 600)}`);
      let rejected = null;
      for (const [n, answer] of [
        [2, a1],
        [3, a2],
      ]) {
        v = verdict(await call({ state: v.state, answer }));
        // One folded row comes as an object, several as a list.
        const row = [v.folded ?? []].flat().find((r) => r.kind === 'propose' && r.line === n);
        if (v.final_draft?.[n - 1] !== answer) {
          rejected = [
            ...new Set((row?.reasons || []).join(' ').match(/\b[A-Z][A-Z_]{3,}\b/g) || []),
          ];
          assert.ok(
            rejected.length > 0 && rejected.every((code) => PASSABLE.has(code)),
            `${draw}, candidate ${i}: an answer may be passed over only for a flag in ` +
              `PASSABLE: ${JSON.stringify(v).slice(0, 1500)}`
          );
          passedOver.push(`${i}: the answer for L${n} is rejected for ${rejected.join('+')}`);
          break;
        }
      }
      if (rejected) continue;
      assert.deepEqual(v.final_draft, [lead, a1, a2], `${draw}, candidate ${i}`);
      chosen = { input, proposed: [a1, a2] };
    }
  } finally {
    // The test's own run starts the engine afresh, and no brief carries over.
    await _workerInternals.kill();
    BRIEFS.resetForTests();
  }
  assert.ok(chosen, `${draw}: no drawn triple qualified; passed over [${passedOver.join('; ')}]`);
  return { ...chosen, draw, passedOver };
}

try {
  // 2026-10-01: the fixture was ['Cat', 'Dog'] under 'AA'/'type:rime riche',
  // and L1 was asked first only because a one-word line broke the prominence
  // band [2, 7] — which the owner deleted that day (lyric-harness/CLAUDE.md,
  // "AND THE PROMINENCE BAND IS DELETED TOO"). With no band only L2 was
  // briefed, the oak answer did not rhyme with 'Cat', no edit was accepted,
  // and the run stopped instead of being interrupted. Three lines in ONE
  // group under perfect rhyme give two briefed rhyme partners again (L2, L3),
  // dependent and so asked serially; each answer ends on an OFFERED rhyme of
  // 'Cat' (not a modal one, which verify refuses — doctrine 9).
  // superseded: input ['Cat', 'Dog'], scheme 'AA', relation 'type:rime
  // riche', answers ending 'oak' / 'door', accepted prefix [p0, 'Dog'].
  // DRAWN (the owner's rule, 1 Dec 2026), ~~['Cat', 'Dog', 'Sun'] and two
  // typed answers ending 'matte' / 'batt'~~: L1 and both answers are three
  // sung lines drawn by seed whose last words rhyme, each spelled unlike the
  // others from the rime on, from three files (`chooseTriple` above). L2 and
  // L3 stay the one-word placeholders 'Dog' and 'Sun'. A candidate is passed
  // over when the screen finds that L1 rhymes with a placeholder, that two of
  // the three do not rhyme, or that a writing ban refuses a pair, and when a
  // run of the same calls first, before the test's own, rejects an answer only
  // for a flag in PASSABLE. Any other outcome fails, and so does running out.
  const { input, proposed, draw, passedOver } = await chooseTriple();
  console.log(`deferred continuation draw: ${draw}, passed over [${passedOver.join('; ')}]`);
  const first = verdict(
    await call({
      scheme: 'AAA',
      relation: 'class:RHYME',
      draft: input,
      writer: 'interview',
      attempts: 1,
      backtrack: 0,
      max_rounds: 1,
    })
  );
  assert.equal(first.exit_code, 4);
  const state = decodeState(first.state);
  assert.deepEqual(state.input_draft, input);
  assert.equal(state.connector_declarations.relation, 'class:RHYME');
  assert.equal(state.pending.kind, 'propose', 'dependent rhyme partners are asked serially');
  const controller = new AbortController();
  const stopped = verdict(
    await withExecutionContext(
      {
        signal: controller.signal,
        onCheckpoint(record) {
          if (record.status === 'accepted' && !controller.signal.aborted) controller.abort();
        },
      },
      () => call({ state: first.state, answer: proposed[0] })
    )
  );
  assert.equal(stopped.status, 'interrupted');
  assert.equal(
    stopped.checkpoint,
    undefined,
    'interview journals never become kitchen checkpoints'
  );
  assert.ok(stopped.state);
  assert.deepEqual(stopped.final_draft, [input[0], proposed[0], input[2]]);
  assert.deepEqual(decodeState(stopped.state).accepted_lines, stopped.final_draft);
  const resumed = verdict(
    await call({ run_id: stopped.run_id, run_revision: stopped.run_revision })
  );
  assert.equal(resumed.exit_code, 4);
  assert.deepEqual(resumed.final_draft, [input[0], proposed[0], input[2]]);
  const finished = verdict(await call({ state: resumed.state, answer: proposed[1] }));
  assert.deepEqual(finished.final_draft, [input[0], ...proposed]);
  assert.deepEqual(finished.replay_draft, input);
  // Carry an otherwise valid journal near its decoded capacity. Retained
  // metadata cannot be discarded merely because it is expensive to transport.
  const nearLimit = decodeState(first.state);
  // ~~400 * 1024~~ -> 1040 * 1024 since the caps rose 2026-10-04 (1 MiB working
  // cap, 1088 KiB worker limit): still admitted, still too near to answer.
  nearLimit.retained_metadata = 'x'.repeat(1040 * 1024);
  const capacity = verdict(await call({ state: encodeState(nearLimit), answer: proposed[0] }));
  assert.equal(capacity.status, 'journal_capacity');
  assert.match(
    capacity.meaning,
    /Keep this recovery artifact and final_draft.*cannot resume.*independent new_run work/
  );
  assert.match(capacity.report, /accepted draft preserved.*not certified.*Keep the journal/);
  assert.equal(capacity.new_run_required, true);
  assert.equal(capacity.resumable, false);
  assert.equal(capacity.certified, false);
  assert.deepEqual(capacity.final_draft, input, 'unconsumed answer cannot count as accepted');
  const artifact = decodeState(capacity.state);
  assert.equal(artifact.retained_metadata, nearLimit.retained_metadata);
  assert.equal(artifact.pending.answer, proposed[0], 'caller answer survives capacity stop');
  const refused = await call({ state: capacity.state });
  assert.equal(refused.isError, true);
  assert.match(refused.content[0].text, /JOURNAL_CAPACITY.*cannot resume/);
  const exported = await call({ recover_only: true, state: capacity.state });
  assert.notEqual(exported.isError, true);
  const recovered = JSON.parse(exported.content[0].text);
  assert.deepEqual(recovered.final_draft, capacity.final_draft);
  const fresh = verdict(await call({ ...DECL, draft: recovered.final_draft, new_run: true }));
  assert.notEqual(fresh.run_id, capacity.run_id);
  assert.equal(fresh.exit_code, first.exit_code);
  assert.deepEqual(fresh.final_draft, recovered.final_draft);
  console.log(
    'deferred continuation: exact accepted prefix, declaration carry and state-only restart passed'
  );
} finally {
  await Promise.allSettled([client.close(), server.close()]);
  await _workerInternals.kill();
}
