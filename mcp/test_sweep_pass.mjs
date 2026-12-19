// An actual WorkflowSessions/SDK/native sweep. The fixture bounds a program
// drawn prefix and contributes only a cut boundary; it does not return evidence.
import assert from 'node:assert/strict';
import { randomBytes, randomInt } from 'node:crypto';
import { mkdtempSync, rmSync, statSync } from 'node:fs';
import { TOOL_BUDGET_MS, toolDeliveryReserveMs } from './budget.js';
import { tmpdir } from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { JOB_STORE_WIRE_LIMITS, JobStore, requestDigest } from './job_store.js';
import { LYRIC_TOOL_SCHEMAS, MAX_WRITE_LINES } from './lyric_tools.js';
import { MAX_SWEEP_START } from './lyric_workflow.js';
import { sweepCount } from './lyric_form.js';
import { SESSION_STORE_LIMITS, WorkflowSessions, executeNative, sweepWholeUnitMs, verdictOf } from './workflow_sessions.js';
import { requestContext, withExecutionContext } from './execution_context.js';
import { applyNativeSweepRows, createSweepSaveReserve, sweepMissedCommitRoute } from './sweep_pass_primitives.js';
import { sweepCompletionBody } from './sweep_save_payload.js';
import { sweepPassEvidenceSizing } from './sweep_pass_evidence_sizing.js';

test('B2 timing tuning leaves one whole unit and stops confirmed repeat misses', () => {
  const seed = randomInt(MAX_SWEEP_START + 1);
  const width = sweepCount(seed, LYRIC_TOOL_SCHEMAS.lyric_sweep.count);
  console.log(JSON.stringify({ sweep_control_seed: seed }));
  const unit = width;
  const budget = unit * (unit + 1);
  let now = 0;
  const reserve = createSweepSaveReserve({floorMs:1,now:()=>now});
  const start = reserve.start();
  now = 2 * budget;
  reserve.committed(start);
  assert.equal(reserve.observedWorst(), now);
  assert.equal(budget - reserve.admissionAllowance({callMs:budget,unitMs:unit}),unit);
  const id = String(seed);
  const first = sweepMissedCommitRoute({previousMisses:0,operationId:id,waitSeconds:width});
  assert.deepEqual(first.outcome.call,{tool:'resume_operation',args:{operation_id:id}});
  const second = sweepMissedCommitRoute({
    previousMisses:first.consecutiveMisses,operationId:id,waitSeconds:width,
  });
  assert.equal(second.blocked,true);
  assert.equal(second.retry_after_seconds,width);
  assert.deepEqual(second.outcome.call,{tool:'get_operation',args:{operation_id:id}});
});

