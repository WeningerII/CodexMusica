// Real local Python grading and authenticated MCP -> agent -> HTTP -> frontend.
// Only the model's choice of tool is stubbed; no report metadata is edited.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { once } from 'node:events';
import express from 'express';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { buildServer } from './tools.js';
import { createChatRouter, CHAT_LIMITS } from './chat.js';
import { LIMITS } from './gemini_agent.js';
import { bindEvidenceContext } from './lyrics_evidence_binding.js';
import { projectDraftText, draftFromText } from './lyric_text.js';
import { drawBatch, dictionaryReadings } from './corpus_lines.mjs';

// The words are drawn by seed from the song collection (the owner's rule,
// 1 Dec 2026: no typed writing in tests): a pair of last words of sung lines
// that rhyme on the dictionary, which the real grade holds to group 1,2, and
// two more words for the rows the projection tests cut. A word is passed over
// unless it is letters only, at least 2 letters, holds no other word taken,
// sits in none, and sits in none of the fixed text these tests write around
// it, so a search for it finds only the place the test put it.
const DRAWN = drawBatch({
  rhyme: {
    n: 24,
    tag: 'lyrics-evidence-binding/rhyme',
    wordPairs: 'rhyme',
    spread: true,
    unlikeSpelling: true,
  },
  // One more sung line, appended after the document to change it.
  extra: { n: 1, tag: 'lyrics-evidence-binding/extra', letters: true, plain: true },
});
const EXTRA_LINE = DRAWN.extra.lines[0]?.line;
assert.ok(
  EXTRA_LINE,
  `PREMISE: a drawn extra line (corpus draw seed ${DRAWN.extra.seed}, tag lyrics-evidence-binding/extra)`
);
const FIXED = `SETUP rhyme groups head VERSE CHORUS SECTION BROKEN inline not a header ${EXTRA_LINE}`;
const READINGS = dictionaryReadings(DRAWN.rhyme.word_pairs.flat());
const WORDS = [];
for (const pair of DRAWN.rhyme.word_pairs) {
  const fits = (w, taken) =>
    /^[a-z]{2,}$/.test(w) &&
    !FIXED.toLowerCase().includes(w) &&
    !taken.some((x) => x.includes(w) || w.includes(x));
  const taken = [...WORDS];
  if (!fits(pair[0], taken) || !fits(pair[1], [...taken, pair[0]])) {
    console.log(`passed over the drawn pair ${JSON.stringify(pair)} (seed ${DRAWN.rhyme.seed})`);
    continue;
  }
  WORDS.push(...pair);
  if (WORDS.length === 4) break;
}
assert.equal(WORDS.length, 4, `four usable drawn words (corpus draw seed ${DRAWN.rhyme.seed})`);
// A and B rhyme; C and D are other words the rows hold.
const [A, B, C, D] = WORDS;
const A_PHONES = READINGS.get(A)[0].split(' ');
const nativeFetch = globalThis.fetch;
function frontend(text) {
  const api = vm.createContext({ uiRegisterPage() {}, TextEncoder });
  for (const path of ['src/lyric-tokens.js', 'src/pages/lyrics.js', 'src/pages/lyrics-evidence.js'])
    vm.runInContext(fs.readFileSync(path, 'utf8'), api);
  api.model = api.lyParse(text);
  const semanticId = vm.runInContext('lyIdentity(model)', api);
  const context = {
    version: 1,
    document: api.lyWriterText(text),
    declarations: api.lyDeclarationsOf(api.model),
    brief: '',
    notes: [],
    binding: { document_sha256: semanticId },
  };
  return { api, context, semanticId };
}
for (const [label, text] of [
  ['plain', `[SETUP — rhyme groups — 1,2]\n${A}\n${B}`],
  [
    'sectioned Unicode repeated words',
    `[SETUP — rhyme groups — 1,2]\n[VERSE]\n  😀 ${A} ${A}  \n\n[CHORUS]\n${B} ${A}\n`,
  ],
])
  test(`real ${label} page binds through HTTP with exact declaration proof`, async () => {
    const f = frontend(text);
    const args = { lines: draftFromText(f.context.document), groups: '1,2' };
    const router = await createChatRouter({
      buildServer,
      Client,
      InMemoryTransport,
      apiKey: 'offline',
      limits: { ...CHAT_LIMITS, perIpPerMinute: 1000, perIpPerHour: 1000 },
      turnLimits: { ...LIMITS, maxSteps: 1, maxTurnMs: 120000 },
    });
    const app = express();
    app.use(express.json({ limit: '2mb' }));
    app.use(router);
    const server = app.listen(0, '127.0.0.1');
    await once(server, 'listening');
    globalThis.fetch = async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        candidates: [
          {
            content: { parts: [{ functionCall: { name: 'lyric_check', args } }] },
            finishReason: 'STOP',
          },
        ],
        usageMetadata: { promptTokenCount: 1, candidatesTokenCount: 1 },
      }),
    });
    try {
      const response = await nativeFetch(`http://127.0.0.1:${server.address().port}/chat`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
          message: 'Review these lyrics',
          task: { domain: 'lyrics', phase: 'edit' },
          lyric_context: f.context,
        }),
      });
      assert.equal(response.status, 200);
      const payload = await response.json();
      const evidence = payload.tools.find(
        (t) => t.name === 'lyric_check'
      )?.schema_instance_evidence;
      assert(evidence?.request_binding, JSON.stringify(payload).slice(0, 5000));
      assert(evidence.records.length > 0);
      const basis = {
        model: f.api.model,
        requestId: 'http-result-request',
        semanticId: f.semanticId,
        readerScheme: 'v2',
        voices: false,
        submittedContext: f.context,
      };
      const binding = f.api.lyRelationBindReport(evidence, basis);
      assert(binding);
      const view = f.api.lyRelationEvidenceView(evidence, {
        requestId: basis.requestId,
        binding,
        document: {
          semanticId: f.semanticId,
          text: f.api.model.text,
          readerScheme: 'v2',
          voices: false,
        },
      });
      assert.equal(view.freshness, 'current');
      assert(view.pairs.some((p) => p.canGo));
      if (label === 'plain') {
        // Each graded word's part sits where the test put it: A opens line 1
        // and B opens line 2. "Some pair can go" alone does not check where
        // an occurrence sits.
        const parts = Object.values(view.occurrences).flatMap((o) => o.parts);
        const at = (w, start) => parts.some((p) => p.text === w && p.start === start);
        assert(at(A, text.indexOf('\n') + 1), JSON.stringify(parts));
        assert(at(B, text.lastIndexOf('\n') + 1), JSON.stringify(parts));
      }
      assert.deepEqual(evidence.request_binding.context, JSON.parse(JSON.stringify(f.context)));
      assert.equal(evidence.request_binding.source_projection.source_text, args.lines.join('\n'));
      for (const mutate of [
        (p) => p.rows.pop(),
        (p) => {
          p.rows.find((r) => r.kind === 'sung').text_start += 1;
        },
        (p) => {
          p.rows.find((r) => r.kind === 'sung').kind = 'section';
        },
        (p) => {
          p.document_sha256 = '0'.repeat(64);
        },
      ]) {
        const bad = structuredClone(evidence);
        mutate(bad.request_binding.source_projection);
        assert.equal(f.api.lyRelationBindReport(bad, basis), null);
      }
      if (label.startsWith('sectioned')) {
        const rows = evidence.request_binding.source_projection.rows;
        assert.equal(rows.filter((r) => r.kind === 'section').length, 2);
        assert.equal(rows.filter((r) => r.kind === 'blank').length, 2);
        const starts = Object.values(view.occurrences)
          .flatMap((o) => o.parts)
          .filter((p) => p.text === A)
          .map((p) => p.start);
        const first = text.indexOf('😀') + 3;
        assert(starts.includes(first), JSON.stringify(starts));
        assert(starts.includes(first + A.length + 1), JSON.stringify(starts));
        for (const o of Object.values(view.occurrences))
          for (const part of o.parts) assert.equal(text.slice(part.start, part.end), part.text);
      }

      for (const declarations of [
        { groups: '1,2.head' },
        {
          groups: '1,2',
          pronunciations: [
            {
              line: 1,
              token: 1,
              word: A,
              phones: A_PHONES,
              basis: 'declared',
              source: 'different reading',
            },
          ],
        },
      ]) {
        const changed = { ...f.context, declarations };
        if (label.startsWith('sectioned')) {
          const negativeResponse = await nativeFetch(
            `http://127.0.0.1:${server.address().port}/chat`,
            {
              method: 'POST',
              headers: { 'content-type': 'application/json' },
              body: JSON.stringify({
                message: 'Review these lyrics',
                task: { domain: 'lyrics', phase: 'edit' },
                lyric_context: changed,
              }),
            }
          );
          assert.equal(negativeResponse.status, 200);
          const negative = await negativeResponse.json();
          const report = negative.tools.find(
            (t) => t.name === 'lyric_check'
          )?.schema_instance_evidence;
          assert(report?.invocation, 'negative still ran the actual authenticated grading tool');
          assert.equal(report.request_binding, undefined);
          assert.equal(
            f.api.lyRelationBindReport(report, { ...basis, submittedContext: changed }),
            null
          );
        }

        assert.equal(bindEvidenceContext(evidence, changed).request_binding, undefined);
        assert.equal(
          f.api.lyRelationBindReport(evidence, { ...basis, submittedContext: changed }),
          null
        );
      }
      const changedModel = f.api.lyParse(text.replace('groups — 1,2', 'groups — 1,2.head'));
      assert.equal(f.api.lyRelationBindReport(evidence, { ...basis, model: changedModel }), null);
      assert.equal(
        f.api.lyRelationBindReport(evidence, { ...basis, submittedContext: undefined }),
        null
      );
      for (const document of [
        f.context.document + '\n' + EXTRA_LINE,
        '[BROKEN\n' + f.context.document,
        f.context.document.slice(0, f.context.document.lastIndexOf(A)) +
          D +
          f.context.document.slice(f.context.document.lastIndexOf(A) + A.length),
      ])
        assert.equal(
          bindEvidenceContext(evidence, { ...f.context, document }).request_binding,
          undefined
        );
      const noInvocation = structuredClone(evidence);
      delete noInvocation.invocation;
      assert.equal(bindEvidenceContext(noInvocation, f.context).request_binding, undefined);
      const finalReport = structuredClone(evidence);
      finalReport.invocation.tool = 'lyric_revise';
      assert.equal(bindEvidenceContext(finalReport, f.context).request_binding, undefined);
    } finally {
      globalThis.fetch = nativeFetch;
      await new Promise((resolve) => server.close(resolve));
    }
  });

