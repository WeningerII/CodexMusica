"""Measurement only: distinguish a catalog child failure from JSON parsing."""
import ctypes
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

SHIM = r"""
import json, os, subprocess, sys
from pathlib import Path
real = os.environ["CAT_REAL_NODE"]
args = sys.argv[1:]
if len(args) < 2 or Path(args[0]).name != "song_forms.mjs" or args[1] != "grade-observations":
    os.execv(real, [real, *args])
mode = Path(os.environ["CAT_ASSAY_PHASE"]).read_text().strip()
raw = sys.stdin.buffer.read()
result = subprocess.run([real, *args], input=raw, capture_output=True, timeout=16)
sent = result.returncode
output = result.stdout
if result.returncode == 0 and mode == "child":
    sent = 23
elif result.returncode == 0 and mode == "parser":
    output = b"{"
with open(os.environ["CAT_ASSAY_LOG"], "a") as log:
    log.write(json.dumps({"mode": mode, "real_exit": result.returncode,
                          "returned_exit": sent, "bytes": len(raw)}) + "\n")
sys.stdout.buffer.write(output)
sys.stderr.buffer.write(result.stderr)
sys.exit(sent)
"""

NODE = r"""
import assert from 'node:assert/strict';
import {randomInt,createHash} from 'node:crypto';
import {readFileSync,writeFileSync,cpSync,chmodSync} from 'node:fs';
import {createRequire} from 'node:module';
import path from 'node:path';
import {JobStore} from './mcp/job_store.js';
import {automaticFormCandidates} from './mcp/lyric_form.js';
import {catalogSelection,MAX_SWEEP_START} from './mcp/lyric_workflow.js';
import {drawLines} from './mcp/corpus_lines.mjs';
import {WorkflowSessions,verdictOf} from './mcp/workflow_sessions.js';
import {buildWorkflowServer} from './mcp/workflow_tools.js';

const require=createRequire(new URL('./mcp/workflow_tools.js',import.meta.url));
const sdk=path.dirname(require.resolve('@modelcontextprotocol/sdk/types.js'));
const {Client}=await import(path.join(sdk,'client/index.js'));
const {InMemoryTransport}=await import(path.join(sdk,'inMemory.js'));
const [root]=process.argv.slice(1);
const emit=(kind,fields)=>console.log('CATALOG_ASSAY '+JSON.stringify({kind,...fields}));
const next=(r)=>{const v=verdictOf(r.tool_result);return r.outcome?.call??v?.outcome?.call??v?.next_call};
const digest=(v)=>v?.plan_sha256;
const prepare=path.join(root,'prepared');
async function host(dir,seed){
 const store=new JobStore(dir), sessions=new WorkflowSessions({store,drawSweepStart:()=>seed});
 const server=await buildWorkflowServer({domain:'lyrics',sessions});
 const [a,b]=InMemoryTransport.createLinkedPair();
 const client=new Client({name:'catalog-fault-measurement',version:'1'});
 await server.connect(a);await client.connect(b);
 const send=async(tool,args)=>{
  const r=await client.callTool({name:tool,arguments:args});
  assert(r.structuredContent,'missing structured receipt for '+tool);
  return r.structuredContent;
 };
 return {store,send,async go(sessionId,tool,args,details){
  const q=await send(tool,{...args,session_id:sessionId});
  await sessions.wait(q.operation_id);
  const outer=await send('get_operation',{operation_id:q.operation_id});
  const first=verdictOf(outer.tool_result);
  emit('operation',{mode:readFileSync(process.env.CAT_ASSAY_PHASE,'utf8').trim(),tool,
   status:outer.status,exit:first?.exit_code??null,next:next(outer)?.tool??null,
   asked:first?.asked!==undefined,answersOnRecord:first?.answers_on_record!==undefined,
   folded:first?.folded!==undefined});
  const r=details&&outer.status==='completed'&&first?.exit_code!==4
   ? await send('get_operation',{operation_id:q.operation_id,detail:'full'}) : outer;
  return {r,v:verdictOf(r.tool_result),rec:store.get(r.operation_id)};
 },async close(){await client.close();await server.close();}};
}
const draw=randomInt(MAX_SWEEP_START+1), wordDraw=randomInt(2**31);
const frame=await automaticFormCandidates({seed_from:draw});
const count=c=>c.sections.reduce((n,s)=>n+(s.lines??0),0);
const min=Math.min(...frame.filter(c=>c.sections.every(s=>Number.isInteger(s.lines))).map(count));
const setting=frame.find(c=>c.sections.every(s=>Number.isInteger(s.lines))&&count(c)===min);
assert(setting&&min>0);
const form=catalogSelection({song_form:setting});
emit('seed',{draw,wordDraw,lines:min,setting:form,selection:'shortest-setting-of-one-drawn-frame'});
const src=await host(prepare,draw);
let grade,plan,draft,draftSeed,sweep,checked,beforeGrade,prepareGradeChild;
const phase=(name)=>writeFileSync(process.env.CAT_ASSAY_PHASE,name);
try {
 const opened=await src.send('begin_lyrics',{phase:'create'});
 phase('prepare_sweep');
 sweep=await src.go(opened.session_id,'lyric_sweep',form,false);
 const out=next(sweep.r);assert.equal(out?.tool,'lyric_plan');
 phase('prepare_plan');
 plan=await src.go(sweep.r.session_id,out.tool,out.args,true);
 assert.equal(plan.v?.exit_code,0);
 draftSeed=out.args.seed;
 const n=plan.v.plan.total_lines;
 assert(Number.isInteger(n)&&n>0);
 const drawn=drawLines({n,seed:wordDraw,tag:'catalog-held-native-audit',plain:true,letters:true,readable:true});
 draft=drawn.lines.map(x=>x.line);assert.equal(draft.length,n);
 const words=[...new Set(draft.join(' ').toLowerCase().match(/[a-z]+/g)??[])].slice(0,2);
 assert.equal(words.length,2);
 phase('prepare_screen');
 checked=await src.go(plan.r.session_id,'lyric_screen',{words},true);
 assert([0,3].includes(checked.v?.exit_code));
 beforeGrade=path.join(root,'before-grade');cpSync(prepare,beforeGrade,{recursive:true});chmodSync(beforeGrade,0o700);
 phase('prepare_grade');
 grade=await src.go(checked.r.session_id,'lyric_grade',{seed:draftSeed,draft},true);
 prepareGradeChild=countLog().some(x=>x.mode==='prepare_grade');
 assert.equal(digest(grade.v),digest(plan.v));
 assert.deepEqual(grade.v.final_draft,draft);
 emit('draw',{draw,wordDraw,lines:min,setting:form,selection:'shortest-setting-of-one-drawn-frame',gradeExit:grade.v.exit_code,gradeStatus:grade.r.status});
}finally{await src.close();}
function countLog(){return readFileSync(process.env.CAT_ASSAY_LOG,'utf8').trim().split('\n').filter(Boolean).map(JSON.parse)}
function journal(rec){
 const v=verdictOf(rec?.response?.body?.result);
 return {attempts:v?.attempts??null,rounds:v?.rounds??null,proposals:rec?.progress?.proposals??rec?.checkpoint?.proposals??null,
 answered:rec?.progress?.answered??rec?.checkpoint?.answered??null,
 usage:rec?.proposer_usage??null,events:rec?.response?.body?.accounting?.events??null};
}
try {
let source=beforeGrade, parent=checked.r.session_id, verb='lyric_grade', args={seed:draftSeed,draft};
if(!prepareGradeChild){
 const probeDir=path.join(root,'probe');cpSync(prepare,probeDir,{recursive:true});chmodSync(probeDir,0o700);
 const h=await host(probeDir,draw);
 try{phase('healthy_first_revise');await h.go(grade.r.session_id,'lyric_revise',{seed:draftSeed},true);}
 finally{await h.close();}
 if(!countLog().some(x=>x.mode==='healthy_first_revise')){
  emit('unreached',{stage:'not reached before the first question'});
 }else{source=prepare;parent=grade.r.session_id;verb='lyric_revise';args={seed:draftSeed};}
}
if(prepareGradeChild || verb==='lyric_revise') for(const mode of ['healthy','child','parser']){
 const dir=path.join(root,mode);cpSync(source,dir,{recursive:true});
 chmodSync(dir,0o700); // cp's directory mode is not the private JobStore contract.
 const h=await host(dir,draw);
 try{
  const before=h.store.get(parent), at=countLog().length;
  phase(mode);
  const end=await h.go(parent,verb,args,true);
  const catalog=end.v?.coverage?.catalog_form;
  const childRows=countLog().slice(at).filter(x=>x.mode===mode);
  const kept=h.store.get(parent);
  assert.equal(afterPlan(kept),afterPlan(before));
  assert.deepEqual(journal(kept),journal(before));
  // Report missing evidence as missing; absence of counters is not proof.
  emit('case',{mode,verb,childRows,status:end.r.status,exit:end.v?.exit_code??null,
   asked:end.v?.asked!==undefined,answersOnRecord:end.v?.answers_on_record!==undefined,folded:end.v?.folded!==undefined,
   samePlan:digest(end.v)===digest(plan.v),
   sameDraft:isDeepStrictEqualLocal(end.v?.final_draft,draft),
   held:catalog?.checks?.filter(x=>x.kind==='catalog-runtime').map(x=>({kind:x.kind,reason:x.reason}))??[],
   tool:next(end.r)?.tool??null,writer:journalSummary(journal(end.rec)),
   beforeWriter:journalSummary(journal(before)),
   afterOldWriter:journalSummary(journal(kept)),
   preexistingReceiptJournalUnchanged:true});
 }finally{await h.close();}
}
}finally{for(const row of countLog()) emit('child',row);}
function journalSummary(j){return Object.fromEntries(Object.entries(j).map(([k,v])=>[k,v===null?null:{count:Array.isArray(v)?v.length:undefined,digest:createHash('sha256').update(JSON.stringify(v)).digest('hex')}]))}
function afterPlan(r){return digest(verdictOf(r?.response?.body?.result));}
function isDeepStrictEqualLocal(a,b){return JSON.stringify(a)===JSON.stringify(b);}
"""