test('B2 native cut/status/reopen is identical to independently uncut program-drawn stretch', async () => {
  const seed = randomInt(MAX_SWEEP_START + 1);
  const length = randomInt(2, 5);
  const cut = randomInt(1, length);
  console.log(JSON.stringify({ sweep_native_seed:seed, length, cut }));
  const base = mkdtempSync(path.join(tmpdir(),'b2-native-parity-'));
  const request = {};
  let virtualTime = 0;
  let simulatedSlowSave = false;
  const saveClock = createSweepSaveReserve({floorMs:toolDeliveryReserveMs(TOOL_BUDGET_MS),now:()=>virtualTime});
  function sessionsFor(dir, forcedCut) {
    const store = new JobStore(dir);
    const complete = store.complete.bind(store);
    store.complete = (id, status, body) => {
      const committed = complete(id, status, body);
      if (!simulatedSlowSave && verdictOf(body.result)?.sweep_pass === 'cut') {
        simulatedSlowSave = true;
        virtualTime += TOOL_BUDGET_MS * length;
      }
      return committed;
    };
    return new WorkflowSessions({
      store, sweepSaveClock:saveClock,
      drawSweepStart:()=>seed,
      sweepPassFixture:()=>({length,cutAfter:forcedCut,induceNoHit:true}),
    });
  }
  async function submit(sessions, sid, args) {
    const accepted = sessions.submit(sid,'lyrics','lyric_sweep',args);
    await sessions.active.get(accepted.operation_id);
    return sessions.status(accepted.operation_id,'lyrics',{deliver:true});
  }
  try {
    const cutDir = path.join(base,'cut');
    let sliced = sessionsFor(cutDir,cut);
    const initial = sliced.open('lyrics',{phase:'create'}).session_id;
    const first = await submit(sliced,initial,request);
    const v1 = verdictOf(first.tool_result);
    assert.equal(v1.sweep_pass,'cut');
    assert.equal(v1.exit_code,4);
    assert.deepEqual(first.outcome.call,{tool:'lyric_sweep',args:request});
    const firstCursor = sliced.store.get(first.operation_id).response.body.session.sweep_pass.cursor;
    assert.equal(firstCursor.index,cut);
    assert.equal(firstCursor.witnessed,false);
    assert(simulatedSlowSave);
    assert(saveClock.observedWorst() > TOOL_BUDGET_MS);
    sliced = sessionsFor(cutDir,cut);
    const read = sliced.status(first.operation_id,'lyrics',{deliver:true});
    assert.deepEqual(read.outcome,first.outcome);
    const ended = await submit(sliced,read.session_id,read.outcome.call.args);
    const left = verdictOf(ended.tool_result);
    const cutClosed = sliced.store.get(ended.operation_id).response.body.session.sweep_pass.completedWindows;
    assert.equal(cutClosed[0].index,length);

    const whole = sessionsFor(path.join(base,'whole'),null);
    const original = whole.open('lyrics',{phase:'create'}).session_id;
    const observed = await submit(whole,original,request);
    const right = verdictOf(observed.tool_result);
    const uncutClosed = whole.store.get(observed.operation_id).response.body.session.sweep_pass.completedWindows;
    assert.equal(left.sweep_pass,'empty'); assert.equal(right.sweep_pass,'empty');
    assert.equal(left.exit_code,2); assert.equal(right.exit_code,2);
    assert.deepEqual(left.catalog_sweep,right.catalog_sweep);
    assert.equal(cutClosed[0].packed,uncutClosed[0].packed);
    assert.deepEqual(ended.outcome,observed.outcome);
  } finally { rmSync(base,{recursive:true,force:true}); }
});

test('B2 repeated injected commit misses stop on the same operation without redispatch', async () => {
  // This injects the missed-settlement boundary, not a native verdict.
  const seed = randomInt(MAX_SWEEP_START + 1);
  const request = {};
  const seen = [];
  const directory = mkdtempSync(path.join(tmpdir(),'b2-repeat-miss-'));
  try {
    const sessions = new WorkflowSessions({
      store:new JobStore(directory),
      drawSweepStart:()=>seed,
      execute:async (session,tool,args) => {
        seen.push({tool,args:structuredClone(args)});
        const misses = (session.sweep_pass?.misses ?? 0) + 1;
        return {session:{...session,sweep_pass:{...session.sweep_pass,misses}},
          result:{content:[{type:'text',text:JSON.stringify({
            exit_code:4,sweep_pass:'missed_commit',
          })}]}};
      },
    });
    const sid = sessions.open('lyrics',{phase:'create'}).session_id;
    const pending = sessions.submit(sid,'lyrics','lyric_sweep',request);
    await sessions.active.get(pending.operation_id);
    const first = sessions.status(pending.operation_id,'lyrics',{deliver:true});
    assert.deepEqual(first.outcome.call,{tool:'resume_operation',args:{operation_id:pending.operation_id}});
    const resumed = sessions.resume(first.operation_id,'lyrics');
    await sessions.active.get(resumed.operation_id);
    const done = sessions.status(resumed.operation_id,'lyrics',{deliver:true});
    assert.deepEqual(done.outcome.call,{tool:'get_operation',args:{operation_id:resumed.operation_id}});
    assert(done.retry_after_seconds > 0);
    assert.equal(done.resumable,false);
    assert.equal(done.session_id,undefined);
    try { sessions.resume(done.operation_id,'lyrics'); }
    catch (error) { assert.equal(error.code,'SWEEP_STORAGE_WAIT'); }
    assert.equal(seen.length,2);
    assert.deepEqual(seen[0],seen[1]);
    assert.equal(seen[1].args.want,undefined);
  } finally { rmSync(directory,{recursive:true,force:true}); }
});

