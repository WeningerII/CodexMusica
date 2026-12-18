// Public HTTP entry point, real MCP transport and no provider credentials/calls.
import test from 'node:test';
import assert from 'node:assert/strict';
import { constants as http } from 'node:http2';
import { mcpLimits } from './ratelimit.js';
import { spawn } from 'node:child_process';
import { Agent as HttpAgent, get as httpGet } from 'node:http';
import { createServer } from 'node:net';
import { mkdtempSync, mkdirSync, rmSync, readFileSync, writeFileSync, existsSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { renderRecipe } from './engine.js';
import { canonicalJSON } from './reader_scheduler.js';
import { ReaderJobStore } from './reader_job_store.js';
import { signReaderRequest } from './reader_routes.js';
import { stated } from './statement_fixture.mjs';
import { drawLines } from './corpus_lines.mjs';
import { EXPECTED_PLAN_META } from './execution_context.js';

async function freePort() {
  const listener = createServer();
  await new Promise((resolve) => listener.listen(0, '127.0.0.1', resolve));
  const port = listener.address().port;
  await new Promise((resolve) => listener.close(resolve));
  return port;
}

async function stopHTTP(child, exited, output, repeatSignals = false) {
  const started = Date.now();
  let timer;
  child.kill('SIGTERM');
  const repeat = repeatSignals
    ? setTimeout(() => {
        child.kill('SIGTERM');
        child.kill('SIGINT');
      }, 50)
    : null;
  const stopped = await Promise.race([
    exited.then(() => true),
    new Promise((resolve) => {
      timer = setTimeout(() => resolve(false), 10_000);
    }),
  ]);
  clearTimeout(timer);
  clearTimeout(repeat);
  if (!stopped) {
    child.kill('SIGKILL');
    await exited;
  }
  assert.equal(
    stopped,
    true,
    `HTTP shutdown did not exit within 10 seconds after SIGTERM. Last server output:\n${output().slice(-3000)}`
  );
  return Date.now() - started;
}

async function waitForHealth(base, child, output) {
  const deadline = Date.now() + 15_000;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(`${base}/health`, { signal: AbortSignal.timeout(1000) });
      if (response.ok) return response.json();
    } catch {}
    if (child.exitCode != null) assert.fail(`HTTP server exited: ${output()}`);
    await new Promise((resolve) => setTimeout(resolve, 25));
  }
  assert.fail(`HTTP health did not answer within 15 seconds: ${output()}`);
}

