"""Supplied-fields measurement only, not for merge; see #1087.
This is a bounded observation of stock calls, not the proposed production router.
"""
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import unittest


NODE = r"""
import assert from 'node:assert/strict';
import {randomInt} from 'node:crypto';
import {performance} from 'node:perf_hooks';
import path from 'node:path';
import {createRequire} from 'node:module';
const {z} = createRequire(new URL('./mcp/workflow_sessions.js', import.meta.url))('zod');
import {automaticFormCandidates} from './mcp/lyric_form.js';
import {JobStore} from './mcp/job_store.js';
import {admitLyricCall, LYRIC_TOOL_SCHEMAS} from './mcp/lyric_tools.js';
import {catalogSelection, emptySweepStart, MAX_SWEEP_START, sweepRefusal} from './mcp/lyric_workflow.js';
import {WorkflowSessions, verdictOf} from './mcp/workflow_sessions.js';

const emit = (event, fields) => console.log('SUPPLIED_CENSUS ' + JSON.stringify({event, ...fields}));
const clock = performance.now.bind(performance);
const [mode, dir] = process.argv.slice(1);
const draw = () => randomInt(MAX_SWEEP_START + 1);
const schema = z.object(LYRIC_TOOL_SCHEMAS.lyric_sweep).partial({seed_from:true, count:true}).strict();
const seed = draw();
const catalog = await automaticFormCandidates({seed_from:seed});
const fixed = catalog.filter(c => c.sections.every(s => Number.isInteger(s.lines)));
const total = c => c.sections.reduce((n,s) => n+s.lines,0);
assert(fixed.length > 1);
const a = fixed[0]; // the catalog traversal, not a named form chosen for the test
const differing = fixed.find(c => total(c) !== total(a));
assert(differing);
const named = catalogSelection({song_form:a});
if (!named.catalog_counts.length) delete named.catalog_counts;
const given = ({
  none:{}, lines:{lines:total(a)}, named,
  coherent:{...named,lines:total(a)},
  mixed:{...named,lines:total(differing)},
})[mode];
assert(given);
const orderedKeys = Object.keys(given); // no program-assigned seeds/count copied into the supplied fields
// A separately drawn ordering ties candidates within the same release count.
const mix = draw();
const rank = mask => Math.imul((mask ^ mix) >>> 0, 0x9e3779b1) >>> 0;
const subsets = Array.from({length:2**orderedKeys.length}, (_,mask) => {
  const kept = orderedKeys.filter((_,i) => mask & (1<<i));
  return {kept, released:orderedKeys.filter(k => !kept.includes(k)), rank:rank(mask)};
}).sort((a,b) => a.released.length-b.released.length || a.rank-b.rank);
const store = new JobStore(path.join(dir, 'receipts'));
const sessions = new WorkflowSessions({store,drawSweepStart:()=>seed});
const phase = 'create';
let current, calls=0, admitted=0, completeEmpty=0;
const start = clock();
const elapsed = () => Math.round(clock()-start);
const report = (result, more={}) =>
  emit('end',{mode,result,calls,admitted,completeEmpty,wallMs:elapsed(),...more});
const saved = id => store.get(id)?.response?.body?.session;
const opening = sessions.open('lyrics',{phase});
const song = saved(opening.operation_id)?.song;
assert(song && opening.session_id);
current = opening;
emit('start',{mode,seed,tieSeed:mix,supplied:orderedKeys,subsetCount:subsets.length});
async function execute(tool, args) {
  const predecessor = current.session_id;
  calls++;
  emit('call',{mode,tool,calls,wallMs:elapsed(),fields:Object.keys(args)});
  let issued;
  try { issued = sessions.submit(predecessor,'lyrics',tool,args); }
  catch (error) {
    return {admissionError:error?.code ?? 'uncoded', oldId:predecessor};
  }
  assert.notEqual(issued.operation_id,predecessor,'stock admission did not own a successor');
  admitted++;
  await sessions.wait(issued.operation_id);
  const receipt = sessions.status(issued.operation_id,'lyrics',{deliver:true});
  assert.equal(receipt.operation_id,issued.operation_id);
  if (saved(receipt.operation_id)) assert.equal(saved(receipt.operation_id).song,song);
  current=receipt;
  return {receipt,v:verdictOf(receipt.tool_result),oldId:predecessor};
}
function reopen(call, kept, released) {
  assert.equal(call.tool,'begin_lyrics');
  assert.deepEqual(call.args,{phase:'create'});
  calls++;
  const fresh=sessions.open('lyrics',call.args);
  admitted++;
  const state=saved(fresh.operation_id);
  assert(state && state.song!==song && !state.task.workflow?.sweeps?.length);
  return report('stock_clean_opener',{kept,released});
}
async function walk() {
  const seen = new Set();
  for (const {kept,released} of subsets) {
    const args=Object.fromEntries(kept.map(k=>[k,given[k]]));
    const key=JSON.stringify(kept);
    assert(!seen.has(key));
    seen.add(key);
    if ((!args.catalog_form && ('catalog_variant' in args || 'catalog_counts' in args)) ||
        !schema.safeParse(args).success || sweepRefusal(args)) {
      emit('skipped',{mode,kept,released,reason:'schema_or_dependency'});
      continue;
    }
    try { admitLyricCall('lyric_sweep',args); }
    catch (error) {
      emit('skipped',{mode,kept,released,reason:error?.code ?? 'admitLyricCall'});
      continue;
    }
    let call={tool:'lyric_sweep',args};
    while (call) {
      const result=await execute(call.tool,call.args);
      if (result.admissionError) return report('stock_admission_block',{kept,released,...result,oldId:undefined});
      const {receipt,v}=result;
      const next=receipt.outcome?.call;
      if (receipt.status!=='completed' || !v ||
          !Number.isInteger(v.exit_code) || v.exit_code===1) {
        return report('fault_or_interrupted',{kept,released,status:receipt.status});
      }
      if (call.tool==='lyric_plan') {
        return report(v.exit_code===0?'admitted_plan_exit_0':'admitted_plan_not_exit_0',
                      {kept,released,planExit:v.exit_code});
      }
      if (next?.tool==='lyric_plan' && v.exit_code===0) {
        assert(own(next.args,'seed'));
        call=next;
        continue;
      }
      if (emptySweepStart(v, call.args) !== null) {
        completeEmpty++;
        if (next?.tool==='begin_lyrics') return reopen(next,kept,released);
        if (next?.tool==='lyric_sweep' && own(next.args,'seed_from')) {
          // The returned call, not a guessed attempt count, chooses the next window.
          assert.deepEqual(Object.fromEntries(kept.map(k=>[k,next.args[k]])),args);
          call=next;
          continue;
        }
        return report('stock_empty_route_stopped',{kept,released});
      }
      if (next?.tool==='begin_lyrics') return report('fault_route_not_natural_empty',{kept,released});
      // An actual structured request refusal is a trigger, never population evidence.
      if (v.sweep_outcome==='arguments refused' && Array.isArray(v.refused) && v.refused.length) {
        emit('request_refusal',{mode,kept,released,wallMs:elapsed()});
        break;
      }
      return report('stock_route_not_classified',{kept,released,exit:v.exit_code});
    }
  }
  return report('subset_walk_no_stock_opener');
}
const own = (o,k) => Object.hasOwn(o,k);
await walk();
"""