test('B2 preserves the genuine native first witness and admitted plan call', async () => {
  const seed = randomInt(MAX_SWEEP_START + 1);
  console.log(JSON.stringify({ sweep_positive_native_seed:seed }));
  const dir = mkdtempSync(path.join(tmpdir(),'b2-native-witness-'));
  try {
    const sessions = new WorkflowSessions({
      store:new JobStore(dir),drawSweepStart:()=>seed,
    });
    const opening = sessions.open('lyrics',{phase:'create'});
    const queued = sessions.submit(opening.session_id,'lyrics','lyric_sweep',{});
    await sessions.active.get(queued.operation_id);
    const receipt = sessions.status(queued.operation_id,'lyrics',{deliver:true});
    const verdict = verdictOf(receipt.tool_result);
    assert.equal(verdict.exit_code,0);
    assert(verdict.accepted_shown?.length);
    assert.equal(receipt.outcome.call.tool,'lyric_plan');
    assert.equal(receipt.outcome.call.args.seed,verdict.accepted_shown[0]);
    const own = sessions.store.get(queued.operation_id).response.body.session.sweep_evidence;
    assert.equal(own.witness.witnessed,true);
    assert(own.witness.index > 0);
  } finally { rmSync(dir,{recursive:true,force:true}); }
});

test('a supplied automatic sweep keeps independent stock no-hit wording and has no B2 intent', async () => {
  const seed = randomInt(MAX_SWEEP_START + 1);
  const schema = LYRIC_TOOL_SCHEMAS.lyric_sweep;
  const width = sweepCount(seed, schema.count);
  // Draw within the smallest supported line domain to bound both genuine
  // stock sweeps; the ceiling predicate is computed, not a picked value.
  const lines = randomInt(schema.lines.minValue,
    Math.min(schema.lines.maxValue, schema.lines.minValue + 1) + 1);
  const request = {lines, want:[`lines>=${MAX_WRITE_LINES + 1}`]};
  console.log(JSON.stringify({ supplied_stock_seed:seed,width,lines }));
  const base = mkdtempSync(path.join(tmpdir(),'b2-supplied-stock-'));
  const exact = v => ({
    exit_code:v.exit_code, report:v.report, meaning:v.meaning,
    refusal:v.refusal, outcome:v.outcome, catalog_sweep:v.catalog_sweep,
    planner_refusals:v.planner_refusals, more_planner_refusals:v.more_planner_refusals,
  });
  try {
    const baseline = new WorkflowSessions({store:new JobStore(path.join(base,'baseline'))});
    const baseSession = baseline.fresh('lyrics',{phase:'create'});
    // There is no HTTP/WorkflowSessions operation or private B2 admission
    // here. This separately invokes the existing stock tool projection.
    const unmodified = await withExecutionContext({
      originalSweep:request,originalLyricArgs:request,
    }, () => executeNative(baseSession,'lyric_sweep',{...request,seed_from:seed,count:width}));
    const old = verdictOf(unmodified.result);
    assert.equal(old.exit_code,2);
    assert.equal(old.sweep_pass,undefined);

    const active = new WorkflowSessions({
      store:new JobStore(path.join(base,'active')),
      drawSweepStart:()=>seed,
      sweepPassFixture:()=>{throw new Error('supplied field entered B2');},
      execute:(session, tool, args) => {
        assert.equal(requestContext().sweepAdmission,undefined);
        assert.deepEqual(args,{...request,seed_from:seed,count:width});
        return executeNative(session,tool,args);
      },
    });
    const opening = active.open('lyrics',{phase:'create'});
    const pending = active.submit(opening.session_id,'lyrics','lyric_sweep',request);
    await active.active.get(pending.operation_id);
    const stored = active.store.get(pending.operation_id);
    assert.equal(stored.intent.sweep_pass_admission,undefined);
    assert.equal(stored.response.body.session.sweep_pass,undefined);
    assert.deepEqual(exact(verdictOf(stored.response.body.result)),exact(old));
  } finally { rmSync(base,{recursive:true,force:true}); }
});