test(
  'public HTTP rejects untrusted Origin before dispatch and reports disabled lyrics honestly',
  { timeout: 60_000 },
  async () => {
    const port = await freePort(),
      root = mkdtempSync(join(tmpdir(), 'connector-http-'));
    const base = `http://127.0.0.1:${port}`,
      origin = 'https://allowed.example';
    const child = spawn(
      process.execPath,
      [fileURLToPath(new URL('./server_http.js', import.meta.url))],
      {
        cwd: fileURLToPath(new URL('..', import.meta.url)),
        env: {
          ...process.env,
          PORT: String(port),
          GEMINI_API_KEY: '',
          LYRIC_RUNTIME_DIR: root,
          MCP_ALLOWED_ORIGINS: origin,
          RENDER_GIT_COMMIT: 'a'.repeat(40),
        },
      }
    );
    let output = '';
    child.stdout.on('data', (c) => {
      output += c;
    });
    child.stderr.on('data', (c) => {
      output += c;
    });
    const exited = new Promise((resolve) => child.once('exit', resolve));
    try {
      let health;
      // This test is one leaf in the four-way parallel CI runner.  Starting
      // the full lyric runtime can take longer than 15 seconds while the three
      // neighbouring leaves are doing their own CPU-heavy catalog work.  Wait
      // for the observable health contract rather than turning runner
      // contention into a startup failure; the enclosing test timeout still
      // provides a firm bound if the server never becomes healthy.
      const deadline = Date.now() + 45_000;
      while (Date.now() < deadline) {
        try {
          health = await fetch(`${base}/health`, { signal: AbortSignal.timeout(1000) });
          if (health.ok) break;
        } catch {}
        if (child.exitCode != null) assert.fail(`HTTP server exited: ${output}`);
        await new Promise((resolve) => setTimeout(resolve, 25));
      }
      assert(health?.ok, output);
      const healthBody = await health.json();
      assert.equal(healthBody.commit, 'a'.repeat(40));
      // A CONNECTION LEFT IDLE IS STILL OPEN WHEN IT IS USED AGAIN (writer plan,
      // stage 2). The host's proxy keeps its connections to this process and
      // reuses them. Node closes an idle one after 5 seconds unless told
      // otherwise, and a request sent on a connection the server is closing is
      // answered 502 by the proxy: the host's own documentation names this
      // cause and this remedy. A pending operation is polled every 5 seconds,
      // which is that timeout to the second. Started here, read at the end.
      const idleReuse = (async () => {
        const agent = new HttpAgent({ keepAlive: true, maxSockets: 1 });
        const once = () =>
          new Promise((resolve, reject) => {
            const req = httpGet(`${base}/ready`, { agent }, (res) => {
              res.resume();
              res.once('end', () => resolve(req.reusedSocket));
            });
            req.once('error', reject);
          });
        try {
          assert.equal(await once(), false);
          await new Promise((resolve) => setTimeout(resolve, 6500));
          return await once();
        } finally {
          agent.destroy();
        }
      })();
      idleReuse.catch(() => {});
      // Connector sessions have their own store, sized apart from /chat's.
      assert.equal(healthBody.recovery.sessions.durable, true);
      assert.equal(healthBody.recovery.sessions.healthy, true);
      assert(
        healthBody.recovery.sessions.max_payload_records > healthBody.recovery.max_payload_records
      );
      const card = await (await fetch(`${base}/.well-known/mcp.json`)).json();
      const manifest = JSON.parse(readFileSync(new URL('../server.json', import.meta.url), 'utf8'));
      assert.equal(
        card.version,
        manifest.version,
        'published registry version matches the real HTTP card'
      );
      assert.equal(
        card.description,
        manifest.description,
        'published registry describes actual stateful revision'
      );
      const readyResponse = await fetch(`${base}/ready`),
        ready = await readyResponse.json();
      assert.equal(readyResponse.status, 503);
      assert.equal(ready.ready, false);
      assert.equal(ready.capabilities.recipe, true);
      assert.equal(ready.capabilities.lyrics, false);
      assert.equal(ready.recovery.durable, true);
      assert.equal(ready.configuration.maxTurns, 50);
      const status = await (await fetch(`${base}/chat/status`)).json();
      assert.equal(status.enabled, false);

      // Compression, and the precondition that makes it safe, asserted in one
      // place. `tools/list` is the response every client fetches first and the
      // reason the middleware is mounted at all: on this surface 13,148 bytes
      // plain and 3,784 gzipped, and 100,470 -> 16,626 on /mcp/chatgpt, the
      // largest the service serves. undici reports `content-encoding` as the
      // server sent it and decompresses underneath, so the same response proves
      // both that the bytes were compressed and that what arrives is still the
      // exact JSON-RPC frame an uncompressed client would have read.
      const handshake = await fetch(`${base}/mcp/recipe`, {
        method: 'POST',
        headers: {
          'content-type': 'application/json',
          accept: 'application/json, text/event-stream',
          'accept-encoding': 'gzip',
        },
        body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/list' }),
      });
      assert.equal(handshake.headers.get('content-encoding'), 'gzip');
      // The SDK marks this response no-transform, which compression would obey;
      // the server drops only that token (keepCompressible), never no-cache.
      assert.equal(handshake.headers.get('cache-control'), 'no-cache');
      const framed = await handshake.text();
      assert(framed.startsWith('event: message\n'), framed.slice(0, 80));
      assert.equal(
        JSON.parse(framed.slice(framed.indexOf('data: ') + 6)).result.tools.length,
        9,
        'the decompressed frame is the same tool list an uncompressed client reads'
      );
      // A client that does not offer gzip must still be served, uncompressed.
      const plain = await fetch(`${base}/mcp/recipe`, {
        method: 'POST',
        headers: {
          'content-type': 'application/json',
          accept: 'application/json, text/event-stream',
          'accept-encoding': 'identity',
        },
        body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/list' }),
      });
      assert.equal(plain.headers.get('content-encoding'), null);
      assert.equal(await plain.text(), framed, 'both encodings deliver the same frame');
      // THE PRECONDITION. `compression` buffers, so it is safe here only
      // because no response is a long-lived stream. Enabling the Streamable
      // HTTP GET channel would introduce one and turn delivered events into
      // events held until the stream ended; this is the assertion that would
      // fail first if someone did.
      for (const method of ['GET', 'DELETE']) {
        const refused = await fetch(`${base}/mcp/recipe`, { method });
        assert.equal(refused.status, 405, `${method} must stay refused: compression buffers`);
      }
      for (const endpoint of [
        '/mcp',
        '/mcp/recipe',
        '/mcp/chatgpt',
        '/mcp/chatgpt/recipe',
        '/mcp/chatgpt/lyrics',
      ]) {
        for (const method of ['GET', 'OPTIONS', 'POST']) {
          const rejected = await fetch(`${base}${endpoint}`, {
            method,
            headers: { origin: 'https://evil.example', 'content-type': 'application/json' },
            ...(method === 'POST'
              ? {
                  body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'initialize', params: {} }),
                }
              : {}),
          });
          assert.equal(rejected.status, 403, method);
          assert.equal(rejected.headers.get('access-control-allow-origin'), null);
        }
      }
      const allowed = await fetch(`${base}/mcp/recipe`, { method: 'OPTIONS', headers: { origin } });
      assert.equal(allowed.status, 204);
      assert.equal(allowed.headers.get('access-control-allow-origin'), origin);
      const client = new Client({ name: 'http-contract', version: '1' }, { capabilities: {} });
      await client.connect(new StreamableHTTPClientTransport(new URL(`${base}/mcp/recipe`)));
      try {
        const tools = (await client.listTools()).tools;
        assert.equal(tools.length, 9);
        assert(tools.every((tool) => !tool.name.startsWith('lyric_')));
        assert(client.getInstructions().includes('1000'));
        const refused = await client.callTool({
          name: 'lyric_sweep',
          arguments: { seed_from: 1, count: 1 },
        });
        assert.equal(refused.isError, true);
        const initial = await client.callTool({
          name: 'start_recipe',
          arguments: { traditions: ['delta_blues'] },
        });
        const { workspace } = JSON.parse(initial.content[0].text);
        for (const format of ['rich', 'tags', 'prose', 'compact']) {
          const rendered = await client.callTool({
            name: 'render_recipe',
            arguments: { workspace, format },
          });
          assert(!rendered.isError, JSON.stringify(rendered));
          assert.equal(
            JSON.parse(rendered.content[0].text).recipe,
            renderRecipe({ workspace, format }).recipe
          );
        }
      } finally {
        await client.close();
      }
      // THE SERVER CARD AGAINST WHAT IS SERVED (#661). /.well-known/mcp.json
      // is built inline in server_http.js and is the pre-connect hint a
      // discovering client reads, so every name and endpoint it states must
      // be one this server answers, and it must point where the registry
      // entry and the plugin point. Version and description are pinned to
      // server.json above; this pins the rest.
      {
        assert.equal(card.name, manifest.name, 'the card and server.json name one server');
        assert.equal(
          card.endpoint,
          manifest.remotes[0].url,
          'the card advertises the registry remote'
        );
        const plugin = JSON.parse(
          readFileSync(new URL('../plugins/codex-musica/.mcp.json', import.meta.url), 'utf8')
        );
        assert.equal(
          plugin.mcpServers['codex-musica'].url,
          card.endpoint,
          'the plugin connects where the card points'
        );
        const pathOf = (url) => new URL(url).pathname;
        const namesAt = async (path) => {
          const probe = new Client({ name: 'server-card', version: '1' }, { capabilities: {} });
          await probe.connect(new StreamableHTTPClientTransport(new URL(`${base}${path}`)));
          try {
            return (await probe.listTools()).tools.map((tool) => tool.name);
          } finally {
            await probe.close();
          }
        };
        const sharedNames = await namesAt(pathOf(card.endpoint));
        for (const control of card.workflowControls)
          assert(
            sharedNames.includes(control),
            `card workflowControls names ${control}, which ${pathOf(card.endpoint)} does not serve`
          );
        const recipeNames = await namesAt(pathOf(card.taskEndpoints.recipe));
        assert(
          recipeNames.includes('start_recipe') && !recipeNames.some((n) => n.startsWith('lyric_')),
          `card taskEndpoints.recipe serves the recipe family: ${recipeNames}`
        );
        const lyricNames = await namesAt(pathOf(card.taskEndpoints.lyrics));
        assert(
          lyricNames.includes('lyric_sweep') && !lyricNames.includes('start_recipe'),
          `card taskEndpoints.lyrics serves the lyrics family: ${lyricNames}`
        );
        // Exactly, both ways: a control the server adds but the card omits
        // fails as loudly as one the card names but the server dropped.
        const families = new Set([...recipeNames, ...lyricNames]);
        assert.deepEqual(
          sharedNames.filter((n) => !families.has(n)).sort(),
          [...card.workflowControls].sort(),
          'card workflowControls are exactly the /mcp tools outside the two task families'
        );
        const traditions = JSON.parse(
          readFileSync(new URL('../api/index.json', import.meta.url), 'utf8')
        ).counts.traditions;
        assert(
          card.description.includes(`over ${traditions} traditions`),
          `the card's tradition count is the catalog's (${traditions})`
        );
      }
      const connectWorkflow = async (domain) => {
        const connection = new Client(
          { name: 'shared-http-contract', version: '1' },
          { capabilities: {} }
        );
        await connection.connect(
          new StreamableHTTPClientTransport(
            new URL(`${base}/mcp${domain ? `/chatgpt/${domain}` : ''}`)
          )
        );
        return connection;
      };
      let shared = await connectWorkflow();
      let session_id;
      try {
        assert.equal((await shared.listTools()).tools.length, 21);
        const initial = await shared.callTool({
          name: 'start_recipe',
          arguments: { traditions: ['delta_blues'] },
        });
        session_id = initial.structuredContent.session_id;
        assert(JSON.parse(initial.content[0].text).workspace);
      } finally {
        await shared.close();
      }
      shared = await connectWorkflow();
      try {
        const rendered = await shared.callTool({
          name: 'render_recipe',
          arguments: { session_id, format: 'prose' },
        });
        assert(!rendered.isError, JSON.stringify(rendered));
        assert.equal(rendered.structuredContent.status, 'completed');
        assert.notEqual(rendered.structuredContent.session_id, session_id);
      } finally {
        await shared.close();
      }
      shared = await connectWorkflow();
      let operation_id;
      try {
        const initial = await shared.callTool({
          name: 'begin_lyrics',
          arguments: {},
        });
        const queued = await shared.callTool({
          name: 'lyric_sweep',
          arguments: stated({
            session_id: initial.structuredContent.session_id,
            seed_from: 31,
            count: 1,
            lines: 12,
          }),
        });
        assert.equal(queued.structuredContent.status, 'pending');
        operation_id = queued.structuredContent.operation_id;
      } finally {
        await shared.close();
      }
      shared = await connectWorkflow();
      try {
        let operation;
        // The real sweep shares CPU with three other CI leaves, just as
        // startup does above. Ten seconds can expire while a healthy worker
        // is still running. Keep polling its result within the same 45-second
        // allowance; the enclosing 60-second test timeout remains the bound.
        const deadline = Date.now() + 45_000;
        do {
          const read = await shared.callTool({
            name: 'get_operation',
            arguments: { operation_id },
          });
          operation = read.structuredContent;
          if (operation.status !== 'pending') break;
          await new Promise((resolve) => setTimeout(resolve, 1000));
        } while (Date.now() < deadline);
        assert.equal(operation.status, 'completed', JSON.stringify(operation));
        assert(!operation.tool_result.isError);
        assert.equal(JSON.parse(operation.tool_result.content[0].text).exit_code, 0);
      } finally {
        await shared.close();
      }
      // Alias capabilities and canonical capabilities belong to the same store.
      const alias = await connectWorkflow('recipe');
      try {
        const read = await alias.callTool({
          name: 'get_operation',
          arguments: { operation_id: session_id },
        });
        assert.equal(read.structuredContent.status, 'completed');
      } finally {
        await alias.close();
      }
      const { expectedSharedSurface } = await import('./workflow_tools.js');
      const { surfaceDrift, initializationDrift, initialization } =
        await import('./surface_contract.js');
      const canonical = await connectWorkflow();
      try {
        const expected = await expectedSharedSurface();
        assert.deepEqual(surfaceDrift(expected.tools, (await canonical.listTools()).tools), []);
        assert.deepEqual(initializationDrift(expected.init, initialization(canonical)), []);
      } finally {
        await canonical.close();
      }
      const checker = spawn(
        process.execPath,
        [
          fileURLToPath(new URL('./check_live.mjs', import.meta.url)),
          `${base}/mcp/recipe`,
          '--ready',
        ],
        { env: { ...process.env, GEMINI_API_KEY: '' } }
      );
      let checkOutput = '';
      checker.stdout.on('data', (c) => {
        checkOutput += c;
      });
      checker.stderr.on('data', (c) => {
        checkOutput += c;
      });
      const code = await new Promise((resolve) => checker.once('exit', resolve));
      assert.equal(code, 3, checkOutput);
      assert.match(checkOutput, /lyrics capability is unavailable/);
      assert.equal(
        await idleReuse,
        true,
        'a connection idle for 6.5 seconds was closed by the server before it was used again'
      );
    } finally {
      try {
        await stopHTTP(child, exited, () => output);
      } finally {
        rmSync(root, { recursive: true, force: true });
      }
    }
  }
);

