import assert from 'node:assert/strict';
import test from 'node:test';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import os from 'node:os';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { buildServer } from './tools.js';
import {
  _workerInternals,
  _verdictInternals,
  RUNS,
  PLAN_FORMS,
  TYPE_POSITIONS,
  LYRIC_TOOL_SCHEMAS,
  KITCHEN_REVISE_SCHEMA,
} from './lyric_tools.js';
import {
  FORM_ROWS,
  LINES_FLOOR,
  PLAN_FIELDS,
  READING_FIELDS,
  STATEABLE,
  statementsOf,
} from './lyric_workflow.js';
import { runRefusal } from './run_store.js';
import { buildSurface, declarationsFor } from './gemini_agent.js';
import { instructionsForTask } from './task_contract.js';
import { toGeminiDeclarations } from './gemini_tools.js';
import { draftFromText, normalizeDraftLines } from './lyric_text.js';
import { anyReadingShares, dictionaryReadings, drawBatch, drawLines } from './corpus_lines.mjs';

// The partner word the refused-word checks pair with is drawn by seed from the
// song collection (the owner's rule, 1 Dec 2026: no typed writing in tests):
// the last word of a sung line that the dictionary can read.
const PARTNER = drawLines({ n: 1, tag: 'high-report/partner', keyed: true, letters: true }).lines[0]
  .last_word;

const HARNESS = new URL('../lyric-harness/', import.meta.url).pathname;

