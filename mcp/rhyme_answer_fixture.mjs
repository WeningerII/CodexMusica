// Test helper, not shipped: the four-line kitchen fixture that
// test_lyric_state.mjs and test_pronunciation_checkpoint.mjs share, drawn by
// seed from the song collection (the owner's rule, 1 Dec 2026: no typed
// writing in tests) and chosen on the real engine.
//
// Under AABB (or the calling test's own declaration of the same two pairs,
// see `declare` below) and class:RHYME, L2 does not rhyme with L1 and L4 does
// not rhyme with L3, so the run asks about L2 and L4 together. The writer's
// first answer (for L2) rhymes with L1 and is accepted; its second (for L4)
// does not rhyme with L3 and is rejected, so L4 stays open. L1 and the first
// answer are a drawn rhyme pair, the partner drawn evenly over the words that
// rhyme and spelled unlike the first from the rime on; the other lines are
// drawn lines that are readable and keyed.
//
// A candidate is passed over when the screen finds that a pair which must not
// rhyme does, or that L1 and the answer do not, or that a writing ban refuses
// them; when the engine rejects the first answer only for a flag in PASSABLE
// (a writing ban, or a whole-draft count of small words or repeats); and when
// the draft before the second answer carries anything besides group B's
// violation (and the notes the declarations raise on every draft), which
// that answer could clear by accident (see below).
// Each is a property of the candidate's own words, and each pass-over is
// returned for printing. Any other outcome fails, and so does running out.
import assert from 'node:assert/strict';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { buildServer } from './tools.js';
import { BRIEFS, _workerInternals } from './lyric_tools.js';
import { drawBatch, joinFirstWords as joinFirst } from './corpus_lines.mjs';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const PASSABLE = new Set([
  'MODAL_RHYME',
  'HOMEOTELEUTON',
  'FUNCTION_WORD_HEAVY',
  'LEXICAL_MONOTONY',
]);
const WORD = /[A-Za-z]+(?:'[A-Za-z]+)*/g;
const endWord = (line) => line.match(WORD).at(-1).toLowerCase();
// The word's first reading in the staged dictionary the drawing tool reads.
const HARNESS = fileURLToPath(new URL('../lyric-harness/', import.meta.url));
const phonesOf = (word) =>
  execFileSync(
    'python3',
    [
      '-B',
      '-c',
      'import sys; sys.path.insert(0, "."); from quality import corpus_lines as CL; ' +
        'print(" ".join(CL.cmudict().get(sys.argv[1], ())))',
      word,
    ],
    { cwd: HARNESS, encoding: 'utf8' }
  )
    .trim()
    .split(' ')
    .filter(Boolean);
// The line's sung tokens under each numbering, as the engine cuts them.
const tokensOf = (line) =>
  JSON.parse(
    execFileSync(
      'python3',
      [
        '-B',
        '-c',
        'import sys, json; sys.path.insert(0, "."); from lyric_harness import line_tokens; ' +
          'print(json.dumps([line_tokens(sys.argv[1], scheme=s) for s in ("v1", "v2")]))',
        line,
      ],
      { cwd: HARNESS, encoding: 'utf8' }
    )
  );

// -> { input: [L1, L2, L3, L4], proposals: [accepted, rejected], endPhones,
// endToken, declared, draw, passedOver }. With `joinFirstWords`, L1's first
// two words are joined by a double hyphen, which numbering v1 counts as one
// token and v2 as two. `endPhones` is the first dictionary reading of L1's last word, and
// `endToken` is { word, v1, v2 }: that word as v1 prints it and its token
// number under each numbering.
//
// `declare(L1, { endToken, endPhones })` returns the fields that declare the
// draft's rhyme structure, the calling test's own: its scheme, or its groups,
// numbering and pinned readings. Every grade and run here sends them, so a
// candidate is judged under the declarations the test itself makes, and the
// result carries them as `declared`. The default is the AABB scheme above.
// `declarationNotes` names the notes those declarations raise on every draft
// whatever its words (a pair bound at a token anchor raises FLOOR_LOCUS_SCOPE).
// Each must be present in the grade of the draft before the second answer;
// it is the declaration's, so no answer can clear it, and it is neither
// counted against a candidate nor a reason to pass one over.
export async function chooseRhymeAnswers({
  tag,
  joinFirstWords = false,
  declare = () => ({ scheme: 'AABB' }),
  declarationNotes = [],
}) {
  const DRAWN = drawBatch({
    pairs: {
      n: 12,
      tag: `${tag}/pairs`,
      pairs: 'rhyme',
      words: joinFirstWords ? '4-8' : '3-8',
      plain: true,
      spread: true,
      unlikeSpelling: true,
    },
    lines: { n: 48, tag: `${tag}/lines`, words: '3-8', plain: true, readable: true, keyed: true },
  });
  const draw = `corpus draw seed ${DRAWN.pairs.seed}`;
  const lines = DRAWN.lines.lines.map((d) => d.line);
  const server = buildServer({ task: { domain: 'lyrics' } });
  const [serverEnd, clientEnd] = InMemoryTransport.createLinkedPair();
  await server.connect(serverEnd);
  const client = new Client({ name: `${tag}-draw`, version: '1' }, { capabilities: {} });
  await client.connect(clientEnd);
  const tool = async (name, args) =>
    client.callTool({ name, arguments: args }, undefined, { timeout: 120000 });
  const verdict = (result) => {
    for (const block of result.content) {
      try {
        const v = JSON.parse(block.text);
        if (Number.isInteger(v.exit_code)) return v;
      } catch {
        /* human brief */
      }
    }
    return assert.fail(JSON.stringify(result).slice(0, 2000));
  };
  // A grade of a draft alone, as a fresh run: the brief ledger would
  // otherwise refuse a draft that puts back a line the loop replaced.
  const grade = async (draft, declared) => {
    BRIEFS.resetForTests();
    return verdict(
      await tool('lyric_revise', {
        draft,
        ...declared,
        relation: 'class:RHYME',
        writer: 'interview',
        attempts: 0,
        backtrack: 0,
        max_rounds: 1,
      })
    );
  };
  const keys = (v) => (v.findings || []).map((f) => `${f.severity}:${f.code}`);
  const violations = (v, label) =>
    (v.findings || []).filter(
      (f) => f.code === 'SCHEME_VIOLATION' && (f.groups || []).includes(label)
    );
  const passedOver = [];
  let chosen = null;
  try {
    for (let i = 0; i < DRAWN.pairs.pairs.length && !chosen; i++) {
      const [lead, partner] = DRAWN.pairs.pairs[i];
      const l1 = joinFirstWords ? joinFirst(lead).joined : lead;
      const [l2, l3, l4, rejected] = lines.slice(4 * i, 4 * i + 4);
      const ends = [l1, l2, l3, l4, partner, rejected].map(endWord);
      if (new Set(ends).size < ends.length) {
        passedOver.push(`${i}: two lines share an end word`);
        continue;
      }
      const [v1, v2] = tokensOf(l1);
      const endToken = { word: v1.at(-1), v1: v1.length, v2: v2.length };
      if (
        joinFirstWords &&
        (endToken.v2 !== endToken.v1 + 1 || endToken.word.toLowerCase() !== ends[0])
      ) {
        passedOver.push(
          `${i}: L1's tokens are ${JSON.stringify(v1)} under v1, ${JSON.stringify(v2)} under v2`
        );
        continue;
      }
      const screened = JSON.parse(
        (await tool('lyric_screen', { words: ends, relation: 'class:RHYME' })).content.at(-1).text
      ).pairs;
      const pairOf = (x, y) =>
        screened.find((p) => (p.a === x && p.b === y) || (p.a === y && p.b === x));
      const [e1, e2, e3, e4, eP, eR] = ends;
      const must = [
        [e1, e2, false],
        [e3, e4, false],
        [e3, eR, false],
        [e1, eP, true],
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
      // The draft as it stands when the second answer is judged, graded
      // alone, must carry group B's scheme violation and nothing else. The
      // loop counts any finding that goes away as a fix, a note included
      // (quality/revise.py verify(): fixed = set(gone) - broken), so an
      // answer that leaves group B unmet would be accepted for clearing a
      // note or another flag. That is a known engine defect waiting on the
      // owner's ruling; until then a draft that carries anything else is
      // passed over, before any answer is sent.
      const endPhones = phonesOf(e1);
      const declared = declare(l1, { endToken, endPhones });
      const beforeGrade = await grade([l1, partner, l3, l4], declared);
      // The screen finds L1 and the first answer a rhyme that no ban
      // refuses, so group A is met in this draft. A violation there under the
      // test's own declarations is not a property of the candidate's words,
      // and it is not passed over: it is an engine finding for the owner. A
      // `basis: dictionary` pin is accepted only when it is on the engine's
      // own menu of readings for the word (quality/pronunciation.py
      // validate_choices). At seed 8 Blair's menu is B L EA1 R, B L EA1 and
      // B L EH1 R, and Ayre's is EA1 R, EA1 and EH1 R. Blair pinned to
      // B L EH1 R misses Ayre (score 0.902); pinned to B L EA1 R, or
      // unpinned, it rhymes, at a token coordinate and at the line's end
      // alike.
      const pins = (declared.pronunciations || []).map((p) => `${p.word} ${p.phones.join(' ')}`);
      assert.deepEqual(
        violations(beforeGrade, 'A'),
        [],
        `${draw}, candidate ${i} (passed over before it: [${passedOver.join('; ')}]): the ` +
          `screen finds ${e1}/${eP} a rhyme no ban refuses, but under the test's declarations ` +
          `${JSON.stringify(declared)} the grade reports group A violated. ` +
          (pins.length
            ? `This is the owner's finding: a pin of a reading on the engine's own menu ` +
              `(${pins.join('; ')}) parts a pair the screen finds a rhyme. `
            : `The screen and the grade disagree, which is an engine finding for the owner. `) +
          `It is not passed over`
      );
      const graded = keys(beforeGrade);
      for (const code of declarationNotes) {
        assert.ok(
          graded.includes(`note:${code}`),
          `${draw}, candidate ${i}: the test's declarations raise ${code} on every draft: ` +
            JSON.stringify(graded)
        );
      }
      const before = graded.filter((k) => !declarationNotes.includes(k.replace(/^note:/, '')));
      const extra = before.filter((k) => k !== 'flag:SCHEME_VIOLATION');
      if (extra.length) {
        assert.ok(
          before.length - extra.length === 1 &&
            extra.every(
              (k) =>
                k.startsWith('note:') ||
                (k.startsWith('flag:') && PASSABLE.has(k.slice('flag:'.length)))
            ),
          `${draw}, candidate ${i}: before the second answer the draft may carry only group B's ` +
            `violation, notes and flags in PASSABLE: ${JSON.stringify(before)}`
        );
        passedOver.push(`${i}: before the second answer the draft also carries ${extra.join('+')}`);
        continue;
      }
      assert.deepEqual(before, ['flag:SCHEME_VIOLATION'], `${draw}, candidate ${i}`);
      BRIEFS.resetForTests();
      const input = [l1, l2, l3, l4];
      const first = verdict(
        await tool('lyric_revise', {
          draft: input,
          ...declared,
          relation: 'class:RHYME',
          writer: 'interview',
          attempts: 1,
          backtrack: 0,
          max_rounds: 1,
        })
      );
      assert.equal(
        first.asked?.kind,
        'propose_batch',
        `${draw}, candidate ${i}: the run asks about L2 and L4 together: ${JSON.stringify(first.asked)}`
      );
      assert.deepEqual(first.asked.lines, [2, 4], `${draw}, candidate ${i}`);
      const second = verdict(
        await tool('lyric_revise', {
          run_id: first.run_id,
          run_revision: first.run_revision,
          answers: [
            { line: 2, text: partner },
            { line: 4, text: rejected },
          ],
        })
      );
      const rowOf = (line) =>
        (Array.isArray(second.folded) ? second.folded : []).find(
          (row) => row.kind === 'propose' && row.line === line
        );
      if (rowOf(2)?.verdict !== 'accepted') {
        const codes = [
          ...new Set((rowOf(2)?.reasons || []).join(' ').match(/\b[A-Z][A-Z_]{3,}\b/g) || []),
        ];
        assert.ok(
          codes.length > 0 && codes.every((code) => PASSABLE.has(code)),
          `${draw}, candidate ${i}: the first answer may be passed over only for a flag in ` +
            `PASSABLE: ${JSON.stringify(second.folded)}`
        );
        passedOver.push(`${i}: the first answer is rejected for ${codes.join('+')}`);
        continue;
      }
      assert.equal(
        rowOf(4)?.verdict,
        'rejected',
        `${draw}, candidate ${i}: the second answer is rejected: ${JSON.stringify(second.folded)}`
      );
      assert.deepEqual(second.final_draft, [l1, partner, l3, l4], `${draw}, candidate ${i}`);
      chosen = { input, proposals: [partner, rejected], endPhones, endToken, declared };
    }
  } finally {
    await client.close();
    await server.close();
    // The test's own run starts the engine afresh, so its worker sees the
    // localhost writer the test configures, and no brief carries over.
    await _workerInternals.kill();
    BRIEFS.resetForTests();
  }
  assert.ok(
    chosen,
    `no drawn candidate qualifies (${draw}, passed over [${passedOver.join('; ')}])`
  );
  return { ...chosen, draw, passedOver };
}