def children_reap():
    file = Path(f"/proc/self/task/{os.getpid()}/children")
    end = time.monotonic() + 5
    while True:
        children = [int(v) for v in file.read_text().split()]
        if not children:
            return
        for child in children:
            try:
                os.kill(child, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                os.waitpid(child, 0)
            except ChildProcessError:
                pass
        if time.monotonic() >= end and file.read_text().strip():
            raise AssertionError("assay child teardown not confirmed")

def measure():
    root = Path(__file__).resolve().parents[2]
    real = shutil.which("node")
    assert real
    assert ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) == 0
    with tempfile.TemporaryDirectory() as temp:
        d = Path(temp)
        bin_dir = d / "bin"
        bin_dir.mkdir()
        shim = bin_dir / "node"
        shim.write_text("#!" + sys.executable + "\n" + SHIM)
        shim.chmod(0o700)
        phase, log = d / "phase", d / "observed.jsonl"
        phase.write_text("prepare")
        log.touch()
        env = {k:v for k,v in os.environ.items() if not k.endswith(("_API_KEY", "_TOKEN", "_SECRET"))}
        env.update(PATH=str(bin_dir)+os.pathsep+os.environ["PATH"],CAT_REAL_NODE=real,
                   CAT_ASSAY_PHASE=str(phase),CAT_ASSAY_LOG=str(log),SWEEP_WORKERS="1")
        p = subprocess.Popen([real,"--input-type=module","-e",NODE,temp], cwd=root,
                             env=env, start_new_session=True)
        try:
            returncode=p.wait(timeout=220)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid,signal.SIGKILL)
            p.wait(timeout=5)
            raise
        finally:
            children_reap()
        print('CATALOG_ASSAY {"kind":"teardown","verified":true}',flush=True)
        assert returncode==0, returncode

class CatalogHeldMeasurement(unittest.TestCase):
    def test_measured_child_and_parser(self):
        subprocess.run([sys.executable,__file__,"--measure"],check=True,timeout=250)

if __name__=="__main__" and sys.argv[1:]==["--measure"]:
    measure()
