import { resumeStopped } from './test_resume_stopped.mjs';
import assert from 'node:assert/strict';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { buildServer } from './tools.js';
import { RUNS, _workerInternals } from './lyric_tools.js';
import { encodeState, decodeState } from './state_codec.js';
import { TOOL_BUDGET_MS } from './budget.js';
import { createHash } from 'node:crypto';
import { drawLines } from './corpus_lines.mjs';
import { execFileSync } from 'node:child_process';

const peers = [];
async function connect(name) {
  const server = buildServer({ task: { domain: 'lyrics' } });
  const client = new Client({ name, version: '1' }, { capabilities: {} });
  const [a, b] = InMemoryTransport.createLinkedPair();
  await Promise.all([client.connect(a), server.connect(b)]);
  peers.push({ client, server });
  return client;
}
const verdict = (result) => {
  for (const block of result.content || []) {
    try {
      const v = JSON.parse(block.text);
      if (typeof v.exit_code === 'number') return v;
    } catch {}
  }
  throw Error(
    (result.content || [])
      .map((c) => c.text)
      .join('\n')
      .slice(0, 1500)
  );
};
const a = await connect('continuation-race-A'),
  b = await connect('continuation-race-B');
const call = (client, args) =>
  client.callTool({ name: 'lyric_revise', arguments: args }, undefined, { timeout: 120000 });