test('a supplied sweep with exhausted stock damage keeps its raw fault and no B2 retry', async () => {
  // Induced unusable receipt (not a native no-hit result); exercise the
  // existing one B3 replacement, not a new B2 retry.
  const seed = randomInt(MAX_SWEEP_START + 1);
  const width = sweepCount(seed,LYRIC_TOOL_SCHEMAS.lyric_sweep.count);
  const stock = { exit_code:2, sweep_outcome:'arguments refused',
    catalog_sweep:{settings:width,planned_settings:width},
    report:'Induced existing stock damage control.' };
  const recordResult = {content:[{type:'text',text:JSON.stringify(stock)}]};
  const request = {want:[`lines>=${MAX_WRITE_LINES + 1}`]};
  const dir = mkdtempSync(path.join(tmpdir(),'b2-stock-fault-'));
  let dispatched = 0;
  console.log(JSON.stringify({supplied_stock_fault_seed:seed,width}));
  try {
    const sessions = new WorkflowSessions({
      store:new JobStore(dir),drawSweepStart:()=>seed,
      sweepPassFixture:()=>{throw new Error('supplied fault entered B2');},
      execute:async (session,tool,args) => {
        assert.equal(requestContext().sweepAdmission,undefined);
        assert.equal(tool,'lyric_sweep');
        assert.deepEqual(args.want,request.want);
        dispatched += 1;
        return {session,result:structuredClone(recordResult)};
      },
    });
    const first = sessions.open('lyrics',{phase:'create'});
    const a = sessions.submit(first.session_id,'lyrics','lyric_sweep',request);
    await sessions.active.get(a.operation_id);
    const prior = sessions.status(a.operation_id,'lyrics',{deliver:true});
    assert.equal(prior.outcome.call.tool,'lyric_sweep');
    assert.deepEqual(prior.outcome.call.args.want,request.want);
    const b = sessions.submit(prior.session_id,'lyrics','lyric_sweep',prior.outcome.call.args);
    await sessions.active.get(b.operation_id);
    const ended = sessions.status(b.operation_id,'lyrics',{deliver:true});
    const saved = sessions.store.get(b.operation_id);
    assert.equal(saved.intent.sweep_original_given,true);
    assert.equal(saved.intent.sweep_pass_admission,undefined);
    assert.deepEqual(saved.response.body.result,recordResult);
    assert.deepEqual(verdictOf(ended.tool_result),stock);
    assert.equal(ended.outcome?.call,undefined);
    assert.equal(dispatched,2);
  } finally { rmSync(dir,{recursive:true,force:true}); }
});

