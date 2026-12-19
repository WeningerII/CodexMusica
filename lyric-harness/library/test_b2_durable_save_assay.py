"""B2 measurement only, not for merge. This directory is the existing CI discovery hook."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest


def native():
    # No imports or work at discovery time. Main 927d924f: lyric_harness.py
    # 14106–14113, quality/plan.py 4889–4963. No CLI-process equivalence claim.
    import lyric_harness as harness
    from quality import plan

    for line in sys.stdin:
        q = json.loads(line)
        lo, width = q["lo"], q["width"]
        setting_wire = q["setting_wire"]
        assert hashlib.sha256(setting_wire.encode()).hexdigest() == q["setting_digest"]
        setting = json.loads(setting_wire)
        assert q["write_cap"] == plan.SONG_LINE_CAP, "connector/planner cap disagrees"
        wants = [plan.parse_sweep_want(q["want"])]
        # Exact undeclared plan_kw defaults of lyric_harness.py:14006–14016,
        # plus the CLI's per-candidate override at :14107.
        kw = {"form": None, "lines": None, "relation": None,
              "group_types": harness._parse_group_types_flag(None),
              "title": None, "narrative": harness._parse_narrative_flag(None),
              "melody": harness._parse_melody_flag(None), "functions": None,
              "song_form": setting}
        first = plan.sweep((lo,), wants=wants, **kw)
        request_only = not first["planned"] and all(
            row["scope"] == "request" for row in first["refusals"])
        result = first if request_only or width == 1 else plan.sweep(
            range(lo, lo + width), wants=wants, **kw)
        assert result["planned"] + result["refused"] == result["seeds"]
        assert len(result["accepted"]) <= result["planned"]
        assert result["seeds"] == (1 if request_only else width)
        assert all(row["scope"] in ("seed", "request") for row in result["refusals"])
        before_flush = time.monotonic_ns()
        harness._lyric_result(assay_id=q["id"], assay_scope=q["scope"],
                              assay_index=q["index"], setting_digest=q["setting_digest"],
                              request_only=request_only,
                              seeds=result["seeds"], planned=result["planned"],
                              refused=result["refused"], accepted=result["accepted"])
        print(json.dumps({"id": q["id"], "emit_ns": time.monotonic_ns() - before_flush}),
              flush=True)


NODE = r"""
import assert from 'node:assert/strict';
import {createHash, randomBytes, randomInt} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {spawn, spawnSync, execFileSync} from 'node:child_process';
import {createInterface} from 'node:readline';
import {performance} from 'node:perf_hooks';
import {automaticFormCandidates, sweepCount} from './mcp/lyric_form.js';
import {MAX_SWEEP_START} from './mcp/lyric_workflow.js';
import {LYRIC_TOOL_SCHEMAS, MAX_WRITE_LINES} from './mcp/lyric_tools.js';
import {JobStore} from './mcp/job_store.js';
import {SESSION_STORE_LIMITS} from './mcp/workflow_sessions.js';

const [py, assay, root] = process.argv.slice(1);
const sha = (value) => createHash('sha256').update(value).digest('hex');
const digest = (value) => sha(JSON.stringify(value));
const emit = (event, data) => console.log('B2_ASSAY ' + JSON.stringify({event, ...data}));
const start = randomInt(MAX_SWEEP_START + 1);
// workflow_sessions.js:1116,1518–1539 uses this exact schema and draw.
const countSchema = LYRIC_TOOL_SCHEMAS.lyric_sweep.count;
const width = sweepCount(start,countSchema);
assert(Number.isSafeInteger(width) && width >= countSchema.minValue &&
  width <= countSchema.maxValue && countSchema.maxValue <= 255);
// Deliberately induced no-witness filter from the source line cap; no handpicked form,
// seed, section count, window width or interval count. The planner still runs.
const want = 'lines>=' + (MAX_WRITE_LINES+1);
const manifest = await automaticFormCandidates({seed_from:start});
assert(manifest.length > 0);
const scope = digest([start, width, want, manifest]);
const directory = path.join(root, 'job-store');
const fsType = fs.statfsSync(root).type;
assert(![0x01021994, 0x858458f6].includes(fsType), 'not a durable disk');
const disk = execFileSync('findmnt', ['--noheadings','-o','SOURCE,FSTYPE','-T',root],
  {encoding:'utf8'}).trim();