// The lines and words the report tests send are drawn by seed from the song
// collection (the owner's rule, 1 Dec 2026: no typed writing in tests). A test
// that needs a property of its words says which; a draw without it is passed
// over, and each pass-over is printed. A pair is also passed over when the
// screen finds codes on it other than the ones its test is about, and a draft
// when the floor, which no group changes, already flags its lines.
const HR = drawBatch({
  apparatus: { n: 4, tag: 'high-report/apparatus', words: '3-7', plain: true, readable: true },
  heads: { n: 400, tag: 'high-report/heads', words: '4-8', plain: true, readable: true },
  paste: { n: 4, tag: 'high-report/paste', words: '3-8', plain: true, readable: true },
  likeHeads: { n: 6, tag: 'high-report/like-heads', wordPairs: 'rhyme', likeSpelling: true },
  likeEnds: {
    n: 6,
    tag: 'high-report/like-ends',
    pairs: 'rhyme',
    likeSpelling: true,
    words: '4-8',
    plain: true,
  },
  cleanHeads: {
    n: 8,
    tag: 'high-report/clean-heads',
    wordPairs: 'rhyme',
    unlikeSpelling: true,
    spread: true,
  },
  rhymes: { n: 80, tag: 'high-report/rhymes', wordPairs: 'rhyme', spread: true },
  rest: { n: 40, tag: 'high-report/rest', words: '3-6', plain: true, readable: true },
  revise: {
    n: 40,
    tag: 'high-report/revise',
    words: '4-8',
    plain: true,
    readable: true,
    keyed: true,
  },
});
const HR_LINES = (key) => HR[key].lines.map((d) => d.line);
const HR_PASSED = [];
const passOver = (why) => {
  HR_PASSED.push(why);
  console.log(`high-report draw (seed ${HR.heads.seed}) passed over: ${why}`);
};
// Two drawn lines that begin on the same word, spelled the same.
const SAME_HEADS = (() => {
  const seen = new Map();
  const out = [];
  for (const line of HR_LINES('heads')) {
    const head = line.split(' ')[0];
    if (seen.has(head)) {
      out.push([seen.get(head), line]);
      seen.delete(head);
      if (out.length === 2) break;
    } else seen.set(head, line);
  }
  assert.equal(out.length, 2, `two pairs of drawn lines on one head word (seed ${HR.heads.seed})`);
  return out;
})();
const WORD_RE = /[A-Za-z]+(?:'[A-Za-z]+)*/g;
const endWordOf = (line) => line.match(WORD_RE).at(-1).toLowerCase();
// Each word's dictionary readings, from the staged dictionary.
const READINGS = (() => {
  const want = new Set([
    ...HR.rhymes.word_pairs.flat(),
    ...HR.likeEnds.pairs.flat().map(endWordOf),
  ]);
  const out = new Map();
  const text = readFileSync(new URL('cmudict.dict', `file://${HARNESS}`), 'utf8');
  for (const row of text.split('\n')) {
    const [head, ...phones] = row.split(' ');
    const word = head?.replace(/\(\d+\)$/, '');
    if (!want.has(word)) continue;
    if (!out.has(word)) out.set(word, []);
    out.get(word).push(phones);
  }
  return out;
})();
// A rhyme pair whose words each have one reading, ending on a stressed
// vowel that is not r-coloured (open) or on a consonant (closed).
const rhymePairEnding = (open) =>
  HR.rhymes.word_pairs.find((pair) =>
    pair.every((w) => {
      const r = READINGS.get(w);
      if (r?.length !== 1) return false;
      const last = r[0].at(-1);
      return open ? /^(?!ER)[A-Z]+[12]$/.test(last) : !/\d$/.test(last);
    })
  );
// A masculine rhyme pair, the last syllable stressed in both words (each
// with one reading): two one-syllable words, or (`mono` false) a pair with a
// longer word in it.
const masculinePair = (mono) =>
  HR.rhymes.word_pairs.find((pair) => {
    const readings = pair.map((w) => READINGS.get(w));
    if (!readings.every((r) => r?.length === 1)) return false;
    const vowels = readings.map((r) => r[0].filter((ph) => /\d$/.test(ph)));
    if (!vowels.every((v) => v.at(-1).endsWith('1'))) return false;
    return mono ? vowels.every((v) => v.length === 1) : vowels.some((v) => v.length > 1);
  });
const rimeOfPhones = (phones) => {
  const at = phones.findLastIndex((ph) => /[12]$/.test(ph));
  return phones.slice(Math.max(at, 0)).join(' ').replace(/[12]/g, '1');
};

async function connect(options) {
  const server = buildServer(options);
  const client = new Client(
    { name: 'high-report-regressions', version: '1' },
    { capabilities: {} }
  );
  const [a, b] = InMemoryTransport.createLinkedPair();
  await Promise.all([client.connect(a), server.connect(b)]);
  return { server, client };
}

function verdictIn(response) {
  return response.content
    .map((block) => {
      try {
        return JSON.parse(block.text);
      } catch {
        return null;
      }
    })
    .find((value) => typeof value?.exit_code === 'number');
}

// Diagnostic only: preserve the SDK deadline and every assertion. Linux's
// scheduler counters separate CPU execution from time runnable but not scheduled.
async function measureReviseRequest(call) {
  if (process.platform !== 'linux') return call();
  const started = performance.now();
  const workerPidAtStart = _workerInternals.pid();
  const nodeCpuAtStart = process.cpuUsage();
  const kernelValue = (file) => {
    try {
      return readFileSync(file, 'utf8').trim();
    } catch {
      return null;
    }
  };
  const schedulerStatsEnabled = kernelValue('/proc/sys/kernel/sched_schedstats');
  const cgroupCpuBefore = kernelValue('/sys/fs/cgroup/cpu.stat');
  const samples = new Map();
  let samplingError;
  const sample = () => {
    const pid = _workerInternals.pid();
    if (!pid) return;
    try {
      const [cpuNs, queueNs, slices] = readFileSync(`/proc/${pid}/schedstat`, 'utf8')
        .trim()
        .split(/\s+/)
        .map(Number);
      const point = { elapsedMs: performance.now() - started, cpuNs, queueNs, slices };
      const row = samples.get(pid);
      if (row) row.last = point;
      else samples.set(pid, { first: point, last: point });
    } catch (error) {
      samplingError = error.code || error.name;
    }
  };
  sample();
  const timer = setInterval(sample, 100);
  try {
    return await call();
  } finally {
    clearInterval(timer);
    sample();
    const nodeCpu = process.cpuUsage(nodeCpuAtStart);
    console.error(
      'REVISE_REQUEST_TIMING ' +
        JSON.stringify({
          wallMs: performance.now() - started,
          workerPidAtStart,
          nodeCpuMs: (nodeCpu.user + nodeCpu.system) / 1000,
          schedulerStatsEnabled,
          cgroupCpuMax: kernelValue('/sys/fs/cgroup/cpu.max'),
          cgroupCpuBefore,
          cgroupCpuAfter: kernelValue('/sys/fs/cgroup/cpu.stat'),
          pythonHashSeed: process.env.PYTHONHASHSEED ?? null,
          cpuModel: os.cpus()[0]?.model,
          logicalCpus: os.cpus().length,
          loadAverage: os.loadavg(),
          samplingError,
          workers: [...samples].map(([pid, row]) => ({
            pid,
            firstSampleMs: row.first.elapsedMs,
            lastSampleMs: row.last.elapsedMs,
            cpuBeforeFirstSampleMs: row.first.cpuNs / 1e6,
            cpuMs: (row.last.cpuNs - row.first.cpuNs) / 1e6,
            runnableWaitMs: (row.last.queueNs - row.first.queueNs) / 1e6,
            slices: row.last.slices - row.first.slices,
          })),
        })
    );
  }
}

function caller(client) {
  return async function call(name, args) {
    const response = await client.callTool({ name, arguments: args }, undefined, {
      timeout: 120000,
    });
    assert.ok(!response.isError, JSON.stringify(response));
    const result = verdictIn(response);
    assert.ok(result, JSON.stringify(response));
    assert.notEqual(result.exit_code, 1, JSON.stringify(result));
    return result;
  };
}

test('real MCP preserves draft coordinates and uses the placed-return judge', async () => {
  const { server, client } = await connect({ task: { domain: 'lyrics' } });
  const call = caller(client);
  try {
    const [A0, A1, A2, A3] = HR_LINES('apparatus');
    const lines = [`#1 ${A0}`, A1, `[Chorus] ${A2}`, `--- ${A3}`];
    const checked = await call('lyric_check', {
      lines,
      groups: '1,4',
      relation: 'class:ASSONANCE',
    });
    assert.deepEqual(checked.final_draft, lines);
    const verified = await call('lyric_verify', {
      before: lines,
      after: lines,
      groups: '1,4',
      relation: 'class:ASSONANCE',
    });
    assert.doesNotMatch(verified.report, /outside 1\.\.3|outside 1\.\.1/);
    // lyric_recover reads a paste AS PASTED (#665, the owner's decision of
    // 4 Dec, point 3): a row opening on # is sung, a [Chorus] label in front
    // of words is not sung and the rest of its row is, and a --- rule is set
    // aside — listed in set_aside, never silently. `lines` says exactly which
    // lines the recovered mandate numbers. ~~1 counted line, set aside rows
    // 1, 3 and 4~~ while recover read a paste as the collection's source
    // format, which dropped every # and [ row whole (fix-list item r12).
    const recovered = await call('lyric_recover', { lines, placements: 'head' });
    assert.match(recovered.report, /total_lines\s+\[counted\] 3/);
    assert.deepEqual(recovered.lines, [`#1 ${A0}`, A1, A2]);
    assert.deepEqual(
      recovered.set_aside.map((row) => row.row),
      [4]
    );
    const placed = await call('lyric_check', {
      lines: [SAME_HEADS[0][0], HR_LINES('rest')[0], SAME_HEADS[0][1]],
      groups: '1,2',
      relation: 'class:ASSONANCE',
      returns: '1.head,3.head',
    });
    assert.doesNotMatch(placed.report, /RETURN_NOT_VERBATIM/);
  } finally {
    _workerInternals.kill();
    await client.close();
    await server.close();
  }
});

// The lyric_plan `lines` ceiling, as published in the tool schema.
const PUBLISHED_MAX_LINES = () => LYRIC_TOOL_SCHEMAS.lyric_plan.lines.unwrap().maxValue;
// ── The connector audit's lyric findings, each held by a check ─────────────

test('planning instructions distinguish drawn schema relations from unplanned undeclared groups', async () => {
  // Independent mechanical contract: a planned group has an obligation even
  // when the user declares none. ~~An explicit schema or coarse relation
  // wins.~~ Since 2026-12-07 no one rhyme kind is stated for a whole song
  // (owner's ruling, "Remove the setting"): the planner refuses one, and every
  // planned group's kind is drawn. With no shape named, the plan is the
  // catalog shape its seed draws. Four lines is this test's declared input,
  // not a proposed default length.
  const out = JSON.parse(
    execFileSync(
      'python3',
      [
        '-c',
        'import json\n' +
          'from quality.plan import make_plan, PlanRefused\n' +
          'def refused(r):\n' +
          '    try:\n' +
          '        make_plan(7, lines=4, relation=r)\n' +
          '    except PlanRefused as e:\n' +
          '        return str(e)\n' +
          '    return None\n' +
          'print(json.dumps({"plan": make_plan(7, lines=4), "refused": ' +
          '[refused(r) for r in ["schema:perfect rhyme", "class:ASSONANCE"]]}))',
      ],
      { cwd: HARNESS, encoding: 'utf8' }
    )
  );
  const { plan } = out;
  const groups = plan.groups.split(';').filter(Boolean);
  const relations = Object.values(plan.relations);
  assert(groups.length > 0, 'exercise actual planned groups');
  assert.equal(relations.length, groups.length, 'every planned group has a relation');
  assert.equal(plan.total_lines, 4, 'preserve the explicit length');
  // The request records what was sent, no shape; the contract the seed drew
  // sits beside the draw (2026-12-08).
  assert.equal(plan.request.song_form, undefined, 'no shape was sent');
  assert.equal(
    plan.choices.drawn_shape.contract.id,
    plan.choices.drawn_shape.id,
    'the seed-drawn shape'
  );
  assert.equal(plan.relation, '', 'no song-wide relation was declared');
  for (const relation of relations) assert.match(relation, /^schema:/, 'draw schemas, not classes');
  for (const message of out.refused)
    assert.match(message ?? '', /^a song plan takes no single rhyme kind for the whole song/);
  for (const kitchen of [false, true]) {
    const { client, server } = await connect({ kitchen });
    try {
      // The same live handshake feeds external MCP callers and the website's
      // buildSurface -> instructionsForTask path. No model call is needed.
      const surface = await buildSurface(client);
      for (const text of [
        client.getInstructions(),
        instructionsForTask(surface.instructions, 'lyrics'),
      ]) {
        assert.match(
          text,
          /Each planned group carries one declared relation or drawn registry schema/
        );
        assert.match(text, /Planning draws no coarse relation/);
        assert.match(
          text,
          /A group graded without a plan, with neither a declared song-wide relation nor a group_types entry for that group, is judged against every coarse relation and every registry schema/
        );
        assert.doesNotMatch(text, /planning draws none/i);
      }
    } finally {
      await client.close();
      await server.close();
    }
  }
});

// The published text states numbers and enumerates vocabularies the harness
// owns; each is compared with the harness itself, so a moved value fails here
// rather than leaving the text stale.
test('published capacities and vocabularies match the harness they describe', () => {
  const read = JSON.parse(
    execFileSync(
      'python3',
      [
        '-c',
        'import json\n' +
          'from quality import plan, rhyme_types\n' +
          'print(json.dumps({"max_lines": plan.ENVELOPE["total_lines"][1], ' +
          '"min_lines": plan.ENVELOPE["total_lines"][0], ' +
          '"forms": list(plan.PLAN_FORMS), "positions": list(rhyme_types.POSITION), ' +
          '"form_rows": [{"form": f, "requires": sorted(plan.FORM_REQUIRES.get(f, ())), ' +
          '"recurs": sorted(plan.FORM_RECURS.get(f, ())), ' +
          '"min_lines": min(plan.fillable_line_counts(f))} for f in plan.PLAN_FORMS], ' +
          '"measures": sorted(plan.SWEEP_MEASURES), "roster": sorted(plan.GENERATOR_ROSTER), ' +
          '"sets": sorted(plan.SWEEP_SETS), "orders": sorted(plan.SWEEP_ORDERS)}))',
      ],
      { cwd: HARNESS, encoding: 'utf8' }
    )
  );
  // The 31-line writing cap is deleted (owner ruling 2026-09-28): the
  // published ceiling is the planner's own envelope, nothing narrower.
  assert.equal(PUBLISHED_MAX_LINES(), read.max_lines, 'the planner envelope');
  assert.deepEqual(PLAN_FORMS, read.forms, 'the planner forms');
  assert.deepEqual(TYPE_POSITIONS, read.positions, 'the rhyme-type positions');
  // Stage 3: the form rows the sweep refusal and `form` are built from, the
  // length floor, and every want name a STATEABLE row reads (a name ending
  // `.*` stands for that name with each function the planner can draw).
  assert.deepEqual(
    FORM_ROWS.map((r) => ({ ...r, requires: [...r.requires], recurs: [...r.recurs] })),
    read.form_rows,
    'the planner form rows'
  );
  assert.equal(LINES_FLOOR, read.min_lines, 'the planner length floor');
  const wantNames = [...read.measures, ...read.sets, ...read.orders];
  for (const row of STATEABLE)
    for (const k of row.wants) {
      const names = k.endsWith('.*') ? read.roster.map((f) => k.slice(0, -1) + f) : [k];
      for (const name of names)
        assert.ok(wantNames.includes(name), `${row.thing}: ${name} is not a sweep want name`);
    }
  // Which thing each of the planner's want names states, decided name by
  // name: a bound on the song's lines states its length; a bound on how many
  // sections there are, or on which functions appear (each function `uses`
  // and `before` name must be drawn), states its sections; a bound on a
  // line's beats, bars or slots states its time. Every other name states
  // nothing, a section's own line counts included: `lines_per_section`,
  // `min_lines.F` and `max_lines.F` share a prefix with `lines` and do not
  // bound the song's length. A name the planner adds states nothing until a
  // row here says what it states.
  const STATES = {
    lines: 'length',
    sections: 'sections',
    'sections.*': 'sections',
    uses: 'sections',
    before: 'sections',
    beats_per_line: 'time',
    bars_per_line: 'time',
    slots_per_line: 'time',
  };
  const thingOf = (name) =>
    STATES[name] ?? STATES[`${name.slice(0, name.indexOf('.') + 1)}*`] ?? null;
  const op = (name) => (read.sets.includes(name) || read.orders.includes(name) ? '=' : '>=');
  for (const name of wantNames) {
    const { rows } = statementsOf({ want: [`${name}${op(name)}1`] });
    const said = rows.filter((s) => s.said === 'want').map((s) => s.row.thing);
    assert.deepEqual(said, thingOf(name) ? [thingOf(name)] : [], name);
  }
  // A name that only begins with a stating name states nothing.
  for (const row of STATEABLE)
    for (const k of row.wants.filter((w) => !w.endsWith('.*'))) {
      const longer = wantNames.filter((n) => n !== k && n.startsWith(k) && !thingOf(n));
      for (const name of longer) {
        const { rows } = statementsOf({ want: [`${name}${op(name)}1`] });
        assert.equal(rows.find((s) => s.row === row).said, null, `${name} states ${row.thing}`);
      }
    }
  assert.ok(
    wantNames.filter((n) => n !== 'lines' && n.startsWith('lines')).length,
    'the planner has a want name that begins with `lines`'
  );
});

// Every published lyric string, on every surface a lyric tool is built for.
async function publishedLyricText() {
  const out = [];
  for (const kitchen of [false, true]) {
    const { server, client } = await connect({ kitchen });
    try {
      out.push(client.getInstructions());
      const { tools } = await client.listTools();
      for (const tool of tools.filter((t) => t.name.startsWith('lyric_'))) {
        out.push(tool.description);
        for (const schema of Object.values(tool.inputSchema.properties || {}))
          out.push(schema.description || '');
      }
    } finally {
      await client.close();
      await server.close();
    }
  }
  return out.join('\n');
}

test('published lyric text carries no ticket, date, doctrine number or stale claim', async () => {
  const text = await publishedLyricText();
  assert.doesNotMatch(text, /\bM-\d+/, 'no ticket numbers');
  assert.doesNotMatch(text, /\b20\d\d-\d\d-\d\d\b/, 'no dates');
  assert.doesNotMatch(text, /doctrine \d+/i, 'no doctrine numbers');
  // Claims the audit found false, each stated in the words it was published in.
  for (const stale of [
    /77[- ]schema|named schemas: \d+/, // a count the registry moved past
    /class:CONSONANCE at once|also assonance and consonance;/, // false for an open-syllable rhyme
    /Ask lyric_types for the vocabulary/, // lyric_types lists none
    /client's request timeout|60 s client|398 s|10k characters/, // stale timings
    /re-derives which questions arise/, // a moved budget is refused
    /screen the title/, // screen takes bare words only
    /20\/8/, // not a drawable meter
    /unknown forms refuse by name/, // the enum refuses first
    /no mandate spelling/, // placed returns are spellable
    /every declarable row is UNCALIBRATED/, // the default row is calibrated
    /the grade repeats it/, // nothing grades the story plan
    /wrong on \d+%/, // an unpinned rate
    /THREE COUNTS/, // four are listed
    /Exit 0 clean, 2 refused/, // exit 2 is also a measured uncertified draft
    /replace those end words/, // bans sit at placed bindings
    /cannot report banned pairs\./, // verify reports introduced ones
    /For "is the song finished", use lyric_grade/, // only revise finishes
    /holds every flagged and banned line open/, // banned pairs are already mandatory flags
  ])
    assert.doesNotMatch(text, stale, String(stale));
  // The declarations that change a plan, and the readings a grade is taken
  // under, are named in full where the text says "the same declarations".
  const { client, server } = await connect({ task: { domain: 'lyrics' } });
  try {
    const { tools } = await client.listTools();
    const grade = tools.find((t) => t.name === 'lyric_grade').description;
    const revise = tools.find((t) => t.name === 'lyric_revise').description;
    assert.match(revise, /holds every flagged line open/);
    // The revise guide describes the flag gate; the grade names the mandatory bans.
    assert.match(grade, /HOMEOTELEUTON and MODAL_RHYME are mandatory writing flags/);
    assert.doesNotMatch(revise, /Banned pairs|FORBIDDEN|too predictable/);
    for (const field of [...PLAN_FIELDS.filter((f) => f !== 'seed'), ...READING_FIELDS])
      assert.ok(grade.includes(field), `lyric_grade names ${field}`);
    const lines = tools.find((t) => t.name === 'lyric_plan').inputSchema.properties.lines;
    assert.equal(lines.maximum, PUBLISHED_MAX_LINES());
    assert.ok(lines.description.includes(`at most ${lines.maximum} `));
    const sweep = tools.find((t) => t.name === 'lyric_sweep');
    assert.match(sweep.description, /FOUR COUNTS/);
    assert.match(sweep.inputSchema.properties.want.description, /FILTER/);
    assert.match(
      tools.find((t) => t.name === 'lyric_plan').inputSchema.properties.wants.description,
      /CONDITION the planner's draw/
    );
    const melody = tools.find((t) => t.name === 'lyric_plan').inputSchema.properties.melody;
    // ~~the melody example is valid JSON~~: the field states its shape with
    // variables and carries no example (2026-10-27, D5).
    assert.match(melody.description, /of the shape \{"meter":\{"beats":B,"unit":U/);
    assert.doesNotMatch(melody.description, /e\.g\./);
  } finally {
    await client.close();
    await server.close();
  }
});

test('the grade stamp and meaning say what the verdict says', () => {
  const { gradeStamp, verdictOf } = _verdictInternals;
  // `quality/check_render_form.py`'s own STAMP_GRADED pattern.
  const STAMP_GRADED =
    /\[GRADED\s*—\s*seed\s*-?\d+\s*—\s*exit\s*\d+,[^\]\n]+—\s*\d+ banned pair\(s\)\]/;
  const measuredUncertified = gradeStamp(26, {
    exit_code: 2,
    measurement_status: 'graded',
    certified: false,
    flags: 1,
    whole_flags: 1,
    banned_pairs: 5,
  });
  assert.match(measuredUncertified, STAMP_GRADED);
  assert.match(measuredUncertified, /coverage INCOMPLETE, uncertified/);
  assert.doesNotMatch(measuredUncertified, /refused/, 'a measured draft is not a refusal');
  assert.match(measuredUncertified, /1 per-line and 1 whole-draft FLAG\(S\) standing/);
  const refused = gradeStamp(26, {
    exit_code: 2,
    measurement_status: 'refused',
    banned_pairs: undefined,
  });
  assert.match(refused, STAMP_GRADED);
  assert.match(refused, /exit 2, refused, nothing measured/);
  assert.equal(
    gradeStamp(6, {
      exit_code: 0,
      measurement_status: 'graded',
      certified: true,
      flags: 0,
      whole_flags: 0,
      banned_pairs: 0,
    }),
    '[GRADED — seed 6 — exit 0, no FLAG stands — 0 banned pair(s)]',
    "the clean stamp is test_render_form.py's own GRADED_STAMP, byte for byte"
  );
  // lyric_check's verb answers 0 with coverage incomplete; the meaning says so.
  const v = verdictOf({
    code: 0,
    stdout: '',
    stderr: '',
    lyric_result: {
      version: 1,
      status: 'graded',
      command: 'brief',
      coverage: { certified: false, refused_obligations: ['rhyme:3:4:1'] },
      findings: [],
    },
  });
  assert.equal(v.certified, false);
  assert.match(v.meaning, /coverage INCOMPLETE — uncertified/);
});

test('lyric_types names an ordinary rhyme at the line end, and the position is declarable', async () => {
  const { server, client } = await connect({ task: { domain: 'lyrics' } });
  const call = caller(client);
  try {
    // Two drawn masculine rhyme pairs: two one-syllable words, and a pair
    // with a longer word stressed on its last syllable.
    const [monoA, monoB] = masculinePair(true) ?? assert.fail(`seed ${HR.rhymes.seed}`);
    const [longA, longB] = masculinePair(false) ?? assert.fail(`seed ${HR.rhymes.seed}`);
    const mono = await call('lyric_types', { word_a: monoA, word_b: monoB });
    assert.match(mono.report, /NAMES: .*masculine rhyme/);
    assert.doesNotMatch(mono.report, /NAMES: UNNAMED/);
    const longer = await call('lyric_types', { word_a: longA, word_b: longB });
    assert.doesNotMatch(longer.report, /NAMES: UNNAMED/);
    const internal = await call('lyric_types', {
      word_a: monoA,
      word_b: monoB,
      position: 'internal',
    });
    assert.match(internal.report, /position: internal \(DECLARED/);
  } finally {
    _workerInternals.kill();
    await client.close();
    await server.close();
  }
});

test('recover numbers its mandate over sung lines, and every refusal carries its reason', async () => {
  const { server, client } = await connect({ task: { domain: 'lyrics' } });
  const call = caller(client);
  try {
    // Lines 1 and 2 begin on the same word, a head repeat the recovery
    // refuses to number as a placed return.
    const [P0, P1, P2, P3] = HR_LINES('paste');
    const paste = ['[Verse]', ...SAME_HEADS[1], P0, P1, '[Chorus]', P2, P3];
    const rec = await call('lyric_recover', { lines: paste });
    assert.match(rec.report, /total_lines\s+\[counted\] 6/, 'the markers are not lines');
    assert.match(rec.report, /sections\s+\[declared\] Verse\(4\), Chorus\(2\)/);
    assert.deepEqual(
      rec.lines,
      paste.filter((l) => !l.startsWith('['))
    );
    assert.deepEqual(
      rec.set_aside.map((row) => row.text),
      ['[Verse]', '[Chorus]']
    );
    const members = rec.mandate.groups
      .split(/[;,]/)
      .map((m) => Number(m.split('.')[0]))
      .filter(Boolean);
    assert.ok(members.length && Math.max(...members) <= 6, 'every member names a sung line');
    assert.ok(rec.refusals.length >= 1);
    for (const refusal of rec.refusals)
      assert.ok(refusal.why.length > 20, `${refusal.coordinate} carries its reason`);
    const placed = rec.refusals.find((r) => r.coordinate === 'repeats_at_a_placement');
    assert.ok(placed, 'the head repeat of lines 1 and 2 is refused');
    assert.match(placed.why, /A placed return IS spellable/);
    assert.match(placed.why, /1\.head~2\.head/);
    // The mandate grades the lines it names when the lines ride with it.
    const checked = await call('lyric_check', { lines: rec.lines, groups: rec.mandate.groups });
    assert.equal(checked.measurement_status, 'graded');
    assert.deepEqual(checked.final_draft, rec.lines);
    // The same paste through draft and draft_text reads the same lines.
    const asText = await call('lyric_check', {
      lines_text: paste.join('\n'),
      groups: rec.mandate.groups,
    });
    const asArray = await call('lyric_check', { lines: paste, groups: rec.mandate.groups });
    assert.deepEqual(asArray.final_draft, asText.final_draft);
    assert.deepEqual(asArray.final_draft, rec.lines);
  } finally {
    _workerInternals.kill();
    await client.close();
    await server.close();
  }
});

test('writing bans follow bound words, a clean pair passes, and unknown names list the vocabulary', async () => {
  const { server, client } = await connect({ task: { domain: 'lyrics' } });
  const call = caller(client);
  try {
    // Each pair is a drawn word pair before two drawn lines, or a drawn line
    // pair, chosen as the header above says.
    const rest = HR_LINES('rest');
    let restAt = 0;
    const codesOf = async (a, b) => {
      const screened = await call('lyric_screen', { words: [a, b] });
      const hit = screened.pairs.find((x) => (x.a === a && x.b === b) || (x.a === b && x.b === a));
      return hit ? [...hit.codes].sort() : null;
    };
    // The lines' own floor flags, which no group changes, read off the floor
    // itself before any check runs.
    const flagsAlone = (lines) =>
      JSON.parse(
        execFileSync(
          'python3',
          [
            '-B',
            '-c',
            'import sys, json; sys.path.insert(0, "."); from quality.floor import SlopFloor; ' +
              'print(json.dumps(sorted({f.code for f in SlopFloor().check(json.loads(sys.argv[1])) ' +
              'if f.severity == "flag"})))',
            JSON.stringify(lines),
          ],
          { cwd: HARNESS, encoding: 'utf8' }
        )
      );
    const choose = async (label, candidates, wantCodes, linesOf) => {
      for (const [a, b] of candidates) {
        const codes = await codesOf(a, b);
        if (JSON.stringify(codes) !== JSON.stringify(wantCodes)) {
          passOver(`${label} ${a}/${b}: the screen finds ${JSON.stringify(codes)}`);
          continue;
        }
        const lines = linesOf(a, b);
        const flags = flagsAlone(lines);
        if (flags.length) {
          passOver(`${label} ${a}/${b}: its lines carry the floor flags ${flags.join('+')}`);
          continue;
        }
        return { a, b, lines };
      }
      return assert.fail(`${label}: no drawn pair qualified; passed over ${HR_PASSED.join('; ')}`);
    };
    const beforeLines = (a, b) => {
      restAt += 2;
      return [`${a} ${rest[restAt - 2]}`, `${b} ${rest[restAt - 1]}`];
    };
    // Heads spelled alike from the rime on: the same-spelled-ending ban.
    const like = await choose(
      'like-spelled heads',
      HR.likeHeads.word_pairs,
      ['HOMEOTELEUTON'],
      beforeLines
    );
    // The group binds the FIRST words: charge the heads, not the ends.
    const placed = await call('lyric_check', {
      lines: like.lines,
      groups: '1.head,2.head',
    });
    assert.equal(placed.exit_code, 3, 'a standing writing flag is exit 3 on a check');
    assert.equal(placed.banned_pairs, 1);
    assert.deepEqual(
      placed.banned.map(({ code, lines }) => [code, lines]),
      [['HOMEOTELEUTON', [1, 2]]]
    );
    assert.deepEqual(
      placed.banned[0].binding.map(({ word, place }) => [word, place]),
      [
        [like.a, '1.head'],
        [like.b, '2.head'],
      ]
    );
    assert.deepEqual(
      placed.findings.filter((f) => f.severity === 'flag').map((f) => [f.code, f.locations]),
      [['HOMEOTELEUTON', [1, 2]]]
    );
    // Declaring a rhyme structure must not hide a ban on its actual bound words.
    // A structure reads a pair only when each end word has one reading.
    const oneReading = HR.likeEnds.pairs
      .map(([x, y]) => [endWordOf(x), endWordOf(y)])
      .filter((pair) => {
        const count = (w) => READINGS.get(w)?.length ?? 0;
        const other = pair.filter((w) => count(w) !== 1);
        for (const w of other) passOver(`like-spelled ends: ${w} has ${count(w)} readings`);
        return !other.length;
      });
    const ends = await choose('like-spelled ends', oneReading, ['HOMEOTELEUTON'], (a, b) =>
      HR.likeEnds.pairs.find(([x, y]) => endWordOf(x) === a && endWordOf(y) === b)
    );
    const structured = await call('lyric_check', {
      lines: ends.lines,
      groups: '1,2',
      structures: 'A:perfect-rhyme',
    });
    assert.equal(structured.exit_code, 3);
    assert.equal(structured.certified, true);
    assert.equal(structured.banned_pairs, 1);
    assert.deepEqual(
      structured.banned.map(({ code, lines }) => [code, lines]),
      [['HOMEOTELEUTON', [1, 2]]]
    );
    assert.deepEqual(
      structured.banned[0].binding.map(({ word }) => word.toLowerCase()),
      [ends.a, ends.b]
    );
    assert.deepEqual(
      structured.findings.filter((f) => f.severity === 'flag').map((f) => [f.code, f.locations]),
      [['HOMEOTELEUTON', [1, 2]]]
    );
    assert.ok(!Object.hasOwn(structured, 'ban_not_asked'));
    assert.ok(!Object.hasOwn(structured, 'banned_pairs_reason'));
    // Heads that rhyme, spelled unlike: no ban.
    const unlike = await choose('rhyming heads', HR.cleanHeads.word_pairs, [], beforeLines);
    const clean = await call('lyric_check', {
      lines: unlike.lines,
      groups: '1.head,2.head',
    });
    assert.equal(clean.exit_code, 0);
    assert.equal(clean.certified, true);
    assert.equal(clean.banned_pairs, 0);
    assert.deepEqual(clean.banned, []);
    assert.deepEqual(
      clean.findings.filter((f) => f.severity === 'flag'),
      []
    );
    const relation = await call('lyric_check', {
      lines: like.lines,
      groups: '1,2',
      relation: 'type:no-such-name',
    });
    assert.equal(relation.exit_code, 2);
    assert.match(relation.report, /masculine rhyme/, 'the refusal lists the type names');
    const structure = await call('lyric_check', {
      lines: like.lines,
      groups: '1,2',
      structures: 'A:no-such-row',
    });
    assert.equal(structure.exit_code, 2);
    assert.match(structure.report, /kalevala-alliteration/, 'the refusal lists the catalog');
    // D9's own example: an open-syllable perfect rhyme is not consonance; a
    // closed one is. Two drawn rhyme pairs, each word with one dictionary
    // reading, one pair ending on a vowel and one on a consonant.
    const open = rhymePairEnding(true);
    const closed = rhymePairEnding(false);
    assert.ok(open && closed, `an open and a closed drawn rhyme pair (seed ${HR.rhymes.seed})`);
    const screen = await call('lyric_screen', { words: [...open, ...closed] });
    const pair = (a, b) => screen.pairs.find((p) => p.a === a && p.b === b);
    assert.ok(!pair(...open).coarse_relations.includes('CONSONANCE'), open.join('/'));
    assert.ok(pair(...closed).coarse_relations.includes('CONSONANCE'), closed.join('/'));
  } finally {
    _workerInternals.kill();
    await client.close();
    await server.close();
  }
});

test('lyric_revise: a pasted run refuses plan declarations, a long answer, and follows its own notes', async () => {
  const { server, client } = await connect({ task: { domain: 'lyrics' } });
  const raw = (args) => client.callTool({ name: 'lyric_revise', arguments: args });
  // This interface fixture uses one violated pair: the ends of two drawn
  // lines that do not rhyme (their phones differ from the last stressed vowel
  // on), with two drawn answers that do not rhyme with the first line either.
  // The former four-line AAAA fixture exercised three violating members and
  // required nearly 60 seconds of worker CPU on a slower CI runner. The
  // approved two-line fixture gives the unchanged SDK deadline margin while
  // retaining declaration refusals, state continuation and returned-note use.
  // It no longer covers that three-violating-member workload. The old draft,
  // measurements and coverage tradeoff are preserved in the diagnostic receipt
  // linked from docs/revise-interface-fixture-2026-10-14.md.
  // backtrack: 0 keeps the rejected answer from becoming a group question.
  const pool = HR.revise.lines;
  // Every reading of each drawn end word: a line unlike the first rhymes with
  // it under none of them.
  const read = dictionaryReadings(pool.map((d) => d.last_word));
  const [lead, ...others] = pool;
  const rhymesLead = (d) =>
    anyReadingShares(read, d.last_word, lead.last_word, (p) => rimeOfPhones(p.split(' ')), {
      [d.last_word]: d.last_phones,
      [lead.last_word]: lead.last_phones,
    });
  const unlikeFirst = others.filter((d) => !rhymesLead(d));
  for (const d of others)
    if (rhymesLead(d)) passOver(`revise: ${d.last_word} rhymes with ${lead.last_word}`);
  assert.ok(unlikeFirst.length >= 3, `three drawn lines unlike the first (seed ${HR.revise.seed})`);
  const [secondLine, answer1, answer2] = unlikeFirst.map((d) => d.line);
  const draft_text = `${lead.line}\n${secondLine}`;
  try {
    // Declarations that only shape a plan used to be accepted, stored and
    // never read on a pasted song's run.
    for (const extra of [
      { title: HR_LINES('rest').at(-1) },
      { lines: 12 },
      { melody: 'not json' },
    ]) {
      const refused = await raw({ draft_text, scheme: 'AA', ...extra });
      assert.ok(refused.isError, JSON.stringify(extra));
      assert.match(refused.content[0].text, /applies only to a seeded run/);
    }
    const seededGrid = await raw({ draft_text, seed: 5, subdivision: 2 });
    assert.ok(seededGrid.isError);
    assert.match(seededGrid.content[0].text, /subdivision/);

    const before = RUNS.size();
    const first = await measureReviseRequest(() =>
      raw({
        draft_text,
        scheme: 'AA',
        relation: 'class:RHYME',
        backtrack: 0,
      })
    );
    const v1 = verdictIn(first);
    assert.equal(v1.exit_code, 4, 'the interview suspends on its first question');
    assert.equal(v1.run_revision, 1);
    // The note names every field a continuation needs, run_revision included.
    assert.match(
      first.content[0].text,
      /CONTINUE: call lyric_revise with `run_id`, `run_revision` 1 and `answer/
    );
    // The one line limit is 512 characters (issue #851; it was 200), for an
    // answered line as for a draft line.
    const tooLong = await raw({
      run_id: v1.run_id,
      run_revision: v1.run_revision,
      answer: 'x'.repeat(513),
    });
    assert.ok(tooLong.isError);
    assert.match(tooLong.content[0].text, /ANSWER_TOO_LONG/);
    assert.match(tooLong.content[0].text, /at most 512 characters/);
    // An answered line ends at every break the reader splits on (the review
    // of the bug hunt's fixes, 2026-11-23): the long line is measured alone,
    // not together with the row after a carriage return or a Unicode line
    // separator, which the count used to add in ("this one has 515").
    for (const br of ['\n', '\r', '\u2028', '\u2029']) {
      const twoRows = await raw({
        run_id: v1.run_id,
        run_revision: v1.run_revision,
        answer: `${'x'.repeat(513)}${br}y`,
      });
      assert.ok(twoRows.isError, JSON.stringify(br));
      assert.match(
        twoRows.content[0].text,
        /ANSWER_TOO_LONG: an answered line is at most 512 characters and this one has 513\./,
        JSON.stringify(br)
      );
    }
    // Inside the character limit, an answered line must also fit the room the
    // run reserved for it (800 bytes as UTF-8): 300 three-byte characters do
    // not, and the refusal says which limit it was.
    const tooWide = await raw({
      run_id: v1.run_id,
      run_revision: v1.run_revision,
      answer: '\u4e2d'.repeat(300),
    });
    assert.ok(tooWide.isError);
    assert.match(tooWide.content[0].text, /ANSWER_TOO_LONG/);
    assert.match(tooWide.content[0].text, /at most 800 bytes as UTF-8/);
    // State continuation must suspend again, leaving a real note to follow.
    const next = await raw({ state: v1.state, answer: answer1 });
    assert.ok(!next.isError, next.content[0].text);
    const v2 = verdictIn(next);
    assert.equal(v2.exit_code, 4, 'the state continuation leaves a note to follow');
    assert.equal(v2.run_id, v1.run_id, 'state continuation keeps the same run');
    assert.equal(v2.run_revision, 2);
    assert.match(
      next.content[0].text,
      /CONTINUE: call lyric_revise with `run_id`, `run_revision` 2 and `answer/
    );
    // Follow that note unconditionally; a terminal state must not skip this check.
    const followed = await raw({
      run_id: v2.run_id,
      run_revision: v2.run_revision,
      answer: answer2,
    });
    assert.ok(!followed.isError, followed.content[0].text);
    const v3 = verdictIn(followed);
    assert.equal(v3.run_id, v1.run_id, 'note continuation keeps the same run');
    assert.equal(v3.run_revision, 3);
    assert.ok(RUNS.size() <= before + 1, 'the shared cache holds one record for the song');
  } finally {
    _workerInternals.kill();
    await client.close();
    await server.close();
  }
  // The parked refusal names run_revision too.
  const parked = runRefusal(
    { status: 'parked', seed: 3, revision: 4, run_id: 'run_x', draft: ['a'], open: ['L1'] },
    { run_revision: 4, draft: ['a'] }
  );
  assert.match(parked, /`run_id`, `run_revision` 4 and `draft_text`/);
});

test('lyric_plan block 0 is the plan and brief, without the server path or CLI commands', async () => {
  const { server, client } = await connect({ task: { domain: 'lyrics' } });
  try {
    const response = await client.callTool({ name: 'lyric_plan', arguments: { seed: 1 } });
    const block0 = response.content[0].text;
    // ~~The connector sends the default form (2026-10-27, D7).~~ It sends no
    // form, and the plan is the catalog shape the seed draws (owner's ruling,
    // 2026-12-07).
    assert.match(block0, /PLAN: form=[a-z0-9-]+ \(variant \d+, drawn by the seed\) seed=1/);
    assert.doesNotMatch(block0, /\/tmp\/|python3|WROTE plan|GRADE IT/);
    assert.equal(verdictIn(response).exit_code, 0);
  } finally {
    _workerInternals.kill();
    await client.close();
    await server.close();
  }
});

test("the website chat's lyric text matches the fields its kitchen declarations keep", async () => {
  const { server, client } = await connect({ kitchen: true });
  try {
    const { tools } = await client.listTools();
    const surface = toGeminiDeclarations(tools);
    const decl = declarationsFor(
      {
        declarations: surface.declarations,
        stateTools: new Set(surface.stateTools),
      },
      null,
      'kitchen'
    );
    const revise = decl.find((d) => d.name === 'lyric_revise');
    const kept = Object.keys(revise.parameters.properties);
    for (const gone of ['state', 'answer', 'answers', 'writer', 'run_id', 'run_revision'])
      assert.ok(!kept.includes(gone), `${gone} is not declared to the chat model`);
    // No text the chat model reads tells it to send a field it does not have.
    assert.doesNotMatch(revise.description, /put your proposal in `answer`|plus `run_id`/);
    assert.doesNotMatch(client.getInstructions(), /'interview' \(the default\)/);
    assert.match(
      KITCHEN_REVISE_SCHEMA.attempts.description,
      /When the service writer answers, the default is 3/
    );
    assert.match(KITCHEN_REVISE_SCHEMA.backtrack.description, /asked of the service writer/);
    assert.match(LYRIC_TOOL_SCHEMAS.lyric_revise.backtrack.description, /asked of you/);
  } finally {
    await client.close();
    await server.close();
  }
  const chat = readFileSync(new URL('./chat.js', import.meta.url), 'utf8');
  assert.doesNotMatch(chat, /no second model name exists anywhere/);
  const proposer = readFileSync(new URL('./gemini_proposer.py', import.meta.url), 'utf8');
  assert.doesNotMatch(proposer, /up to31|from1 to31|asks Gemini\s+for ONE line per question/);
  const brief = readFileSync(
    new URL('../lyric-harness/quality/propose.py', import.meta.url),
    'utf8'
  );
  assert.doesNotMatch(
    brief,
    /decline the rewrite/,
    'the brief offers no answer that does not exist'
  );
  assert.match(brief, /at most \{MAX_LINE_CHARS\} characters/, 'and states the line bound');
});

// ── THE FRONT DOOR: what the lyric tools take in, read at the real tools ────
// (The owner's ruling of 29 Nov 2026 on the front-door faults.)
async function door(t) {
  const { server, client } = await connect({ task: { domain: 'lyrics' } });
  t.after(async () => {
    _workerInternals.kill();
    await client.close();
    await server.close();
  });
  const call = (name, args) => client.callTool({ name, arguments: args });
  call.client = client;
  return call;
}
const textOf = (r) => r.content.map((x) => x.text || '').join('\n');

// A WORD THAT BEGINS WITH AN APOSTROPHE. The dictionary holds fifteen such
// words under entries of their own, and the engine reads each by its own
// entry, alone and at a line's end. The word tools refused every one of them
// before the engine ran. The two words below are read differently from their
// plain spellings, so a door that dropped the apostrophe on the way in would
// fail here: one has no stressed syllable where its plain spelling has one,
// and the other has a second reading its plain spelling lacks.
test('the word tools take a word that begins with an apostrophe and read its own entry', async (t) => {
  const call = await door(t);
  const types = async (word_a, word_b) => {
    const r = await call('lyric_types', { word_a, word_b });
    assert.notEqual(r.isError, true, `${word_a} / ${word_b}: ${textOf(r).slice(0, 200)}`);
    return textOf(r);
  };
  assert.match(await types("'em", 'hem'), /INDETERMINATE: no prominent syllable/);
  assert.match(await types('em', 'hem'), /perfect rhyme/);
  assert.doesNotMatch(await types('gain', 'ten'), /perfect rhyme/);
  // Each apostrophe a keyboard or a word processor puts there.
  for (const mark of ["'", '\u2019', '\u2018', '\u02bc'])
    assert.match(
      await types(`${mark}gain`, 'ten'),
      /whole reading \d+: [^\n]*perfect rhyme/,
      `U+${mark.codePointAt(0).toString(16)} before the word`
    );
  const screened = await call('lyric_screen', { words: ["'til", 'until'] });
  assert.notEqual(screened.isError, true, textOf(screened).slice(0, 200));
  assert.match(textOf(screened), /'til ~ until/);
  // What stays refused, and the refusal says what a word may be.
  for (const word of ["'", "''em", "'-em", '-em', "'em--hem", "'9"]) {
    const r = await call('lyric_types', { word_a: word, word_b: PARTNER });
    assert.equal(r.isError, true, word);
    assert.ok(
      textOf(r).includes(
        `'${word}' is not a single bare word (letters, apostrophes and single hyphens; a letter first, or one apostrophe and then a letter; no '--')`
      ),
      textOf(r).slice(0, 200)
    );
  }
});

// THE TWO TOOLS A PASTED SONG GOES THROUGH READ ITS ROWS THE SAME WAY.
// lyric_recover hands its rows to the engine's reader and lyric_check trims
// them here, and the two trims differ on one character: the byte order mark
// (U+FEFF) is white space to this tool's trim and an ordinary character to
// the engine's. So a paste that began with one (a text file saved with it)
// had a first line that differed between the two tools by that mark, and a
// row holding only the mark was a blank row to one and a sung line to the
// other. Ordinary spaces, tabs, no-break spaces and blank rows never differed;
// they are pinned beside it. The rows are placeholders, not lyrics.
const DOOR_ROWS = ['placeholder row one', 'placeholder row two', 'placeholder row three'];
test('lyric_recover and lyric_check read the same sung lines out of one paste', async (t) => {
  const call = await door(t);
  // Spaces, a tab and a no-break space at the ends of rows; rows that are
  // empty, or hold only spaces; the mark first, last, inside a run of spaces,
  // and alone on a row.
  const lines_text = `\uFEFF${DOOR_ROWS[0]}  \n\n   \n\t${DOOR_ROWS[1]}\u00A0\n\uFEFF\n \uFEFF ${DOOR_ROWS[2]} \uFEFF \n`;
  const recovered = await call('lyric_recover', { lines_text });
  assert.notEqual(recovered.isError, true, textOf(recovered).slice(0, 300));
  const checked = await call('lyric_check', { lines_text, groups: '1,2' });
  assert.notEqual(checked.isError, true, textOf(checked).slice(0, 300));
  assert.deepEqual(verdictIn(checked).final_draft, DOOR_ROWS, 'lyric_check');
  assert.deepEqual(verdictIn(recovered).lines, DOOR_ROWS, 'lyric_recover');
});

// THE TOOL TEXT SAYS WHAT THE TOOLS DO WITH A ROW. The fields that take a
// draft said "every other row is a sung line exactly as written" while the
// tool removed the white space at a row's ends. The sentence is pinned whole,
// beside the reading it describes.
const SUNG_ROWS_SAID =
  "Blank rows and rows that are only a bracketed [SECTION] marker are dropped. Every other row is a sung line: the white space at its two ends is removed (only at its end when the song's catalog form reads a line's indentation), and the rest of the row is kept as written.";
test('the draft fields say how a row is read, and it is read that way', async (t) => {
  const call = await door(t);
  const { tools } = await call.client.listTools();
  const carriers = [];
  for (const tool of tools)
    for (const [field, schema] of Object.entries(tool.inputSchema.properties || {})) {
      const text = schema.description || '';
      assert.doesNotMatch(text, /sung line exactly as written/, `${tool.name}.${field}`);
      if (text.includes(SUNG_ROWS_SAID)) carriers.push(`${tool.name}.${field}`);
    }
  // Every field that takes a draft as an array says it, and one text twin.
  assert.deepEqual(carriers.sort(), [
    'lyric_check.lines',
    'lyric_grade.draft',
    'lyric_revise.draft',
    'lyric_revise.draft_text',
  ]);
  const rows = ['  placeholder row  ', '', '   ', '[MARK]', ' [MARK] ', ' [MARK] placeholder\t'];
  assert.deepEqual(normalizeDraftLines(rows), ['placeholder row', '[MARK] placeholder']);
  // The one catalog form whose reading keeps a line's indentation.
  assert.deepEqual(normalizeDraftLines(rows, 'triadic-line'), [
    '  placeholder row',
    ' [MARK] placeholder',
  ]);
  assert.deepEqual(draftFromText(rows.join('\n')), normalizeDraftLines(rows));
});

// WHAT lyric_recover SETS ASIDE, lyric_check COUNTS. The two tools agree on
// spaces and blank rows and differ here, by design: lyric_recover reads a
// paste as printed and sets its notes aside, lyric_check reads the lines it
// is handed. Its description says so, and the difference is pinned so the
// sentence cannot go stale.
const NOT_SET_ASIDE =
  'lyric_check sets no row aside: every row but a blank one or one that is only a bracketed [SECTION] marker is a sung line here, a row lyric_recover sets aside included, so send the `lines` lyric_recover returned, not the paste. ';
test('lyric_check says it counts the rows lyric_recover sets aside, and does', async (t) => {
  const call = await door(t);
  const listed = await call.client.listTools();
  const check = listed.tools.find((tool) => tool.name === 'lyric_check');
  assert.ok(check.description.includes(NOT_SET_ASIDE), check.description);
  const notes = ['# a note', '--- a source', '[an unclosed note'];
  // A row that is only brackets is set aside by lyric_recover and, as a
  // bracketed marker, dropped by lyric_check: the one set-aside row the
  // sentence's first clause excepts. Since recover reads a paste as pasted
  // (r12, the owner's decision of 4 Dec, point 3) it sings the # row and the
  // unclosed [ row, and sets aside only the --- rule and the marker.
  const marker = '[]';
  const lines_text = [
    DOOR_ROWS[0],
    notes[0],
    DOOR_ROWS[1],
    notes[1],
    notes[2],
    DOOR_ROWS[2],
    marker,
  ].join('\n');
  const recovered = verdictIn(await call('lyric_recover', { lines_text }));
  assert.deepEqual(recovered.lines, [DOOR_ROWS[0], notes[0], DOOR_ROWS[1], notes[2], DOOR_ROWS[2]]);
  assert.deepEqual(
    recovered.set_aside.map((row) => row.text),
    [notes[1], marker]
  );
  const checked = verdictIn(await call('lyric_check', { lines_text, groups: '1,2' }));
  assert.equal(checked.final_draft.length, DOOR_ROWS.length + notes.length);
  assert.equal(checked.final_draft.includes(marker), false);
  const handed = verdictIn(await call('lyric_check', { lines: recovered.lines, groups: '1,2' }));
  // ~~DOOR_ROWS~~: the # row and the unclosed [ row are sung lines of the
  // paste now (r12), so the lines recover hands on are exactly what check
  // grades.
  assert.deepEqual(handed.final_draft, recovered.lines);
});

// A LABEL THAT LEAVES ONE WHOLE BRACKET (3PO on #1072). `[Spoken] [row]`
// loses its label and is sung; returned as `[row]` it read as a [SECTION]
// marker to lyric_check, which dropped it, and every later line number of
// recover's mandate then named the wrong line. Recover returns the row's
// words, so the lines and the mandate it hands on keep their numbers.
test('the lines and mandate lyric_recover returns keep their numbers in lyric_check', async (t) => {
  const call = await door(t);
  const lines = [`[Spoken] [${DOOR_ROWS[0]}]`, DOOR_ROWS[1], DOOR_ROWS[2]];
  const recovered = verdictIn(await call('lyric_recover', { lines }));
  assert.deepEqual(recovered.lines, DOOR_ROWS);
  const mandate = recovered.mandate || {};
  const handed = verdictIn(
    await call('lyric_check', {
      lines: recovered.lines,
      groups: mandate.groups && mandate.groups.length ? mandate.groups : '1,2',
      ...(mandate.returns && mandate.returns.length ? { returns: mandate.returns } : {}),
    })
  );
  assert.deepEqual(handed.final_draft, recovered.lines);
});
