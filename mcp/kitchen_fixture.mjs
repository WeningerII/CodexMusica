// Test helper, not shipped: the kitchen-repair fixture both kitchen tests use
// (test_kitchen_repairs.mjs, test_revise_kitchen_finished.mjs), chosen on the
// real engine from drawn lines.
import assert from 'node:assert/strict';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { buildServer } from './tools.js';
import { BRIEFS, _workerInternals } from './lyric_tools.js';
import { drawBatch } from './corpus_lines.mjs';

// The repaired line is briefed by a genuine violation of the declared relation
// (class:ASSONANCE over groups 1,2): the later line of a violated pair is the
// one asked. DRAWN (the owner's rule, 1 Dec 2026), ~~typed lines~~: L1 and the
// replacement are a drawn pair sharing their vowels, which the screen finds
// assonant with no writing ban and which grades clean as a two-line song; the
// initial L2 is a drawn line whose end word the screen finds in no relation
// with L1's, and whose two-line song with L1 grades on the violation alone.
// Each is the first drawn candidate with its property, chosen on the real
// engine before the test's own run. A candidate is passed over only for a flag in
// PASSABLE beside the ones it is chosen for: a writing ban on its pair, or a
// whole-draft count of small words or repeats, each a property of its own
// words. Each pass-over is printed; any other grade, and running out, fails.
// -> { initial, replacement, draw, passedOver }: `initial` is [L1, L2] with L2
// violating the declared relation, `replacement` the L2 that repairs it.
export async function chooseKitchenRepair() {
  const DRAWN = drawBatch({
    pairs: {
      n: 12,
      tag: 'kitchen-repairs/pairs',
      pairs: 'assonance',
      words: '4-8',
      plain: true,
      spread: true,
      unlikeSpelling: true,
    },
    lines: {
      n: 24,
      tag: 'kitchen-repairs/lines',
      words: '4-8',
      plain: true,
      readable: true,
      keyed: true,
    },
  });
  const DRAW = `corpus draw seed ${DRAWN.pairs.seed}`;
  const PASSABLE = new Set([
    'MODAL_RHYME',
    'HOMEOTELEUTON',
    'FUNCTION_WORD_HEAVY',
    'LEXICAL_MONOTONY',
  ]);
  const flagCodes = (v) =>
    (v.findings || []).filter((f) => f.severity === 'flag').map((f) => f.code);
  const passable = (v, about = []) => {
    const codes = flagCodes(v);
    const extra = codes.filter((code) => !about.includes(code));
    return (
      v.certified === true &&
      about.every((code) => codes.includes(code)) &&
      extra.length > 0 &&
      extra.every((code) => PASSABLE.has(code))
    );
  };
  const endWord = (line) =>
    line
      .match(/[A-Za-z]+(?:'[A-Za-z]+)*/g)
      .at(-1)
      .toLowerCase();
  const engineServer = buildServer({ task: { domain: 'lyrics' } });
  const [engineEnd, clientEnd] = InMemoryTransport.createLinkedPair();
  await engineServer.connect(engineEnd);
  const engine = new Client({ name: 'kitchen-repairs-draw', version: '1' }, { capabilities: {} });
  await engine.connect(clientEnd);
  const screen = async (words) =>
    JSON.parse(
      (
        await engine.callTool(
          { name: 'lyric_screen', arguments: { words, relation: 'class:ASSONANCE' } },
          undefined,
          { timeout: 120000 }
        )
      ).content.at(-1).text
    ).pairs;
  const screened = (pairs, x, y) => {
    const hit = pairs.find((p) => (p.a === x && p.b === y) || (p.a === y && p.b === x));
    assert.ok(hit, `the screen lists the drawn pair ${x}/${y} (${DRAW})`);
    return hit;
  };
  const grade = async (draft) => {
    const result = await engine.callTool(
      {
        name: 'lyric_revise',
        arguments: {
          draft,
          groups: '1,2',
          relation: 'class:ASSONANCE',
          writer: 'interview',
          attempts: 0,
          backtrack: 0,
          max_rounds: 1,
        },
      },
      undefined,
      { timeout: 120000 }
    );
    for (const block of result.content) {
      try {
        const v = JSON.parse(block.text);
        if (Number.isInteger(v.exit_code)) return v;
      } catch {
        /* human brief */
      }
    }
    assert.fail(JSON.stringify(result));
  };
  const passedOver = [];
  let initial = null;
  let replacement = null;
  for (let at = 0; at < DRAWN.pairs.pairs.length && !initial; at += 6) {
    const chunk = DRAWN.pairs.pairs.slice(at, at + 6);
    const pairHits = await screen(chunk.flatMap(([a, b]) => [endWord(a), endWord(b)]));
    for (const [k, [first, partner]] of chunk.entries()) {
      const index = at + k;
      const hit = screened(pairHits, endWord(first), endWord(partner));
      assert.equal(hit.named, true, `drawn pair ${index} is assonant to the screen (${DRAW})`);
      if (hit.codes.length > 0) {
        passedOver.push(`pair ${index}: ${hit.codes.join('+')}`);
        continue;
      }
      const clean = await grade([first, partner]);
      if (clean.exit_code !== 0) {
        assert.ok(
          passable(clean),
          `drawn pair ${index} grades exit ${clean.exit_code} with ` +
            `${JSON.stringify(flagCodes(clean))}: only a flag in PASSABLE may pass it over (${DRAW})`
        );
        passedOver.push(`pair ${index}: ${flagCodes(clean).join('+')}`);
        continue;
      }
      const firstEnd = endWord(first);
      const spares = [
        ...new Map(
          DRAWN.lines.lines
            .map((d) => d.line)
            .filter((line) => ![firstEnd, endWord(partner)].includes(endWord(line)))
            .map((line) => [endWord(line), line])
        ).values(),
      ].slice(0, 11);
      const spareHits = await screen([firstEnd, ...spares.map(endWord)]);
      for (const [j, spare] of spares.entries()) {
        const near = screened(spareHits, firstEnd, endWord(spare));
        if (near.refused || near.relations.length > 0 || near.coarse_relations.length > 0) {
          passedOver.push(
            `line ${j}: ${near.refused ? 'the screen cannot place the pair' : 'the screen finds a relation'}`
          );
          continue;
        }
        const broken = await grade([first, spare]);
        const codes = flagCodes(broken);
        if (
          broken.certified === true &&
          codes.length > 0 &&
          codes.every((code) => code === 'SCHEME_VIOLATION')
        ) {
          initial = [first, spare];
          replacement = partner;
          break;
        }
        assert.ok(
          passable(broken, ['SCHEME_VIOLATION']),
          `drawn line ${j} after pair ${index}'s first line grades exit ${broken.exit_code} with ` +
            `${JSON.stringify(codes)}: only a flag in PASSABLE beside the violation may pass it over (${DRAW})`
        );
        passedOver.push(`line ${j}: ${codes.join('+')}`);
      }
      assert.ok(initial, `no drawn line breaks pair ${index}'s first line alone (${DRAW})`);
      break;
    }
  }
  assert.ok(
    initial,
    `no drawn pair grades clean (${DRAW}, passed over [${passedOver.join('; ')}])`
  );
  await engine.close();
  await engineServer.close();
  // The test's own run starts the engine afresh, so its worker sees the
  // localhost writer the test configures, and no brief from the choice above
  // carries over.
  await _workerInternals.kill();
  BRIEFS.resetForTests();
  return { initial, replacement, draw: DRAW, passedOver };
}