class SuppliedFieldCensus(unittest.TestCase):
    def test_measurement(self):
        root = Path(__file__).resolve().parents[2]
        env = {**os.environ, "SWEEP_WORKERS": "1"}
        # Observation cap only. A capped case earns no coverage and says
        # nothing about its total wall time or the proposed product ceiling.
        cap_seconds = 32
        self.assertTrue((root / "mcp" / "workflow_sessions.js").is_file())
        with tempfile.TemporaryDirectory() as work:
            for mode in ("none", "lines", "named", "coherent", "mixed"):
                target = Path(work) / mode
                target.mkdir()
                p = subprocess.Popen(
                    ["node", "--input-type=module", "-e", NODE, mode, str(target)],
                    cwd=root, env=env, start_new_session=True,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                try:
                    out, err = p.communicate(timeout=cap_seconds)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    out, err = p.communicate()
                    rows = [json.loads(line.removeprefix("SUPPLIED_CENSUS ")) for line in out.splitlines()
                            if line.startswith("SUPPLIED_CENSUS ")]
                    print(out, end="", flush=True)
                    print("SUPPLIED_CENSUS " + json.dumps({
                        "event": "end", "mode": mode, "result": "right_censored",
                        "capSeconds": cap_seconds, "lastRecordedEvent": rows[-1] if rows else None,
                    }), flush=True)
                    continue
                print(out, end="", flush=True)
                self.assertEqual(p.returncode, 0, err)
                self.assertIn('"event":"end"', out)