for (const blocked of [false, true])
  test(
    `SIGTERM ${blocked ? 'interrupts a blocked reader at its last acknowledged checkpoint' : 'lets an active reader acknowledge its final durable checkpoint'} and reaps its worker`,
    { timeout: 30_000 },
    async (t) => {
      const port = await freePort(),
        root = mkdtempSync(join(tmpdir(), 'connector-reader-shutdown-')),
        catalog = join(root, 'catalog'),
        secret = 'http-shutdown-private-reader-secret-32bytes',
        site = 'http-shutdown-fixture',
        viewer = 'shutdown-reader-viewer',
        base = `http://127.0.0.1:${port}`;
      const sha = (value) => createHash('sha256').update(value).digest('hex');
      mkdirSync(join(catalog, 'readings'), { recursive: true });
      const source = {
        reading_unit_id: 'unit_shutdown',
        language: 'fin',
        availability: 'readable',
        source_sha256: sha('Vaka vanha'),
        normalized_sha256: sha('Vaka vanha'),
        normalized_text: 'Vaka vanha',
        work_id: 'work_shutdown',
        edition_id: 'edition_shutdown',
        lines: [],
      };
      source.reading_revision = sha(canonicalJSON(source));
      const sourceBytes = JSON.stringify(source),
        indexBytes = JSON.stringify({ readings: [source] }),
        manifest = {
          parser_version: 'shutdown-fixture1',
          normalizer_version: 'shutdown-fixture1',
          counts: { reading_units: 1 },
          artifacts: {
            'index.json': sha(indexBytes),
            'readings/unit_shutdown.json': sha(sourceBytes),
          },
        };
      manifest.snapshot_id = sha(canonicalJSON(manifest));
      writeFileSync(join(catalog, 'readings/unit_shutdown.json'), sourceBytes);
      writeFileSync(join(catalog, 'index.json'), indexBytes);
      writeFileSync(join(catalog, 'manifest.json'), JSON.stringify(manifest));
      const worker = join(root, 'fixture-python.mjs'),
        pidFile = join(root, 'worker-pid'),
        ackFile = join(root, 'worker-acks.jsonl');
      // An actual subprocess and reader protocol, without loading native assets
      // or making provider calls. An asset probe is honestly unavailable here;
      // the startup reader-scheme probe (reader_scheduler.js) is answered.
      writeFileSync(
        worker,
        `#!${process.execPath}
import fs from 'node:fs';
import readline from 'node:readline';
if (process.argv.some(a => a.includes('import reader_scheme'))) {
  console.log('v2');
  process.exit(0);
}
if (!process.argv.some(a => a.endsWith('/worker.py'))) {
  console.log(JSON.stringify({ok:false,errors:['Shutdown fixture has no native asset inventory.']}));
  process.exit(0);
}
fs.writeFileSync(process.env.HTTP_SHUTDOWN_PID_FILE,String(process.pid));
let request,at=0;
const send = value => process.stdout.write(JSON.stringify(value)+'\\n');
const step = () => {
  at++;
  const coverage={certified:false,partial:true,requested_methods:1,answered_methods:0,refused_methods:0,pending_methods:1,not_requested_methods:0,refused_obligations:[]};
  send({id:request.id,event:'reader_checkpoint',data:{checkpoint:{at,done:false},records:[{id:'shutdown-evidence-'+at,kind:'line',line_id:'line:0'}],done:false,provider_calls:0,summary:{coverage,counters:{evidence_records:at}}}});
};
readline.createInterface({input:process.stdin}).on('line',line=>{
  const frame=JSON.parse(line);
  if (frame.family==='reader') {request=frame;step();}
  else if(frame.event==='reader_ack') {
    fs.appendFileSync(process.env.HTTP_SHUTDOWN_ACK_FILE,JSON.stringify(frame)+'\\n');
    if(!frame.continue) send({id:request.id,code:0,stdout:'',stderr:'',reader_result:{status:'paused',reason:frame.reason,provider_calls:0}});
    else if(process.env.HTTP_SHUTDOWN_BLOCKED!=='1') setTimeout(step,250);
  }
});
`,
        { mode: 0o700 }
      );
      const child = spawn(
        process.execPath,
        [fileURLToPath(new URL('./server_http.js', import.meta.url))],
        {
          cwd: fileURLToPath(new URL('..', import.meta.url)),
          env: {
            ...process.env,
            PORT: String(port),
            GEMINI_API_KEY: '',
            LYRIC_RUNTIME_DIR: root,
            LYRIC_PYTHON: worker,
            READER_BRIDGE_SECRET: secret,
            READER_SITE_ID: site,
            READER_CATALOG_DIR: catalog,
            READER_RESOURCE_FINGERPRINT: 'shutdown-fixture',
            HTTP_SHUTDOWN_PID_FILE: pidFile,
            HTTP_SHUTDOWN_ACK_FILE: ackFile,
            HTTP_SHUTDOWN_BLOCKED: blocked ? '1' : '0',
          },
        }
      );
      let output = '',
        stopped = false;
      child.stdout.on('data', (c) => (output += c));
      child.stderr.on('data', (c) => (output += c));
      const exited = new Promise((resolve) => child.once('exit', resolve));
      try {
        const health = await waitForHealth(base, child, () => output);
        assert.equal(health.reader.ready, true);
        assert.equal(health.reader.provider_calls, 0);
        // The fixture worker answers the startup probe with v2; /health names it.
        assert.equal(health.reader.reader_scheme, 'v2');
        const route = '/internal/reader/jobs',
          body = JSON.stringify({
            contract_version: 1,
            snapshot_id: manifest.snapshot_id,
            reading_unit_id: source.reading_unit_id,
            reading_revision: source.reading_revision,
            declaration_set: {},
            requested_layers: ['sound'],
          });
        const response = await fetch(base + route, {
          method: 'POST',
          headers: {
            ...signReaderRequest({
              secret,
              method: 'POST',
              path: route,
              body,
              site,
              viewer,
              idempotency: 'shutdown-once',
            }),
            'content-type': 'application/json',
          },
          body,
          signal: AbortSignal.timeout(5000),
        });
        const created = await response.json();
        assert.equal(response.status, 202, JSON.stringify(created));
        const deadline = Date.now() + 5000;
        while (
          (!existsSync(ackFile) || !readFileSync(ackFile, 'utf8').trim()) &&
          Date.now() < deadline
        )
          await new Promise((resolve) => setTimeout(resolve, 25));
        assert(existsSync(ackFile), `Reader never acknowledged a durable checkpoint: ${output}`);
        const workerPid = Number(readFileSync(pidFile, 'utf8')),
          firstAck = JSON.parse(readFileSync(ackFile, 'utf8').trim().split('\n')[0]);
        assert.equal(firstAck.continue, true);
        assert.equal(firstAck.added_page_paths.length, 1);
        const firstPage = readFileSync(firstAck.added_page_paths[0], 'utf8');
        const elapsed = await stopHTTP(child, exited, () => output, blocked);
        stopped = true;
        assert.equal(child.exitCode, 0);
        assert.throws(() => process.kill(workerPid, 0), { code: 'ESRCH' });
        const store = new ReaderJobStore({ directory: join(root, 'reader-jobs') }),
          persisted = store.inspect(created.job.id),
          pinned = store.readManifest(created.job.id, created.capability, viewer);
        assert.equal(persisted.state, 'paused');
        assert.equal(persisted.reason.code, 'INTERRUPTED');
        assert.equal(pinned.partial, true);
        assert.equal(readFileSync(firstAck.added_page_paths[0], 'utf8'), firstPage);
        assert.ok(persisted.checkpoint_hash);
        const refs = store.readManifestPage(
          created.job.id,
          created.capability,
          viewer,
          persisted.manifest_hash,
          { offset: 0, limit: 250 }
        ).page_refs;
        const records = refs.flatMap(
          (ref) =>
            store.readPage(
              created.job.id,
              ref.sha256,
              created.capability,
              viewer,
              persisted.manifest_hash
            ).instances
        );
        assert.deepEqual(
          records.map((record) => record.id),
          Array.from({ length: persisted.cursor.at }, (_, i) => `shutdown-evidence-${i + 1}`)
        );
        if (blocked) assert.equal(persisted.cursor.at, 1);
        else {
          const lastAck = JSON.parse(readFileSync(ackFile, 'utf8').trim().split('\n').at(-1));
          assert.equal(lastAck.reason, 'INTERRUPTED');
          assert.equal(lastAck.continue, false);
          assert(persisted.cursor.at >= 2);
        }
        t.diagnostic(
          `SIGTERM exited in ${elapsed}ms with ${records.length} persisted evidence record(s).`
        );
      } finally {
        try {
          if (!stopped) await stopHTTP(child, exited, () => output);
        } finally {
          rmSync(root, { recursive: true, force: true });
        }
      }
    }
  );