emit('start',{start,width,want,manifestCount:manifest.length,scope,disk,
  kernel:process.platform, arch:process.arch, node:process.version, walkBudgetMs:120000});

function child() {
  const token = randomBytes(32).toString('hex');
  const process = spawn(py, [assay, '--native'], {stdio:['pipe','pipe','inherit'],
    env:{...globalThis.process.env, LYRIC_CONTROL_TOKEN:token, SWEEP_WORKERS:'1'}});
  const done = new Promise((ok,reject) => {
    process.once('error',reject);
    process.once('close',(code,signal)=>ok({code,signal}));
  });
  const stream = createInterface({input:process.stdout});
  let id = 0;
  return {
    async next(index,setting,budget) {
      const n = ++id;
      const settingWire = JSON.stringify(setting);
      const settingDigest = sha(settingWire);
      const pending = new Promise((resolve,reject) => {
        let result;
        const timer = setTimeout(() => {
          stream.off('line',onLine);
          process.kill('SIGKILL');
          reject(Object.assign(new Error('assay native call did not settle within panel time'),
            {code:'ASSAY_WALL_STOP'}));
        },budget);
        function onLine(line) {
          const prefix = 'lyric result: ';
          const text = line.trimStart();
          if (text.startsWith(prefix)) {
            const parsed = JSON.parse(text.slice(prefix.length));
            assert.equal(parsed.version,1);
            assert.equal(parsed.transport_token,token);
            assert.equal(parsed.assay_id,n);
            assert.equal(parsed.assay_scope,scope);
            assert.equal(parsed.assay_index,index);
            assert.equal(parsed.setting_digest,settingDigest);
            result = parsed;
          } else if (text.startsWith('{"id":')) {
            const timing = JSON.parse(text);
            assert.equal(timing.id,n);
            assert(result,'timing cannot credit a missing authenticated result');
            clearTimeout(timer);
            stream.off('line',onLine);
            resolve({result,emitNs:timing.emit_ns});
          }
        }
        stream.on('line',onLine);
      });
      process.stdin.write(JSON.stringify({id:n,lo:start,width,want,write_cap:MAX_WRITE_LINES,scope,index,
        setting_wire:settingWire,setting_digest:settingDigest})+'\n');
      return pending;
    },
    async close() {
      process.stdin.end();
      const exited = await done;
      assert.equal(exited.code,0);
    },
    async stop() {
      process.kill('SIGKILL');
      await done;
    },
  };
}
function proof(r) {
  assert.equal(r.planned+r.refused,r.seeds);
  assert.equal(r.seeds,r.request_only ? 1 : width);
  assert([r.seeds,r.planned,r.refused,r.accepted.length].every(
    (n)=>Number.isSafeInteger(n) && n>=0 && n<=255));
  assert.equal(r.accepted.length,0,'induced no-hit filter unexpectedly returned a witness');
  return Buffer.from([r.request_only ? 1 : 2,r.seeds,r.planned,r.accepted.length]);
}
const walkBudgetMs = 120000;
const replayBudgetMs = 180000;
const sizes = [];
const saves = [];
let cursor = {scope,index:0,packed:'',nativeChain:digest([scope,'initial'])};
let plannedTotal = 0;
let priorId = null;
const builder = child();
let walkStoppedBeforeSettlement = false;
try {
  const deadline = performance.now() + walkBudgetMs;
  // Program-driven monotonic budget: don't pick a particular number of settings.
  while (cursor.index < manifest.length && performance.now() < deadline) {
    const index = cursor.index;
    let observed;
    try {
      observed = await builder.next(index,manifest[index], Math.max(1,Math.floor(deadline-performance.now())));
    } catch (error) {
      if (error.code !== 'ASSAY_WALL_STOP') throw error;
      walkStoppedBeforeSettlement = true;
      await builder.stop();
      emit('walk_budget',{undispatchedCredit:0,noNewSave:true,completed:cursor.index});
      break;
    }
    const {result,emitNs} = observed;
    const entry = proof(result);
    plannedTotal += result.planned;
    const packed = Buffer.concat([Buffer.from(cursor.packed,'base64'),entry]).toString('base64');
    const {transport_token,assay_id,...native} = result;
    const expected = {scope,index:index+1,packed,nativeChain:digest([cursor.nativeChain,index,native])};
    const id = randomBytes(32).toString('hex');
    const store = new JobStore(directory,SESSION_STORE_LIMITS);
    const previous = priorId ? store.get(priorId) : null;
    if (priorId) {
      assert.equal(previous?.state,'completed');
      assert.deepEqual(previous.response.body.session.assay_cursor,cursor);
    }
    const intent = {request_id:id, ...(priorId ? {continuation_id:priorId} : {}),
      action:{assay_scope:scope,index,setting_digest:result.setting_digest}};
    const inherited = previous ? {session:previous.response.body.session} : null;
    const admitted = store.begin(id,intent,{},inherited);
    assert.equal(admitted.created,true);
    assert.deepEqual(admitted.record.checkpoint,inherited);
    assert.deepEqual(admitted.record.intent.action,intent.action);
    if (priorId) assert.equal(store.get(priorId)?.successor_id,id);
    // Match WorkflowSessions' private session + result save boundary, not its
    // production DTO; the assay cursor and native result serialize together.
    const session = {assay_cursor:expected};
    const outcome = {native,digest:digest(native)};
    const began = performance.now();
    const record = store.complete(id,200,{session,result:outcome});
    const milliseconds = performance.now()-began;
    assert.equal(record.state,'completed');
    const file = path.join(directory,id+'.json');
    const bytes = fs.statSync(file).size;
    const reopened = spawnSync(process.execPath,['--input-type=module','-e',
      "import {JobStore} from './mcp/job_store.js'; import {SESSION_STORE_LIMITS} from './mcp/workflow_sessions.js'; const [d,id]=process.argv.slice(1); const r=new JobStore(d,SESSION_STORE_LIMITS).get(id); if(r?.state!=='completed') process.exit(2); process.stdout.write(JSON.stringify(r.response.body));",
      directory,id],{encoding:'utf8',timeout:30000});
    assert.equal(reopened.status,0,reopened.stderr);
    const reopenedBody = JSON.parse(reopened.stdout);
    assert.deepEqual(reopenedBody,{session,result:outcome});
    cursor = reopenedBody.session.assay_cursor;
    assert.equal(cursor.scope,scope);
    assert.equal(cursor.index,index+1);
    priorId = id;
    sizes.push(bytes);
    saves.push(milliseconds);
    emit('save',{nextIndex:cursor.index,bytes,packedBytes:Buffer.from(cursor.packed,'base64').length,
      nativeEmitNs:emitNs,milliseconds,durableReopen:true});
  }
  if (!walkStoppedBeforeSettlement) await builder.close();
} catch(e) { await builder.stop(); throw e; }
assert(cursor.index >= 2,'panel produced no resumed interval');
assert(plannedTotal > 0,'panel exercised only refusals, not a real no-witness search');
const uncut = child();
try {
  const rows = [];
  let replayChain = digest([scope,'initial']);
  const replayDeadline = performance.now()+replayBudgetMs;
  for (let i=0;i<cursor.index;i+=1) {
    const {result} = await uncut.next(i,manifest[i],Math.max(1,Math.floor(replayDeadline-performance.now())));
    rows.push(proof(result));
    const {transport_token,assay_id,...native} = result;
    replayChain = digest([replayChain,i,native]);
  }
  await uncut.close();
  assert.equal(Buffer.concat(rows).toString('base64'),cursor.packed);
  assert.equal(rows.length,cursor.index);
  assert.equal(replayChain,cursor.nativeChain);
} catch(e) {
  await uncut.stop();
  emit('no_parity',{reason:e.message,saves:saves.length,cutStretch:cursor.index});
  throw e;
}
const largestBytes = Math.max(...sizes);
emit('completed',{cutsTried:cursor.index-1,reopened:cursor.index,saves:saves.length,
  identicalMeasuredStretch:true,largestBytes,plannedTotal,walkBudgetMs,replayBudgetMs,
  largestRecordWorstMs:Math.max(...saves.filter((ms,i)=>sizes[i]===largestBytes)),
  minMs:Math.min(...saves),worstMs:Math.max(...saves),
  cursorGrows:true,walkStoppedBeforeSettlement,fullWindowVerified:cursor.index===manifest.length,
  limitations:'Throwaway coordinator, not CLI process or shipped B2 cursor. No stock bridge timing; no production rate, full-size extrapolation, or reserve inferred. Before code, derive reserve by record size plus a measured rate, or cap at measured size; released hosted reserve coverage test still required.'});
