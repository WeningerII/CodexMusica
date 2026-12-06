import test from 'node:test';
import assert from 'node:assert/strict';

test('cacheless kitchen checkpoint normalizes resends without another provider request', async () => {
  const { createServer } = await import('node:http');
  const { once } = await import('node:events');
  const { Client } = await import('@modelcontextprotocol/sdk/client/index.js');
  const { InMemoryTransport } = await import('@modelcontextprotocol/sdk/inMemory.js');
  const { buildServer } = await import('./tools.js');
  const { RUNS, _workerInternals } = await import('./lyric_tools.js');
  const { decodeState } = await import('./state_codec.js');
  const { chooseRhymeAnswers } = await import('./rhyme_answer_fixture.mjs');
  // The four lines and the writer's two answers are drawn by seed and chosen
  // on the real engine (the owner's rule, 1 Dec 2026: no typed writing in
  // tests): the first answer rhymes with L1 and is accepted, the second does
  // not rhyme with L3 and is refused. L1's first two words are joined by a
  // double hyphen, so its last word's token number moves by one from v1 to v2.
  // The chooser judges each candidate under this test's own declarations:
  // group A ties L1's last token, by its v1 number, to L2's end, and that
  // token carries its first dictionary reading as a pinned pronunciation.
  const declare = (l1, { endToken, endPhones }) => ({
    groups: `1.T${endToken.v1},2.end;3.end,4.end`,
    numbering: 'v1',
    pronunciations: [
      {
        line: l1,
        token: endToken.v1,
        word: endToken.word,
        phones: endPhones,
        basis: 'dictionary',
        source: 'test: the drawn end word',
      },
    ],
  });
  const { input, proposals, endPhones, endToken, declared, draw, passedOver } =
    await chooseRhymeAnswers({
      tag: 'pronunciation-checkpoint',
      joinFirstWords: true,
      declare,
      // Group A is bound at L1's token, not its line end, so the end-rhyme
      // floor leaves that pair to its declared anchor and says so on every
      // draft (quality/revise.py).
      declarationNotes: ['FLOOR_LOCUS_SCOPE'],
    });
  console.log(`pronunciation checkpoint draw: ${draw}, passed over [${passedOver.join('; ')}]`);
  let calls = 0;
  const writer = createServer(async (req, res) => {
    for await (const _chunk of req) {
      /* local fixture only */
    }
    const text = proposals[calls++];
    assert(text, 'no extra fixture writer request is authorized');
    res.writeHead(200, { 'content-type': 'application/json' });
    res.end(
      JSON.stringify({
        candidates: [{ content: { parts: [{ text }] }, finishReason: 'STOP' }],
        usageMetadata: { promptTokenCount: 10, candidatesTokenCount: 8, totalTokenCount: 18 },
      })
    );
  });
  writer.listen(0, '127.0.0.1');
  await once(writer, 'listening');
  const env = {
    GEMINI_API_KEY: 'offline-numbering-fixture',
    LYRIC_PROPOSER_MODEL: 'gemini-3.5-flash-lite',
    LYRIC_PROPOSER_API_BASE: `http://127.0.0.1:${writer.address().port}`,
  };
  const previous = Object.fromEntries(Object.keys(env).map((key) => [key, process.env[key]]));
  Object.assign(process.env, env);
  const server = buildServer({ kitchen: true });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await server.connect(a);
  const client = new Client({ name: 'numbering-checkpoint', version: '1' }, { capabilities: {} });
  await client.connect(b);
  const call = (args) =>
    client.callTool({ name: 'lyric_revise', arguments: args }, undefined, { timeout: 120000 });
  const verdict = (result) => {
    assert(!result.isError, JSON.stringify(result));
    return result.content
      .map((b) => {
        try {
          return JSON.parse(b.text);
        } catch {
          return null;
        }
      })
      .find((v) => Number.isInteger(v?.exit_code));
  };
  const original = {
    draft: input,
    ...declared,
    relation: 'class:RHYME',
    writer: 'kitchen',
    attempts: 1,
    backtrack: 0,
    max_rounds: 1,
  };
  try {
    assert.equal(Object.hasOwn(original.pronunciations[0], 'numbering'), false);
    const first = verdict(await call(original));
    // The first answer is accepted and the second is not, so the checkpoint
    // holds a line the loop wrote beside the chosen reading of L1's last word.
    // Without this the file passed once while both answers went the other way.
    assert.deepEqual(
      first.final_draft,
      [original.draft[0], proposals[0], ...original.draft.slice(2)],
      draw
    );
    assert.equal(first.pronunciations[0].token, endToken.v2, draw);
    assert.equal(first.pronunciations[0].numbering, 'v2');
    assert.equal(calls, 2);
    assert(first.checkpoint, JSON.stringify(first));
    assert.deepEqual(
      decodeState(first.checkpoint).connector_declarations.pronunciations,
      original.pronunciations
    );
    RUNS.map.clear();
    await _workerInternals.kill();
    const normalized = {
      checkpoint: first.checkpoint,
      ...first.numbered_mandate,
      pronunciations: first.pronunciations,
    };
    const changedPhones = await call({
      ...normalized,
      // The same reading with its first vowel's stress flipped.
      pronunciations: [
        {
          ...first.pronunciations[0],
          phones: endPhones.map((p, n) =>
            n === endPhones.findIndex((q) => /\d$/.test(q))
              ? p.slice(0, -1) + (p.endsWith('1') ? '0' : '1')
              : p
          ),
        },
      ],
    });
    assert.equal(changedPhones.isError, true);
    const changedOccurrence = await call({ ...normalized, numbering: 'v1' });
    assert.equal(changedOccurrence.isError, true);
    const resumed = verdict(await call(normalized));
    assert.deepEqual(resumed.final_draft, first.final_draft);
    assert.equal(resumed.proposer_calls, 0);
    assert.equal(calls, 2, 'completed checkpoint replay invokes no writer');
    assert.deepEqual(
      decodeState(resumed.checkpoint).connector_declarations.pronunciations,
      original.pronunciations
    );
  } finally {
    await client.close();
    await server.close();
    await _workerInternals.kill();
    await new Promise((resolve) => writer.close(resolve));
    for (const [key, value] of Object.entries(previous)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  }
});