test(
  'an unusable session store stops no recipe, refuses lyric sessions, and says both at startup',
  { timeout: 60_000 },
  async () => {
    const port = await freePort(),
      root = mkdtempSync(join(tmpdir(), 'connector-http-'));
    // A file where the session store's directory should be.
    writeFileSync(join(root, 'sessions'), 'not a directory');
    const base = `http://127.0.0.1:${port}`;
    const child = spawn(
      process.execPath,
      [fileURLToPath(new URL('./server_http.js', import.meta.url))],
      {
        cwd: fileURLToPath(new URL('..', import.meta.url)),
        env: { ...process.env, PORT: String(port), GEMINI_API_KEY: '', LYRIC_RUNTIME_DIR: root },
      }
    );
    let output = '';
    child.stdout.on('data', (c) => {
      output += c;
    });
    child.stderr.on('data', (c) => {
      output += c;
    });
    const exited = new Promise((resolve) => child.once('exit', resolve));
    try {
      let health;
      const deadline = Date.now() + 45_000;
      while (Date.now() < deadline) {
        try {
          health = await fetch(`${base}/health`, { signal: AbortSignal.timeout(1000) });
          if (health.ok) break;
        } catch {}
        if (child.exitCode != null) assert.fail(`HTTP server exited: ${output}`);
        await new Promise((resolve) => setTimeout(resolve, 25));
      }
      assert(health?.ok, output);
      assert.match(
        output,
        /session persistence is unusable; recipe calls answer without saving a session and lyric sessions are refused/
      );
      assert.doesNotMatch(output, /\/chat is disabled/);
      const recovery = (await health.json()).recovery;
      assert.equal(recovery.healthy, true);
      assert.equal(recovery.sessions.healthy, false);
      const client = new Client({ name: 'broken-store', version: '1' }, { capabilities: {} });
      await client.connect(new StreamableHTTPClientTransport(new URL(`${base}/mcp`)));
      try {
        const started = await client.callTool({
          name: 'start_recipe',
          arguments: { traditions: ['delta_blues'] },
        });
        assert(!started.isError, JSON.stringify(started));
        const payload = JSON.parse(started.content[0].text);
        assert(payload.workspace);
        assert.match(JSON.parse(started.content.at(-1).text).note, /^NOT SAVED/);
        const begun = await client.callTool({ name: 'begin_lyrics', arguments: {} });
        assert.equal(begun.isError, true);
      } finally {
        await client.close();
      }
    } finally {
      try {
        await stopHTTP(child, exited, () => output);
      } finally {
        rmSync(root, { recursive: true, force: true });
      }
    }
  }
);