// Every line and answer below is drawn by seed from the song collection (the
// owner's rule, 1 Dec 2026: no typed writing in tests); print the seed when a
// check fails. A pass-over is printed, decided before the run under test.
const PASSABLE = new Set(['MODAL_RHYME', 'HOMEOTELEUTON', 'LEXICAL_MONOTONY']);
const RACE = { scheme: 'AA', relation: 'type:rime riche' };
const raceDraw = drawLines({
  n: 18,
  tag: 'run_continuation/race',
  words: '4-8',
  plain: true,
  readable: true,
  keyed: true,
});
const raceDrawn = raceDraw.lines.map((d) => d.line);
const drawSeed = raceDraw.seed;
try {
  // The opening pair must miss its declared rime riche, so the run asks a
  // question. A drawn pair is passed over, and printed, in two cases only,
  // each a property of its own words: the check finds its ends already
  // meeting rime riche (no violation at L1/L2, exit 0 or 3), or it cannot
  // place the relation on them (exit 2, SCHEME_UNREADABLE on L1/L2). Any
  // other outcome fails.
  const racePassed = [];
  let raceDraft = null;
  for (let i = 0; i + 1 < 12 && !raceDraft; i += 2) {
    const pair = raceDrawn.slice(i, i + 2);
    const checked = await a.callTool(
      { name: 'lyric_check', arguments: { lines: pair, ...RACE } },
      undefined,
      { timeout: 120000 }
    );
    const v = verdict(checked);
    const found = [...(v.findings || []), ...(v.unreadable_findings || [])];
    const missed = found.some((f) => f.code === 'SCHEME_VIOLATION' && `${f.locations}` === '1,2');
    const unplaced =
      v.exit_code === 2 &&
      found.some(
        (f) => f.code === 'SCHEME_UNREADABLE' && /^L1\/L2 are mandated together/.test(f.message)
      );
    if (missed) {
      raceDraft = pair;
    } else if (unplaced) {
      racePassed.push(`${i}: exit 2, rime riche cannot be placed on L1/L2`);
    } else if (v.exit_code === 0 || v.exit_code === 3) {
      racePassed.push(`${i}: exit ${v.exit_code}, its ends already meet rime riche`);
    } else {
      assert.fail(
        `draw seed ${drawSeed}, race pair ${i}: neither missed, met nor unplaced: ` +
          JSON.stringify(v).slice(0, 2000)
      );
    }
  }
  assert.ok(raceDraft, `draw seed ${drawSeed}: no drawn pair misses rime riche [${racePassed}]`);
  console.log(`race pair: draw seed ${drawSeed}, passed over [${racePassed.join('; ')}]`);
  const [budgetAnswer, otherA, otherB, answerA, answerB, staleAnswer] = raceDrawn.slice(12);
  const initial = verdict(
    await call(a, {
      ...RACE,
      draft: raceDraft,
      writer: 'interview',
      max_rounds: 1,
      backtrack: 0,
    })
  );
  assert.equal(initial.exit_code, 4);
  assert.equal(initial.run_revision, 1);
  const saved = structuredClone(RUNS.byId(initial.run_id));
  assert.equal(saved.decl.attempts, 1);
  const movedBudget = await call(a, {
    run_id: initial.run_id,
    run_revision: 1,
    attempts: 2,
    answer: budgetAnswer,
  });
  assert.equal(movedBudget.isError, true);
  assert.match(movedBudget.content[0].text, /attempts/);
  const movedDraft = await call(a, {
    run_id: initial.run_id,
    run_revision: 1,
    draft: [otherA, otherB],
    answer: budgetAnswer,
  });
  assert.equal(movedDraft.isError, true);
  assert.match(movedDraft.content[0].text, /original replay draft/);
  assert.deepEqual(RUNS.byId(initial.run_id).draft, saved.draft);
  const [first, second] = await Promise.all([
    call(a, {
      run_id: initial.run_id,
      run_revision: 1,
      scheme: 'AA', // resend only part of the declaration; carry the relation
      answer: answerA,
    }),
    call(b, {
      run_id: initial.run_id,
      run_revision: 1,
      scheme: 'AA', // resend only part of the declaration; carry the relation
      answer: answerB,
    }),
  ]);
  assert.equal([first, second].filter((r) => r.isError).length, 1);
  const refused = [first, second].find((r) => r.isError);
  assert.match(refused.content[0].text, /RUN_BUSY|stale run revision/);
  const accepted = verdict([first, second].find((r) => !r.isError));
  assert.equal(accepted.run_revision, 2);
  assert.ok(accepted.folded, 'run_id plus a separate answer returns its actual fold receipt');
  const retained = RUNS.byId(initial.run_id);
  assert.equal(retained.revision, 2);
  const stale = await call(b, {
    run_id: initial.run_id,
    run_revision: 1,
    answer: staleAnswer,
  });
  assert.equal(stale.isError, true);
  assert.match(stale.content[0].text, /stale run revision/);
  assert.equal(RUNS.byId(initial.run_id).revision, 2);
  const nearCapacity = decodeState(initial.state);
  // ~~repeat(15500)~~ (403 KB, between the old 384 KiB working cap and the
  // 448 KiB worker limit) -> repeat(40800) (1.06 MB, between the 1 MiB working
  // cap and the 1088 KiB worker limit) since the caps rose 2026-10-04.
  nearCapacity.capacity_test_evidence = 'retained journal evidence '.repeat(40800);
  const stopped = verdict(
    await call(a, {
      state: encodeState(nearCapacity),
      answer: answerA,
    })
  );
  assert.equal(stopped.exit_code, 3);
  assert.equal(stopped.status, 'journal_capacity');
  assert.equal(stopped.certified, false);
  assert.equal(stopped.new_run_required, true);
  assert.deepEqual(stopped.final_draft, saved.draft);
  const recovery = decodeState(stopped.state);
  assert.equal(recovery.new_run_required, true);
  assert.equal(recovery.capacity_test_evidence, nearCapacity.capacity_test_evidence);
  assert.equal(recovery.pending.answer, answerA);
  const replayCapacity = await call(a, { state: stopped.state });
  assert.equal(replayCapacity.isError, true);
  assert.match(replayCapacity.content[0].text, /JOURNAL_CAPACITY/);
  console.log(
    'PASS real MCP + real Python: immutable defaults/input; one concurrent continuation; stale revision refused; capacity stop preserves exact artifact and journal and refuses replay.'
  );
  // The seed 1, 24-line liveness regression. The original nine independent
  // briefs exceeded the journal limit; after admitting the first ones, the
  // real replay/verify walk must still reach the omitted questions. These
  // unchanged answers deliberately fix nothing: no accepted edit can
  // silently close the remaining obligations on this liveness control. That
  // holds only while the plan declares no return, since an unchanged answer
  // is applied to its whole return class (`apply_candidate`, M-201) and
  // repairs a broken return; the plan is read and checked for that below.
  //
  // The draft is drawn (the owner's rule, 1 Dec 2026), placed so lines 18 and
  // 20-24 repeat lines 17 and 1-5. That keeps the typed draft's shape; with
  // no return declared the copies are not returns, and nothing is judged on
  // them as one. Until 85cae190d8 the draft was typed and the batch's
  // members were a pinned list, [3, 7, 9, 10, 13, 20, 22, 24], with its
  // repin history in that file. The members now follow from the engine:
  // the grade marks a broken pair on its later line, and the batch admits a
  // brief only when its line is unrelated to every line already chosen or
  // left out (`prefetch`, after `_related`, in lyric_harness.py), so with no
  // return and no two groups sharing a line each group adds its earliest
  // flagged line. A drawn candidate is graded alone, under the same plan;
  // it is used only when it breaks every pair of every declared group and
  // carries no flag on a line of its own, as the typed draft did, so the
  // rest of the walk is the one measured. A candidate whose words meet a
  // group pair, whose declared relation the grade cannot place on a group
  // pair, or whose lines carry a passable flag is passed over and printed
  // before the run starts; any other flag fails. The premises are asserted
  // on the candidate used, so a moved engine part fails there, not as a
  // mismatched batch.
  // REPINNED 2026-12-07: a plan that names no form draws a catalog shape by
  // its seed now (owner's ruling, "Yes if one is not named pick with a
  // seed"), where it got the built-in `open` before. REPINNED 2026-12-08: a
  // request that names a length draws among the catalog settings that fit
  // that length (3PO's review of #1063), so ~~seed 1~~ no longer draws the
  // shape the walk was measured on. The seed is now the first whose 24-line
  // plan meets the walk's premises: it declares no return, no two of its
  // groups share a line, and every line has room for the longest drawn line
  // (the "up to" row of its brief, `line_syllable_ceiling`). The lines are
  // drawn at 10 syllables or fewer (~~`words: '5-8'` alone~~).
  // Each group draws its own rhyme kind, and some kinds have no place on a
  // drawn line's words, so every group is declared perfect rhyme through the
  // per-group choice the website offers (`group_types`): the walk below is
  // about how a run continues, not about which kind a group takes.
  const SPLIT_LINES = 24;
  const SPLIT_SYLLABLES = '6-10';
  const PERFECT = Number(
    execFileSync(
      process.env.LYRIC_PYTHON || 'python3',
      ['-c', 'from quality import relations as R; print(list(R.REGISTRY).index("perfect rhyme"))'],
      { cwd: new URL('../lyric-harness', import.meta.url).pathname, encoding: 'utf8' }
    ).trim()
  );
  // The premises are read off the plan the walk runs under: every group
  // declared perfect rhyme, which can place a group's lines differently from
  // the plan with each group's kind drawn.
  const SPLIT_SEED = Number(
    execFileSync(
      process.env.LYRIC_PYTHON || 'python3',
      [
        '-c',
        [
          'import json, sys',
          'from quality.plan import make_plan, PlanRefused, line_syllable_ceiling',
          'lines, longest, perfect = json.loads(sys.argv[1])',
          'def fits(plan):',
          '    groups = [g.split(",") for g in plan["groups"].split(";") if g]',
          '    members = [m for g in groups for m in g]',
          '    room = min(line_syllable_ceiling(s["duration"] * plan["subdivision"])',
          '               for s in plan["line_slots"])',
          '    return (groups and not plan["returns"]',
          '            and len(members) == len(set(members)) and room >= longest)',
          'for seed in range(1, 400):',
          '    try:',
          '        drawn = make_plan(seed, lines=lines)',
          '        types = [{"group": i + 1, "type": perfect}',
          '                 for i in range(len(drawn["relations"] or {}))]',
          '        plan = make_plan(seed, lines=lines, group_types=types)',
          '    except PlanRefused:',
          '        continue',
          '    if fits(plan):',
          '        print(seed)',
          '        break',
          'else:',
          '    print(0)',
        ].join('\n'),
        JSON.stringify([SPLIT_LINES, Number(SPLIT_SYLLABLES.split('-')[1]), PERFECT]),
      ],
      { cwd: new URL('../lyric-harness', import.meta.url).pathname, encoding: 'utf8' }
    ).trim()
  );
  assert.ok(
    SPLIT_SEED > 0,
    `PREMISE: no seed in 1..399 plans ${SPLIT_LINES} lines with no return, no shared line and room for ${SPLIT_SYLLABLES} syllables`
  );
  const SPLIT_BASE = { seed: SPLIT_SEED, lines: SPLIT_LINES };
  const planOf = async (args) =>
    verdict(
      await a.callTool({ name: 'lyric_plan', arguments: args }, undefined, {
        timeout: 120000,
      })
    );
  const SPLIT_PLAN = {
    ...SPLIT_BASE,
    group_types: Object.keys((await planOf(SPLIT_BASE)).plan.relations || {}).map((_, i) => ({
      group: i + 1,
      type: PERFECT,
    })),
  };
  const planned = await planOf(SPLIT_PLAN);
  assert.equal(planned.plan.returns, '', 'the split plan declares no return');
  const splitGroups = planned.plan.groups.split(';').map((g) =>
    g
      .split(',')
      .map((m) => parseInt(m, 10))
      .sort((x, y) => x - y)
  );
  const grouped = splitGroups.flat();
  assert.equal(new Set(grouped).size, grouped.length, "no two of the plan's groups share a line");
  const groupPairs = splitGroups.flatMap((g) =>
    g.flatMap((x, i) => g.slice(i + 1).map((y) => [x, y]))
  );
  const REPEATS = { 18: 17, 20: 1, 21: 2, 22: 3, 23: 4, 24: 5 };
  const DISTINCT = SPLIT_PLAN.lines - Object.keys(REPEATS).length;
  const SPLIT_CANDIDATES = 40;
  const splitDrawn = drawLines({
    n: SPLIT_CANDIDATES * DISTINCT,
    tag: 'run_continuation/split',
    words: '5-8',
    syllables: SPLIT_SYLLABLES,
    plain: true,
    readable: true,
    keyed: true,
  }).lines.map((d) => d.line);
  const splitPassed = [];
  let splitDraft = null;
  let splitCandidate = -1;
  let splitDecided = [];
  for (let k = 0; k < SPLIT_CANDIDATES && !splitDraft; k++) {
    const own = splitDrawn.slice(k * DISTINCT, (k + 1) * DISTINCT);
    const draft = [];
    for (let n = 1, next = 0; n <= SPLIT_PLAN.lines; n++)
      draft.push(REPEATS[n] ? draft[REPEATS[n] - 1] : own[next++]);
    const graded = verdict(
      await a.callTool({ name: 'lyric_grade', arguments: { ...SPLIT_PLAN, draft } }, undefined, {
        timeout: 120000,
      })
    );
    assert.equal(graded.plan_sha256, planned.plan_sha256, 'the grade reads the same plan');
    // A declared relation the grade cannot place on a group pair's words.
    const unplaced = (graded.unreadable_findings || [])
      .filter((f) => f.code === 'SCHEME_UNREADABLE')
      .map((f) => (f.message.match(/^L(\d+)\/L(\d+) are mandated together/) || []).slice(1))
      .filter((m) => m.length && groupPairs.some((pair) => `${pair}` === `${m}`));
    if (graded.exit_code === 2 && unplaced.length) {
      const pairs = unplaced.map((m) => `L${m[0]}/L${m[1]}`);
      splitPassed.push(`${k}: no coordinates for its declared relation on ${pairs}`);
      continue;
    }
    assert.equal(graded.exit_code, 3, graded.report);
    const flags = graded.findings.filter((f) => f.severity === 'flag');
    const others = flags.filter((f) => f.code !== 'SCHEME_VIOLATION');
    const strange = others.filter((f) => !PASSABLE.has(f.code));
    assert.deepEqual(strange, [], `draw seed ${drawSeed}, split candidate ${k}`);
    const onLines = others.filter((f) => f.locations.length);
    if (onLines.length) {
      splitPassed.push(`${k}: its lines carry ${onLines.map((f) => `${f.code}[${f.locations}]`)}`);
      continue;
    }
    const broken = new Set(
      flags.filter((f) => f.code === 'SCHEME_VIOLATION').map((f) => `${f.locations}`)
    );
    const met = groupPairs.filter((pair) => !broken.has(`${pair}`));
    if (met.length) {
      splitPassed.push(`${k}: its words meet ${met.map((pair) => pair.join('/'))}`);
      continue;
    }
    // The premise the expected batch stands on: the grade's decisions are
    // every group member but the first (a broken pair marked on its later
    // line), as its own WHAT TO CHANGE list states them.
    const decided = [...graded.report.matchAll(/^\s+\d+\. SCHEME_VIOLATION — L(\d+)$/gm)]
      .map((m) => Number(m[1]))
      .sort((x, y) => x - y);
    assert.deepEqual(
      decided,
      splitGroups.flatMap((g) => g.slice(1)).sort((x, y) => x - y),
      `draw seed ${drawSeed}, split candidate ${k}: the grade decides every member but the first`
    );
    splitDraft = draft;
    splitDecided = decided;
    splitCandidate = k;
  }
  assert.ok(
    splitDraft,
    `draw seed ${drawSeed}: no drawn split draft qualified [${splitPassed.join('; ')}]`
  );
  console.log(
    `split draft: draw seed ${drawSeed}, candidate ${splitCandidate}, passed over [${splitPassed.join('; ')}]`
  );
  // Each group's earliest flagged line.
  const originalIndependent = splitGroups
    .map((g) => g.find((n) => splitDecided.includes(n)))
    .sort((x, y) => x - y);
  assert.ok(originalIndependent.length > 0, 'the plan declares a group to ask');
  // Any question before the batch is a tier-2 group rewrite or a tier-1
  // retry of its pivot; ~~the door opened on continuation 16~~ (M-305) the
  // door opens on continuation 0 (measured 2026-09-24). ~~18~~ -> 2.
  // ~~2~~ -> 4 (2026-10-01, any-reading rule; measured): the walk is
  // group [1,5,6,7,8,13], then L1 at attempts 0, 1 and 2, and the door
  // opens on continuation 4 (132238 state bytes).
  // MEASURED 2026-12-08 on the seed the premises pick (5, a drawn shape):
  // the door opens on continuation 0 and the first pivot is rejected after
  // 1 further continuation, so both bounds below hold as they were.
  const BATCH_DOOR_BOUND = 4;
  // ~~8~~ ~~32~~ (M-305: measured 30 continuations after the first batch,
  // behind the group questions and three attempts per pivot of L5..L12) —
  // 2026-09-24: the tail is re-asked on the second batch at continuation 4
  // and folded after 5 (measured), so the pre-M-305 bound of 8 holds again.
  // ~~8~~ -> 10 (2026-09-28, measured): with the tail [19, 21, 23], 19 and
  // 21 are re-asked on the second batch at continuation 4 and folded after
  // 5; 23 rides the third batch at continuation 8 and is folded after 9.
  const TAIL_BOUND = 10;
  const splitOptions = { timeout: TOOL_BUDGET_MS + 30000 };
  const splitCall = async (args) =>
    resumeStopped(
      a,
      await a.callTool({ name: 'lyric_revise', arguments: args }, undefined, splitOptions),
      splitOptions
    );
  let split = verdict(
    await splitCall({
      ...SPLIT_PLAN,
      draft: splitDraft,
      writer: 'interview',
      attempts: 3,
      new_run: true,
    })
  );
  assert.equal(split.exit_code, 4);
  assert.equal(split.plan_sha256, planned.plan_sha256, 'the run reads the plan the grade read');
  let splitState = decodeState(split.state);
  const membersOf = (pending) =>
    pending.kind === 'propose_batch'
      ? pending.record.records.map((r) => r.line)
      : pending.kind === 'propose_group'
        ? pending.record.members
        : [pending.record.line];
  // EVERY QUESTION IS ON THIS PLAN (2026-12-08). Each continued call plans
  // again from the run's recorded declarations. A run that named no shape
  // recorded the built-in `open` one (run_store.js declarationsOf), so its
  // first call asked on the drawn plan and every later call on `open`, whose
  // groups differ (L4 with L6 at seed 5), while the first call's
  // plan_sha256 matched. A continued verdict carries no plan digest, so each
  // question is checked against this plan's own groups and flagged lines.
  const onPlan = (pending, where) => {
    const members = membersOf(pending);
    if (pending.kind === 'propose_group')
      assert.ok(
        splitGroups.some((g) => members.every((n) => g.includes(n))),
        `${where}: the group question [${members}] is inside none of the plan's groups [${planned.plan.groups}]`
      );
    else
      assert.deepEqual(
        members.filter((n) => !splitDecided.includes(n)),
        [],
        `${where}: ${pending.kind} [${members}] asks a line the grade did not flag on this plan`
      );
  };
  onPlan(splitState.pending, 'the first revise call');
  const reached = new Set();
  // Walk to the batch door: answer each group / pivot question with the
  // draft's own line(s) until the first propose_batch appears. A run that
  // never opens the door within the bound fails here with its walk listed,
  // rather than being read as a batch.
  const doorWalk = [];
  let doorHops = 0;
  while (splitState.pending.kind !== 'propose_batch') {
    const members = membersOf(splitState.pending);
    doorWalk.push(`${splitState.pending.kind}[${members}]`);
    for (const n of members) reached.add(n);
    assert.ok(
      doorHops < BATCH_DOOR_BOUND,
      `no propose_batch within ${BATCH_DOOR_BOUND} continuations: ${doorWalk.join(' > ')}`
    );
    assert.equal(split.status, 'awaiting_proposal');
    const answer =
      splitState.pending.kind === 'propose'
        ? splitDraft[members[0] - 1]
        : members.map((n) => `L${n}: ${splitDraft[n - 1]}`).join('\n');
    split = verdict(
      await splitCall({
        run_id: split.run_id,
        run_revision: split.run_revision,
        answer,
      })
    );
    assert.equal(split.exit_code, 4, 'the fresh run is not ended before the batch door');
    splitState = decodeState(split.state);
    onPlan(splitState.pending, `continuation ${doorHops + 1} before the batch`);
    assert.deepEqual(splitState.accepted_lines, splitDraft);
    doorHops++;
  }
  console.log(
    JSON.stringify({
      batch_door_continuation: doorHops,
      walk: doorWalk,
      first_batch: membersOf(splitState.pending),
      state_bytes: Buffer.byteLength(JSON.stringify(splitState), 'utf8'),
    })
  );
  const firstSubset = splitState.pending.record.records.map((r) => r.line);
  // The literal this replaces, and its repin history, are at 85cae190d8.
  assert.deepEqual(firstSubset, originalIndependent);
  const omittedTail = originalIndependent.filter((n) => !firstSubset.includes(n));
  // Every brief fits the journal bound (measured since 2026-10-01; the
  // omitted tails before that are at 85cae190d8), so none is omitted.
  assert.deepEqual(omittedTail, []);
  for (const n of firstSubset) reached.add(n);
  const verifiedFirst = new Map();
  const tailFolded = new Set();
  let continuations = 0;
  for (
    ;
    continuations < TAIL_BOUND &&
    (omittedTail.some((n) => !tailFolded.has(n)) || !verifiedFirst.has(firstSubset[0]));
    continuations++
  ) {
    assert.equal(split.status, 'awaiting_proposal');
    const pending = splitState.pending;
    const members = membersOf(pending);
    const answer =
      pending.kind === 'propose'
        ? splitDraft[members[0] - 1]
        : members.map((n) => `L${n}: ${splitDraft[n - 1]}`).join('\n');
    split = verdict(
      await splitCall({
        run_id: split.run_id,
        run_revision: split.run_revision,
        answer,
      })
    );
    assert.equal(
      split.exit_code,
      4,
      'the original unanswered tail must be reached before any stop'
    );
    splitState = decodeState(split.state);
    onPlan(splitState.pending, `continuation ${continuations + 1} after the batch`);
    assert.deepEqual(splitState.accepted_lines, splitDraft);
    if (split.final_draft) assert.deepEqual(split.final_draft, splitDraft);
    if (continuations === 0) {
      assert.ok(
        Array.isArray(split.folded),
        'the actual batch result reports each supplied answer'
      );
      assert.equal(split.folded.length, firstSubset.length);
      for (const row of split.folded) {
        const measured = splitState.outcomes.find(
          (o) => o.line === row.line && o.attempt === row.attempt && o.round === row.round
        );
        if (measured) {
          assert.equal(row.verdict, 'rejected');
          assert.equal(row.source, 'outcome');
        } else {
          // REPINNED 2026-10-02 (LOOP_REDESIGN.md §2.2 option B): ~~'unknown',
          // 'unverified', no reasons~~ — pending, and still never accepted.
          assert.equal(
            row.verdict,
            'pending',
            'unused attempts cannot label an unvisited answer accepted'
          );
          assert.equal(row.source, 'waiting');
        }
      }
    }
    const next = splitState.pending;
    const asked = membersOf(next);
    for (const n of asked) reached.add(n);
    for (const n of firstSubset) {
      const folded = splitState.answered.propose.find(
        (r) => r.line === n && r.attempt === 0 && r.round === 1
      );
      assert.ok(folded, `first-batch L${n} was folded into the real replay journal`);
      assert.equal(folded.text, splitDraft[n - 1]);
      assert.ok(
        !Object.hasOwn(folded, 'accepted'),
        'an answer record cannot claim it was verified'
      );
      const outcome = splitState.outcomes.find(
        (r) => r.line === n && r.attempt === 0 && r.round === 1
      );
      // Folding happens as soon as the batch answer arrives; verification
      // follows the real linear walk, which can ask L2 before visiting the
      // already-recorded L5. Once visited, its exact outcome must survive.
      if (verifiedFirst.has(n)) assert.deepEqual(outcome, verifiedFirst.get(n));
      if (outcome) {
        assert.equal(
          outcome.accepted,
          false,
          'unchanged answers cannot be recorded as improvements'
        );
        assert.ok(outcome.reasons.length > 0);
        verifiedFirst.set(n, structuredClone(outcome));
      }
    }
    for (const n of omittedTail) {
      const folded = splitState.answered.propose.find(
        (r) => r.line === n && r.attempt === 0 && r.round === 1
      );
      if (folded) {
        assert.ok(reached.has(n), 'a tail answer cannot appear before its actual question');
        assert.equal(folded.text, splitDraft[n - 1]);
        tailFolded.add(n);
      }
    }
    console.log(
      JSON.stringify({
        split_continuation: continuations + 1,
        question_kind: next.kind,
        asked,
        answered: splitState.answered.propose.map((r) => r.line),
        rejected_first_subset: [...verifiedFirst.keys()],
        unvisited_first_subset: firstSubset.filter((n) => !verifiedFirst.has(n)),
        omitted_tail_folded: [...tailFolded],
        accepted_draft_sha256: createHash('sha256')
          .update(JSON.stringify(splitState.accepted_lines))
          .digest('hex'),
      })
    );
  }
  assert.ok(
    omittedTail.every((n) => reached.has(n)),
    'every original omitted question is eventually asked'
  );
  assert.deepEqual(splitState.accepted_lines, splitDraft);
  assert.ok(
    verifiedFirst.has(firstSubset[0]),
    'the real walk visited and rejected the first pivot'
  );
  assert.deepEqual(
    [...tailFolded].sort((x, y) => x - y),
    omittedTail
  );
  assert.ok(
    verifiedFirst.size < firstSubset.length,
    'later first-batch answers remain recorded but unvisited at this stop'
  );
  console.log(
    `PASS actual seed${SPLIT_SEED}/${SPLIT_LINES} split liveness at attempts3: batch door on continuation ${doorHops}, first [${firstSubset}] retained, pivot rejected, omitted [${omittedTail}] reasked and folded after ${continuations} further continuation(s); exact draft preserved; actual batch results keep future unvisited answers unknown.`
  );
} finally {
  _workerInternals.kill();
  for (const peer of peers) {
    await peer.client.close();
    await peer.server.close();
  }
}