test('the projection breaks rows where the tool does: a lone carriage return and the line separators', () => {
  // Bug hunt 2026-11-20, finding 35: the tool now reads these as row breaks,
  // and the projection has to name the same rows or no evidence binds.
  for (const text of [
    `${A}\r${B}`,
    `[VERSE]\r ${A} ${A} \r\r[CHORUS]\r${B}\r`,
    `${A}\u2028  ${B}\u2029${C}`,
    `${A}\r\n${B}\r${C}\n${D}`,
  ]) {
    const projection = projectDraftText(text);
    assert.equal(projection.source_text, draftFromText(text).join('\n'), JSON.stringify(text));
    for (const row of projection.rows) {
      const raw = text.slice(row.start, row.end);
      assert(!/\n|\r(?!$)|[\u2028\u2029]/u.test(raw), JSON.stringify(raw));
      if (row.kind === 'sung') assert.equal(text.slice(row.text_start, row.text_end), raw.trim());
      else assert(row.kind === 'blank' ? !raw.trim() : /^\[[^\]]*\]$/.test(raw.trim()));
    }
  }
  assert.equal(projectDraftText(`${A}\r${B}`).rows.length, 2);
});

test('projection accounts for every row using the existing sung-row convention', () => {
  for (const text of [
    `[VERSE]\n\n ${A} ${A} \n[CHORUS]\n${B}`,
    `😀 ${A}\r\n  \r\n[SECTION]\r\n${B}`,
    `[BROKEN\n${A} [inline]\nnot a header`,
  ]) {
    const projection = projectDraftText(text);
    assert.equal(projection.source_text, draftFromText(text).join('\n'));
    assert.equal(projection.rows.length, text.split('\n').length);
    for (const row of projection.rows) {
      const raw = text.slice(row.start, row.end);
      if (row.kind === 'sung') assert.equal(text.slice(row.text_start, row.text_end), raw.trim());
      else assert(row.kind === 'blank' ? !raw.trim() : /^\[[^\]]*\]$/.test(raw.trim()));
    }
  }
});