test(
  'the HTTP boundary: JSON errors, one log line per call, exact MCP paths, batch formats',
  { timeout: 60_000 },
  async () => {
    const port = await freePort(),
      root = mkdtempSync(join(tmpdir(), 'connector-http-'));
    const base = `http://127.0.0.1:${port}`;
    const child = spawn(
      process.execPath,
      [fileURLToPath(new URL('./server_http.js', import.meta.url))],
      {
        cwd: fileURLToPath(new URL('..', import.meta.url)),
        env: { ...process.env, PORT: String(port), GEMINI_API_KEY: '', LYRIC_RUNTIME_DIR: root },
      }
    );
    let output = '';
    child.stdout.on('data', (c) => (output += c));
    child.stderr.on('data', (c) => (output += c));
    const exited = new Promise((resolve) => child.once('exit', resolve));
    const post = (path, body) =>
      fetch(`${base}${path}`, {
        method: 'POST',
        headers: {
          'content-type': 'application/json',
          accept: 'application/json, text/event-stream',
        },
        body: typeof body === 'string' ? body : JSON.stringify(body),
      });
    const rpcBody = async (response) => {
      // One SSE event per JSON-RPC response: a batch answers with several.
      const text = await response.text();
      const events = text
        .split('\n')
        .filter((l) => l.startsWith('data: '))
        .map((l) => JSON.parse(l.slice(6)));
      if (!events.length) return JSON.parse(text);
      return events.length === 1 ? events[0] : events.flat();
    };
    const call = (id, name, args) => ({
      jsonrpc: '2.0',
      id,
      method: 'tools/call',
      params: { name, arguments: args },
    });
    try {
      await waitForHealth(base, child, () => output);

      // A body that does not parse answers JSON, never Express's HTML page with
      // its stack trace; a protocol client gets JSON-RPC -32700.
      for (const path of ['/mcp', '/mcp/recipe', '/chat']) {
        const r = await post(path, '{bad');
        assert.equal(r.status, 400, path);
        assert.match(r.headers.get('content-type'), /application\/json/, path);
        const text = await r.text();
        assert.doesNotMatch(text, /<html|<pre>|at \w+ \(|node_modules|\/app\//i, path);
        const body = JSON.parse(text);
        if (path.startsWith('/mcp')) assert.equal(body.error.code, -32700, path);
        else assert.equal(typeof body.error, 'string', path);
      }

      // A tool name carrying a newline cannot write a second, forged log line.
      const forged = 'x\n{"ev":"http","ua":"FORGED/1.0"}';
      await post('/mcp/recipe', call(1, forged, {}));
      await new Promise((resolve) => setTimeout(resolve, 100));
      assert.ok(output.includes('[mcp] tools/call "x\\n{'), output.slice(-2000));
      assert.ok(
        !output.split('\n').some((line) => line.startsWith('{"ev":"http","ua":"FORGED')),
        'no standalone forged request-log line'
      );

      await post('/mcp/recipe', call(2, 'y\u2028z', {}));
      await new Promise((resolve) => setTimeout(resolve, 100));
      assert.ok(output.includes('[mcp] tools/call "y\\u2028z"'), 'U+2028 is escaped in the log');
      assert.ok(!output.includes('\u2028'), 'no raw line separator reaches the log');

      // Express routes case-insensitively; a case variant is refused, not served
      // as a different surface.
      for (const path of ['/MCP', '/mcp/Recipe', '/mcp/ChatGPT']) {
        const r = await post(path, { jsonrpc: '2.0', id: 1, method: 'tools/list' });
        assert.equal(r.status, 404, path);
        assert.equal((await r.json()).error.code, -32601, path);
      }
      const listed = await rpcBody(
        await post('/mcp/recipe', { jsonrpc: '2.0', id: 1, method: 'tools/list' })
      );
      assert.ok(listed.result.tools.length > 0, 'the exact path still serves');

      // A batch's format is read as a single call's is.
      const batch = await post('/mcp/recipe', [
        call(1, 'start_recipe', { traditions: ['bluegrass'], format: 'tags' }),
        call(2, 'start_recipe', { traditions: ['delta_blues'], format: 'tags' }),
      ]);
      assert.equal(batch.status, 200);
      const answers = await rpcBody(batch);
      assert.equal(answers.length, 2);
      for (const a of answers)
        assert.ok(
          !a.result.isError,
          `tags in a batch is served: ${JSON.stringify(a).slice(0, 300)}`
        );
      const mixed = await post('/mcp/recipe', [
        call(1, 'start_recipe', { traditions: ['bluegrass'], format: 'tags' }),
        call(2, 'start_recipe', { traditions: ['bluegrass'], format: 'prose' }),
      ]);
      assert.equal(mixed.status, 400);
      assert.match((await mixed.json()).error.message, /^TASK_FORMAT: .*tags, prose/);
      // An omitted format is Rich, as it is alone, so it cannot quietly take
      // the batch's other format; a lookup in the batch names no format at all.
      const omitted = await post('/mcp/recipe', [
        call(1, 'start_recipe', { traditions: ['bluegrass'], format: 'tags' }),
        call(2, 'start_recipe', { traditions: ['bluegrass'] }),
      ]);
      assert.equal(omitted.status, 400);
      assert.match((await omitted.json()).error.message, /^TASK_FORMAT: .*tags, rich/);
      const lookup = await post('/mcp/recipe', [
        call(1, 'start_recipe', { traditions: ['bluegrass'], format: 'tags' }),
        call(2, 'search_catalog', { query: 'banjo' }),
      ]);
      assert.equal(lookup.status, 200);

      // A cut log token says it was cut.
      await post('/mcp/recipe', call(3, 'n'.repeat(500) + ' x', {}));
      await new Promise((resolve) => setTimeout(resolve, 100));
      assert.ok(output.includes(`"${'n'.repeat(64)}…"`), 'a cut token ends with an ellipsis');
    } finally {
      await stopHTTP(child, exited, () => output);
      rmSync(root, { recursive: true, force: true });
    }
  }
);

test(
  'a JSON-RPC batch is as many calls as it carries: capped, counted per message, and /health answers while it runs (BB8 A1)',
  { timeout: 120_000 },
  async () => {
    const port = await freePort(),
      root = mkdtempSync(join(tmpdir(), 'connector-http-'));
    const base = `http://127.0.0.1:${port}`;
    const { maxBatch, perIpPerHour } = mcpLimits({});
    const perIpPerMinute = maxBatch + maxBatch;
    const child = spawn(
      process.execPath,
      [fileURLToPath(new URL('./server_http.js', import.meta.url))],
      {
        cwd: fileURLToPath(new URL('..', import.meta.url)),
        env: {
          ...process.env,
          PORT: String(port),
          GEMINI_API_KEY: '',
          LYRIC_RUNTIME_DIR: root,
          MCP_IP_RPM: String(perIpPerMinute),
          MCP_IP_RPH: String(perIpPerHour),
          MCP_MAX_BATCH: '',
        },
      }
    );
    let output = '';
    child.stdout.on('data', (c) => (output += c));
    child.stderr.on('data', (c) => (output += c));
    const exited = new Promise((resolve) => child.once('exit', resolve));
    // The longest query the bounds admit: sixteen words.
    const heavy =
      'blues rock garage fuzz delta acoustic bright warm dark fast slow old new dry wet loud';
    const batchOf = (n, query) =>
      Array.from({ length: n }, (_, i) => ({
        jsonrpc: '2.0',
        id: i + 1,
        method: 'tools/call',
        params: { name: 'search_catalog', arguments: { query, limit: 1 } },
      }));
    const post = (body) =>
      fetch(`${base}/mcp/recipe`, {
        method: 'POST',
        headers: {
          'content-type': 'application/json',
          accept: 'application/json, text/event-stream',
        },
        body: JSON.stringify(body),
      });
    try {
      await waitForHealth(base, child, () => output);

      // The measured attack (100 calls in one POST) and the first size past
      // the cap are refused by name, before any of them runs.
      for (const n of [100, 9]) {
        const r = await post(batchOf(n, heavy));
        assert.equal(r.status, 400, `a batch of ${n}`);
        const body = await r.json();
        assert.equal(body.error.code, -32600);
        assert.match(body.error.message, new RegExp(`^BATCH_TOO_LARGE: .*at most 8 .*has ${n}\\.`));
      }

      // The limiter's windows are fixed wall-clock minutes (ratelimit.js), so
      // the 24 counted messages below must all land in one of them: a run that
      // crosses a minute boundary starts the third batch in a fresh window and
      // gets 200. Start the count at least 30 s before the next boundary.
      const toBoundary = 60_000 - (Date.now() % 60_000);
      if (toBoundary < 30_000) await new Promise((resolve) => setTimeout(resolve, toBoundary + 50));

      // /health answers while a batch of the heaviest searches runs: the
      // batch's messages run one at a time with the event loop free between,
      // so a probe waits for one call, not for the batch (measured: without
      // the yield, a probe sent 150 ms in came back 5 ms before the batch).
      const t0 = Date.now();
      const batch = post(batchOf(maxBatch, heavy)).then(async (r) => {
        const text = await r.text(); // its BODY ends after the last call
        return { status: r.status, text, at: Date.now() - t0 };
      });
      await new Promise((resolve) => setTimeout(resolve, 150));
      const health = await fetch(`${base}/health`).then((r) => ({
        status: r.status,
        at: Date.now() - t0,
      }));
      const done = await batch;
      assert.equal(health.status, 200);
      assert.equal(done.status, 200);
      assert.equal((done.text.match(/"id":\d+/g) || []).length, maxBatch, 'all calls answered');
      assert.ok(
        done.at - health.at > done.at / 4,
        `/health answered at ${health.at} ms, the batch at ${done.at} ms: it waited for the batch`
      );

      // The first two full batches fill the window. The next one must wait.
      assert.equal((await post(batchOf(maxBatch, heavy))).status, 200);
      const over = await post(batchOf(maxBatch, heavy));
      assert.equal(
        over.status,
        http.HTTP_STATUS_TOO_MANY_REQUESTS,
        'a batch counts once per message'
      );
      assert.match(over.headers.get('retry-after') || '', /^\d+$/);
      const { error } = await over.json();
      assert.ok(error.message.includes(`(${perIpPerMinute}/minute, ${perIpPerHour}/hour per IP)`));
      assert.ok(
        error.message.endsWith(
          `Nothing dispatched. Wait ${over.headers.get('retry-after')}s, then retry this identical request.`
        )
      );
    } finally {
      try {
        await stopHTTP(child, exited, () => output);
      } finally {
        rmSync(root, { recursive: true, force: true });
      }
    }
  }
);

// THE PLAN HASH A HOST SENDS BESIDE A REVISE REACHES THE TOOL OVER HTTP. The
// maintained client sends the recorded plan's hash in the request's `_meta`
// (lyric_workflow.js expectedPlanMeta), and test_creation_next.mjs runs that
// chain in process. Here a plain client sends the key over the wire to both
// raw surfaces a host can call: the lyrics endpoint, and the shared endpoint
// without a session_id, which passes a raw call on in process.
// THE LIMIT IS THE FILE'S OWN. This test and the next run the real engine
// behind a served connector, several revise calls each, so their time follows
// the machine: on hosted runs this one took 44 to 88 seconds and the next 66
// to 89, and on the slow run the next was cut at 120. Each call keeps its own
// 100-second limit; the test as a whole gets the 300 seconds this file's
// command is run with, so a slow machine is not reported as a failure.
test(
  'a plan hash sent beside a raw revise is checked on both raw HTTP surfaces',
  { timeout: 300_000 },
  async () => {
    const port = await freePort(),
      root = mkdtempSync(join(tmpdir(), 'connector-http-'));
    const base = `http://127.0.0.1:${port}`;
    const child = spawn(
      process.execPath,
      [fileURLToPath(new URL('./server_http.js', import.meta.url))],
      {
        cwd: fileURLToPath(new URL('..', import.meta.url)),
        env: { ...process.env, PORT: String(port), GEMINI_API_KEY: '', LYRIC_RUNTIME_DIR: root },
      }
    );
    let output = '';
    child.stdout.on('data', (c) => {
      output += c;
    });
    child.stderr.on('data', (c) => {
      output += c;
    });
    const exited = new Promise((resolve) => child.once('exit', resolve));
    // Two lines drawn by seed from the song collection (the owner's rule,
    // 1 Dec 2026: no typed writing in tests): the call is answered before
    // anything reads them.
    const draft = drawLines({
      n: 2,
      tag: 'connector_http/plan-hash',
      words: '4',
      plain: true,
    }).lines.map((d) => d.line);
    const said = (r) => r.content?.[0]?.text ?? '';
    const revise = async (path, seed, meta, settings = {}) => {
      const client = new Client({ name: 'plan-hash', version: '1' }, { capabilities: {} });
      await client.connect(new StreamableHTTPClientTransport(new URL(`${base}${path}`)));
      try {
        return await client.callTool(
          {
            name: 'lyric_revise',
            arguments: { seed, draft, ...settings },
            ...(meta ? { _meta: meta } : {}),
          },
          undefined,
          { timeout: 100_000 }
        );
      } finally {
        await client.close();
      }
    };
    try {
      await waitForHealth(base, child, () => output);
      // THE PREMISE AND THE CONTROL: a seed whose raw revise builds a plan,
      // read off the verdict, which names the plan it was built under.
      let seed = 0;
      let built = null;
      while (!built && seed < 8) {
        seed += 1;
        const plain = await revise('/mcp/lyrics', seed, null);
        assert.doesNotMatch(said(plain), /PLAN_CHANGED/, 'no hash sent, none checked');
        try {
          const verdict = JSON.parse(said(plain));
          if (/^[a-f0-9]{64}$/.test(verdict.plan_sha256 ?? '')) built = verdict;
        } catch {}
      }
      assert.ok(built, 'no seed from 1 to 8 builds a plan for a raw revise');
      for (const path of ['/mcp/lyrics', '/mcp']) {
        const refused = await revise(path, seed, { [EXPECTED_PLAN_META]: 'f'.repeat(64) });
        assert.equal(refused.isError, true, `${path}: ${said(refused)}`);
        const refusal = `Error: PLAN_CHANGED: lyric_revise built seed ${seed}'s plan from this call's settings, and it is not the plan this call was sent for. That happens when the planner changed after that plan was made, or when this call's settings are not the ones that plan was made with. Nothing was run. Call lyric_plan again with seed ${seed} and these settings; then lyric_screen and lyric_grade under the new plan.`;
        assert.equal(said(refused), refusal, path);
        // The second cause the sentence names: the plan's own hash, and one
        // setting that was not the plan's. The tool builds another plan from
        // it and cannot tell that from a changed planner, so it says both.
        const other = await revise(
          path,
          seed,
          { [EXPECTED_PLAN_META]: built.plan_sha256 },
          { narrative: 'off' }
        );
        assert.equal(other.isError, true, `${path}: ${said(other)}`);
        assert.equal(said(other), refusal, path);
        // The hash of the plan the tool builds is not refused: the call is
        // answered as the one that sent none was.
        const same = await revise(path, seed, { [EXPECTED_PLAN_META]: built.plan_sha256 });
        assert.doesNotMatch(said(same), /PLAN_CHANGED/, path);
        const verdict = JSON.parse(said(same));
        assert.equal(verdict.exit_code, built.exit_code, path);
        assert.equal(verdict.plan_sha256, built.plan_sha256, path);
      }
      // A REQUEST THE PLANNER REFUSES (review, 30 Nov 2026). With no hash sent
      // it is answered as before: the planner's own refusal, at exit 2. With a
      // hash sent the host named a plan, and these settings give none: it is
      // refused under the same code, with the planner's first line, so a host
      // that keeps receipts is sent to lyric_plan and not back to this revise.
      // The planner refuses three interludes in a song of at most two lines
      // whatever the seed.
      const unplannable = { wants: ['sections.interlude=3', 'lines<=2'] };
      const bare = JSON.parse(said(await revise('/mcp/lyrics', seed, null, unplannable)));
      assert.equal(bare.plan_sha256, undefined, 'the premise: this request builds no plan');
      assert.equal(bare.exit_code, 2, 'the premise: the planner refuses this request');
      const line = String(bare.refusal).split('\n')[0].trim();
      assert.ok(line, 'the premise: the refusal has a first line');
      const reason = /[.!?]$/.test(line) ? line : `${line}.`;
      for (const path of ['/mcp/lyrics', '/mcp']) {
        const hashed = await revise(
          path,
          seed,
          { [EXPECTED_PLAN_META]: built.plan_sha256 },
          unplannable
        );
        assert.equal(hashed.isError, true, `${path}: ${said(hashed)}`);
        assert.equal(
          said(hashed),
          `Error: PLAN_CHANGED: lyric_revise could not build seed ${seed}'s plan from this call's settings, because the planner refuses them, so the plan this call was sent for is not a plan these settings give. The planner's reason: ${reason} That happens when the planner changed after that plan was made, or when this call's settings are not the ones that plan was made with. Nothing was run. Call lyric_plan with seed ${seed} and these settings: it gives the planner's answer in full. A new plan then needs its own lyric_screen and lyric_grade.`,
          path
        );
        const again = JSON.parse(said(await revise(path, seed, null, unplannable)));
        assert.equal(again.exit_code, bare.exit_code, path);
        assert.deepEqual(again.refusal, bare.refusal, path);
      }
    } finally {
      try {
        await stopHTTP(child, exited, () => output);
      } finally {
        rmSync(root, { recursive: true, force: true });
      }
    }
  }
);

// THE PLAN STEP DIES (review, 30 Nov 2026). A host that named its plan asked
// for the check, so a plan step that crashed stops the call with that step's
// own verdict, as lyric_grade's does, and the loop is not run on a plan nobody
// compared. A call that named no plan goes on to the loop as before. The
// interpreter here is the real one behind a wrapper that writes down each
// verb it is started for, and ends the plan verb, at the exit code a flag file
// holds, while that file exists. One process per verb (no warm worker), so the
// wrapper sees each.
//
// An exit 2 is not by itself the planner refusing the settings: the engine
// also ends at 2 when a word file it needs is not staged. Only the planner's
// own record says the planner refused, so a plan step that ends at 2 without
// one is answered as a step that died is, and is never reported as a refusal.
test(
  'a plan step that dies stops a revise that named its plan, and no other',
  { timeout: 300_000 },
  async () => {
    const port = await freePort(),
      root = mkdtempSync(join(tmpdir(), 'connector-http-'));
    const base = `http://127.0.0.1:${port}`;
    const wrapper = join(root, 'python-plan-dies.sh'),
      flag = join(root, 'plan-dies'),
      verbs = join(root, 'verbs.log');
    writeFileSync(
      wrapper,
      `#!/bin/sh
if [ "$2" = "lyric_harness.py" ]; then
  echo "$3" >> "$PLAN_DIES_VERBS"
  if [ "$3" = "plan" ] && [ -e "$PLAN_DIES_FLAG" ]; then
    echo "fixture: the plan step died" >&2
    exit "$(cat "$PLAN_DIES_FLAG")"
  fi
fi
exec "$PLAN_DIES_PYTHON" "$@"
`,
      { mode: 0o700 }
    );
    const child = spawn(
      process.execPath,
      [fileURLToPath(new URL('./server_http.js', import.meta.url))],
      {
        cwd: fileURLToPath(new URL('..', import.meta.url)),
        env: {
          ...process.env,
          PORT: String(port),
          GEMINI_API_KEY: '',
          LYRIC_RUNTIME_DIR: root,
          LYRIC_WORKER: '0',
          LYRIC_PYTHON: wrapper,
          PLAN_DIES_PYTHON: process.env.LYRIC_PYTHON || 'python3',
          PLAN_DIES_FLAG: flag,
          PLAN_DIES_VERBS: verbs,
        },
      }
    );
    let output = '';
    child.stdout.on('data', (c) => {
      output += c;
    });
    child.stderr.on('data', (c) => {
      output += c;
    });
    const exited = new Promise((resolve) => child.once('exit', resolve));
    // Two drawn lines, as in the test above.
    const draft = drawLines({
      n: 2,
      tag: 'connector_http/plan-dies',
      words: '4',
      plain: true,
    }).lines.map((d) => d.line);
    const said = (r) => r.content?.[0]?.text ?? '';
    // -> the call's result and the verbs the interpreter was started for.
    const revise = async (seed, meta) => {
      writeFileSync(verbs, '');
      const client = new Client({ name: 'plan-dies', version: '1' }, { capabilities: {} });
      await client.connect(new StreamableHTTPClientTransport(new URL(`${base}/mcp/lyrics`)));
      try {
        const result = await client.callTool(
          { name: 'lyric_revise', arguments: { seed, draft }, ...(meta ? { _meta: meta } : {}) },
          undefined,
          { timeout: 100_000 }
        );
        return { result, ran: readFileSync(verbs, 'utf8').split('\n').filter(Boolean) };
      } finally {
        await client.close();
      }
    };
    try {
      await waitForHealth(base, child, () => output);
      // THE PREMISE: a seed whose raw revise builds a plan and runs the loop.
      let seed = 0;
      let built = null;
      let loop = null;
      while (!built && seed < 8) {
        seed += 1;
        const plain = await revise(seed, null);
        try {
          const verdict = JSON.parse(said(plain.result));
          if (/^[a-f0-9]{64}$/.test(verdict.plan_sha256 ?? '')) {
            built = verdict;
            loop = plain.ran;
          }
        } catch {}
      }
      assert.ok(built, 'no seed from 1 to 8 builds a plan for a raw revise');
      assert.equal(loop[0], 'plan', `the premise: the plan step runs first (${loop})`);
      assert.ok(loop.length > 1, `the premise: the loop runs after it (${loop})`);
      const sent = { [EXPECTED_PLAN_META]: built.plan_sha256 };
      writeFileSync(flag, '1');
      // A plan was named: the step's own verdict comes back and nothing else
      // was started.
      const stopped = await revise(seed, sent);
      const verdict = JSON.parse(said(stopped.result));
      assert.equal(verdict.exit_code, 1, said(stopped.result).slice(0, 2000));
      assert.match(verdict.meaning, /^CRASHED/);
      assert.equal(verdict.certified, false);
      assert.equal(verdict.outcome.kind, 'unknown');
      assert.equal(verdict.outcome.by, 'writer');
      assert.match(verdict.stderr, /fixture: the plan step died/);
      assert.equal(verdict.plan_sha256, undefined);
      const planRetry =
        ' The plan step failed before revision began. Once planning is available, retry lyric_revise with the same arguments and plan hash.';
      assert.ok(verdict.meaning.endsWith(planRetry));
      assert.deepEqual(stopped.ran, ['plan']);
      // No plan was named: the loop goes ahead as it did before, and its
      // verdict names no plan, since none was built to name.
      const unnamed = await revise(seed, null);
      const went = JSON.parse(said(unnamed.result));
      assert.equal(went.exit_code, built.exit_code, said(unnamed.result).slice(0, 2000));
      assert.equal(went.plan_sha256, undefined);
      assert.ok(!went.meaning.includes(planRetry));
      assert.deepEqual(unnamed.ran, loop);

      // The named request ran only the plan. Restore it before repeating that request.
      rmSync(flag);
      // The control, with the plan step alive: the named plan is the one
      // built, and the call is answered as the one that named none was.
      const alive = await revise(seed, sent);
      assert.equal(JSON.parse(said(alive.result)).exit_code, built.exit_code);
      assert.equal(JSON.parse(said(alive.result)).plan_sha256, built.plan_sha256);
      assert.deepEqual(alive.ran, loop);

      // The plan step ends at 2 and leaves no planner's record. A plan was
      // named: the step's own verdict again, not a refusal that says the
      // planner refused these settings, which nothing here shows.
      writeFileSync(flag, '2');
      const unsaid = await revise(seed, sent);
      assert.notEqual(unsaid.result.isError, true, said(unsaid.result).slice(0, 2000));
      const bare = JSON.parse(said(unsaid.result));
      assert.equal(bare.exit_code, 2);
      assert.equal(bare.measurement_status, 'no_authenticated_verdict');
      assert.equal(bare.plan_refusal, undefined);
      assert.equal(bare.plan_sha256, undefined);
      assert.doesNotMatch(said(unsaid.result), /PLAN_CHANGED|planner refuses/);
      assert.ok(!bare.meaning.includes(planRetry));
      assert.deepEqual(unsaid.ran, ['plan']);
      // And with no plan named the loop goes ahead, as above.
      const onward = await revise(seed, null);
      assert.equal(JSON.parse(said(onward.result)).exit_code, built.exit_code);
      assert.deepEqual(onward.ran, loop);
    } finally {
      try {
        await stopHTTP(child, exited, () => output);
      } finally {
        rmSync(root, { recursive: true, force: true });
      }
    }
  }
);