"""


class B2DurableSaveAssay(unittest.TestCase):
    def test_bounded_stock_planner_and_durable_reopen(self):
        import tempfile

        root = Path(__file__).resolve().parents[2]
        tmp = Path(os.environ["RUNNER_TEMP"])
        self.assertGreater(shutil.disk_usage(tmp).free, 2 * 1024**3)
        pins = {'mcp/job_store.js': '6e07738ebda0ce05cd6444b5f255cf439c2f0db9', 'mcp/lyric_form.js': 'f2291a8d920c5b2c506d769625679771c851933a', 'mcp/lyric_workflow.js': 'c9ef08a4f87237ab1c64107a4b3bf3ab96ae03a1', 'mcp/workflow_sessions.js': 'b3d8b495accfcf50e00e891a504dafd2fdf0225f', 'mcp/lyric_tools.js': '94c81cbf8eaa68605fc723a3fa03df01269c4ffe', 'lyric-harness/lyric_harness.py': 'c8d50ed3e46258ab67cdef7a331affaeadc56c24', 'lyric-harness/quality/plan.py': '7c59ecb48b0f9667032549185d2a3a27c300a501', 'mcp/requirements-runtime.txt': '485dffc0ec836e9209e908b78f5c81c9e51a89e7', 'lyric-harness/quality/fetch_data.py': '65ece41264b3104245bd257ff8a3f67eb086890d', 'lyric-harness/quality/features.py': '2044ca5d08d33fab1caae57208a99294afcddcc5', 'lyric-harness/quality/release_assets.py': '12501295382812b468cd2135f0aa6dc9a7efd0a4', 'lyric-harness/data/runtime_assets.json': '3740c576ad71b4dc875aff6234828aa1291ab618', 'mcp/package-lock.json': 'bc572e03b1a3fe73d09fb9c45f02a0ccad571c42'}
        observed = {p: subprocess.check_output(["git", "hash-object", str(root / p)],
                                                cwd=root, text=True).strip()
                    for p in pins}
        self.assertEqual(observed, pins, "assay runtime differs from exact main base")
        data = root / "lyric-harness"
        sys.path.insert(0, str(data))
        try:
            from quality.features import DATA
            from quality.fetch_data import selected_assets
            from quality.release_assets import file_errors, manifest

            release = manifest()
            cmu = next(asset for asset in release["assets"] if asset["id"] == "cmudict")
            staged = Path(DATA)
            declared_assets = [(cmu, data), *((asset, staged) for asset in selected_assets())]
            self.assertEqual({asset["id"] for asset, _ in declared_assets},
                             {"cmudict", "tagger_eng", "wordnet"})
            asset_hashes = {}
            for asset, base in declared_assets:
                self.assertFalse(file_errors(asset, base))
                for entry in asset["files"]:
                    p = base / entry["path"]
                    asset_hashes[asset["id"] + "/" + entry["path"]] = hashlib.sha256(
                        p.read_bytes()).hexdigest()
        finally:
            sys.path.pop(0)
        print("B2_ASSAY " + json.dumps({
            "source": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root,
                                              text=True).strip(),
            "expected_base": "927d924f773fa7d386d3c2d54294a85a112d5bdf",
            "python": sys.version,
            "asset_hashes": asset_hashes,
            "verified_git_blob_ids": observed,
        }), flush=True)
        with tempfile.TemporaryDirectory(prefix="b2-assay-", dir=tmp) as directory:
            subprocess.run(
                ["node", "--input-type=module", "-e", NODE, sys.executable,
                 str(Path(__file__).resolve()), directory],
                cwd=root, check=True, timeout=540,
                env={**os.environ, "PYTHONPATH": str(root / "lyric-harness"),
                     "PYTHONDONTWRITEBYTECODE": "1"},
            )


if __name__ == "__main__" and sys.argv[1:] == ["--native"]:
    native()