test('the maximum actual manifest extent is a real sized completion and reopens', async () => {
  // Sizing only: no synthetic counts are asserted as real search evidence.
  const extent = await sweepPassEvidenceSizing();
  const width = sweepCount(extent.seed,LYRIC_TOOL_SCHEMAS.lyric_sweep.count);
  console.log(JSON.stringify({sizingOnly:true,width,...extent}));
  const bytes = Buffer.alloc(extent.windowBytes);
  for (let i=0;i<bytes.length;i+=extent.entryBytes) {
    bytes[i]=2; bytes[i+1]=width; bytes[i+2]=width; bytes[i+3]=0;
  }
  const packed = bytes.toString('base64');
  assert.equal(Buffer.byteLength(packed),extent.encodedWindowBytes);
  assert(extent.maximumPackedBytes < JOB_STORE_WIRE_LIMITS.checkpointBytes);
  const dir = mkdtempSync(path.join(tmpdir(),'b2-sized-save-'));
  try {
    const store = new JobStore(dir,SESSION_STORE_LIMITS);
    const sessions = new WorkflowSessions({store});
    const session = sessions.fresh('lyrics',{phase:'create'});
    const id = randomBytes(32).toString('hex');
    const root = randomBytes(32).toString('hex');
    const expected = requestDigest({});
    const ordinal = extent.windows-1;
    const closed = Array.from({length:extent.windows},(_,i)=>{
      const identity=requestDigest([root,i,extent.seed,width]);
      return {version:1,identity,index:extent.settings,packed,witnessed:false,
        proof:requestDigest([identity,extent.settings,packed])};
    });
    session.sweep_pass = {root,window:ordinal,cursor:null,width,resetUsed:false,misses:0,
      operation:id,completedWindows:closed,expected,stopped:true,branch:'empty'};
    const last = closed.at(-1);
    assert.equal(applyNativeSweepRows({
      prefix:{index:last.index,packed:last.packed},
      record:{version:1,scope:last.identity,first:last.index,rows:[[2,width,width,0]]},
      identity:last.identity,hash:requestDigest,width,settingCount:extent.settings,
    }),null,'the first row outside the compiled manifest may never fit');
    const shape = {
      exit_code:2,sweep_pass:'empty',
      catalog_sweep:{settings:extent.settings,planned_settings:extent.settings},
      outcome:{kind:'next_call',by:'writer',call:{tool:'begin_lyrics',args:{phase:'create'}}},
    };
    const bodyFor = report => sweepCompletionBody(session,
      {content:[{type:'text',text:JSON.stringify({...shape,report})}]},null);
    const intent = {request_id:id,integration:'chatgpt-v1',
      action:{tool:'lyric_sweep',arguments:{},resumed:false},
      effective_seed_from:extent.seed,effective_count:width,
      sweep_pass_admission:{version:1,root,window:ordinal,resetUsed:false,sourceOperation:null,
        submitted:expected,seed:extent.seed,width}};
    store.begin(id,intent,{}, {session});
    const pending = store.get(id);
    const pendingBytes = store.sizeOf(id);
    // Only storage timing: fill the existing legal report string, without
    // claiming any full-length native report or manufactured search evidence.
    const deficit = JOB_STORE_WIRE_LIMITS.responseBytes -
      Buffer.byteLength(JSON.stringify(bodyFor('')));
    assert(deficit > 0);
    const body = bodyFor('x'.repeat(deficit));
    assert.equal(Buffer.byteLength(JSON.stringify(body)),JOB_STORE_WIRE_LIMITS.responseBytes);
    assert(pendingBytes + JOB_STORE_WIRE_LIMITS.responseBytes <= JOB_STORE_WIRE_LIMITS.maxRecordBytes);
    const tooLarge = bodyFor('x'.repeat(deficit+1));
    assert.equal(Buffer.byteLength(JSON.stringify(tooLarge)),JOB_STORE_WIRE_LIMITS.responseBytes+1);
    assert.throws(() => store.complete(id,200,tooLarge),
      (error) => error.code === 'JOB_PAYLOAD_TOO_LARGE');
    assert.deepEqual(store.get(id),pending,'an oversized response cannot advance the pending receipt');
    const reserve = createSweepSaveReserve({
      floorMs:toolDeliveryReserveMs(TOOL_BUDGET_MS),now:()=>performance.now(),
    });
    const began=reserve.start();
    store.complete(id,200,body);
    const observed=reserve.committed(began);
    const size=statSync(path.join(dir,id+'.json')).size;
    const reopened = new JobStore(dir,SESSION_STORE_LIMITS).get(id);
    assert.equal(reopened.state,'completed');
    assert.deepEqual(reopened.response.body,body);
    assert.equal(Buffer.byteLength(JSON.stringify(reopened)),size);
    assert(size <= JOB_STORE_WIRE_LIMITS.maxRecordBytes);
    assert(Buffer.byteLength(JSON.stringify(body)) <= JOB_STORE_WIRE_LIMITS.responseBytes);
    assert(reserve.allowance() >= observed);
    assert(reserve.admissionAllowance({
      callMs:TOOL_BUDGET_MS,unitMs:sweepWholeUnitMs,
    }) <= TOOL_BUDGET_MS - sweepWholeUnitMs);
    console.log(JSON.stringify({sizingOnly:true,recordBytes:size,pendingBytes,
      responseBytes:JOB_STORE_WIRE_LIMITS.responseBytes,observeMs:observed}));
  } finally { rmSync(dir,{recursive:true,force:true}); }
});
