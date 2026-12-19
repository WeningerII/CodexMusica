"""Measurement only: stock admitted held rows and exact draft counts."""
import ctypes
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

NODE = r"""
import {randomInt,createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import path from 'node:path';
import {JobStore} from './mcp/job_store.js';
import {drawLines} from './mcp/corpus_lines.mjs';
import {WorkflowSessions,verdictOf} from './mcp/workflow_sessions.js';
import {buildWorkflowServer} from './mcp/workflow_tools.js';

const require=createRequire(new URL('./mcp/workflow_tools.js',import.meta.url));
const sdk=path.dirname(require.resolve('@modelcontextprotocol/sdk/types.js'));
const {spawnSync}=await import('node:child_process');
const {Client}=await import(path.join(sdk,'client/index.js'));
const {InMemoryTransport}=await import(path.join(sdk,'inMemory.js'));
const [root, py]=process.argv.slice(1);
const emit=(kind,fields)=>console.log('HELD_CENSUS '+JSON.stringify({kind,...fields}));
const next=(r)=>{const v=verdictOf(r.tool_result);return r.outcome?.call??v?.outcome?.call??v?.next_call};
const hash=(v)=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
const stop=performance.now()+120000;
async function host(dir){
 const store=new JobStore(dir), sessions=new WorkflowSessions({store});
 const server=await buildWorkflowServer({domain:'lyrics',sessions});
 const [a,b]=InMemoryTransport.createLinkedPair();
 const client=new Client({name:'catalog-held-census',version:'1'});
 await server.connect(a);await client.connect(b);
 const send=async(tool,args)=>{
  const r=await client.callTool({name:tool,arguments:args});
  return r.structuredContent;
 };
 return {store,send,async go(sessionId,tool,args,details){
  const q=await send(tool,{...args,session_id:sessionId});
  if(!q?.operation_id){emit('operation',{draw,tool,status:'no_operation'});return {};}
  let timer;
  try{
   const done=await Promise.race([sessions.wait(q.operation_id).then(()=>true),new Promise(resolve=>{timer=setTimeout(()=>resolve(false),Math.max(1,stop-performance.now()));})]);
   if(!done){censored++;emit('operation',{draw,tool,status:'censored'});return {};}
  }finally{clearTimeout(timer);}
  const outer=await send('get_operation',{operation_id:q.operation_id});
  if(!outer){emit('operation',{draw,tool,status:'missing_receipt'});return {};}
  const first=verdictOf(outer.tool_result);
  emit('operation',{draw,tool,
   status:outer.status,exit:first?.exit_code??null,next:next(outer)?.tool??null,
   asked:first?.asked!==undefined,answersOnRecord:first?.answers_on_record!==undefined,
   folded:first?.folded!==undefined});
  const r=details&&outer.status==='completed'&&first?.exit_code!==4
   ? await send('get_operation',{operation_id:q.operation_id,detail:'full'}) : outer;
  return {r:outer,v:verdictOf(r?.tool_result)??first};
 },async close(){await client.close();await server.close();}};
}

let draw=0, plans=0, screens=0, grades=0, saved=0, tokenRows=0, censored=0;
const ids=new Set();
let outcome='budget';
while(performance.now()<stop){
 draw++;
 const h=await host(path.join(root,String(draw)));
 try{
  const opened=await h.send('begin_lyrics',{phase:'create'});
  if(!opened?.session_id){emit('operation',{draw,tool:'begin_lyrics',status:'no_session'});continue;}
  const sweep=await h.go(opened.session_id,'lyric_sweep',{},false);
  const pc=sweep.r&&next(sweep.r);
  if(pc?.tool!=='lyric_plan') continue;
  const plan=await h.go(sweep.r.session_id,pc.tool,pc.args,true);
  if(plan.v?.exit_code!==0) continue;
  plans++;
  const n=plan.v.plan?.total_lines;
  if(!Number.isSafeInteger(n)||n<1){emit('unavailable',{draw,reason:'line_contract'});continue;}
  const d=drawLines({n,seed:randomInt(2**31),tag:'catalog-held-census',plain:true,letters:true,readable:true}).lines.map(x=>x.line);
  const words=[...new Set(d.join(' ').toLowerCase().match(/[a-z]+/g)??[])].slice(0,2);
  if(d.length!==n||words.length<2){emit('unavailable',{draw,reason:'corpus_draw'});continue;}
  const screen=await h.go(plan.r.session_id,'lyric_screen',{words},true);
  if(![0,3].includes(screen.v?.exit_code)) continue;
  screens++;
  const grade=await h.go(screen.r.session_id,'lyric_grade',{seed:pc.args.seed,draft:d},true);
  const v=grade.v;
  if(!Number.isInteger(v?.exit_code)) continue;
  grades++;
  if(!Array.isArray(v.final_draft)||hash(v.final_draft)!==hash(d)||
     !plan.v.plan_sha256||v.plan_sha256!==plan.v.plan_sha256){
   emit('unavailable',{draw,reason:'exact_saved_draft_or_plan'});continue;
  }
  saved++;
  const id=hash(v.final_draft);
  ids.add(id);
  const remaining=Math.max(1,Math.floor(stop-performance.now()));
  const p=spawnSync(py,['-c','import sys,json; from quality.features import QualityFeatures; print(sum(len(QualityFeatures._tokens(line)) for line in json.load(sys.stdin)))'],
    {cwd:'lyric-harness',input:JSON.stringify(v.final_draft),encoding:'utf8',timeout:Math.min(8000,remaining)});
  const out=p.stdout?.trim(), tokens=p.status===0 && /^\d+$/.test(out??'') ? Number(out):null;
  if(tokens!==null) tokenRows++;
  const catalog=v.coverage?.catalog_form;
  const held=(catalog?.checks??[]).filter(row=>row.outcome==='unknown').map(row=>row.kind).filter(kind=>/^[A-Za-z0-9_-]+$/.test(kind));
  emit('saved',{draw,id,lines:d.length,tokens,catalogDetail:Boolean(catalog),refusedKinds:held});
 }catch(err){emit('unavailable',{draw,reason:'assay_exception',type:err?.name??'Error'});outcome='row_error';break;}
 finally{await h.close();}
}
emit('summary',{budgetMs:120000,outcome,draws:draw,plans,screens,grades,saved,tokenRows,uniqueDrafts:ids.size,censored});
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
    assert ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) == 0
    env = {k: v for k, v in os.environ.items() if not k.endswith(("_API_KEY", "_TOKEN", "_SECRET"))}
    env["SWEEP_WORKERS"] = "1"
    with tempfile.TemporaryDirectory() as temp:
        p = subprocess.Popen(["node", "--input-type=module", "-e", NODE, temp, sys.executable],
                             cwd=root, env=env, start_new_session=True)
        try:
            rc = p.wait(timeout=147)
        except subprocess.TimeoutExpired:
            print('HELD_CENSUS {"kind":"outer_watchdog","budgetMs":147000}', flush=True)
            os.killpg(p.pid, signal.SIGKILL)
            p.wait(timeout=5)
            rc = 124
        finally:
            children_reap()
        print('HELD_CENSUS {"kind":"teardown","verified":true}', flush=True)
        assert rc == 0, rc


class CatalogHeldCensus(unittest.TestCase):
    def test_admitted_catalog_held_census(self):
        subprocess.run([sys.executable, __file__, "--measure"], check=True, timeout=164)


if __name__ == "__main__" and sys.argv[1:] == ["--measure"]:
    measure()
