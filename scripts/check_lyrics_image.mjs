#!/usr/bin/env node
// Execute the built production image, with no external network or paid model.
// Usage: node scripts/check_lyrics_image.mjs IMAGE_TAG EXPECTED_COMMIT
// CI builds mcp/Dockerfile first; this gate deliberately does not rebuild it.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { access, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { performance } from 'node:perf_hooks';
import { ATTEMPT_MS, READY_MS, getJson, waitForHealth } from './lyrics_image_readiness.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const [image, commit] = process.argv.slice(2);
if (
  !image ||
  image.startsWith('-') ||
  !/^[0-9a-f]{40}$/.test(commit || '') ||
  process.argv.length !== 4
) {
  console.error(
    'Usage: node scripts/check_lyrics_image.mjs IMAGE_TAG EXPECTED_40_CHARACTER_COMMIT'
  );
  process.exitCode = 2;
} else {
  // 7.5 minutes; the workflow step's own limit is 8, so this budget, with
  // its message, ends a slow gate first. ~~300_000~~ (five minutes) until the
  // state test drew its lines (see the harness run below).
  const deadline = performance.now() + 450_000;
  const suffix = randomBytes(8).toString('hex');
  const volume = `lyrics-image-${suffix}`;
  const containers = [];
  let volumeCreated = false;
  let imageId;

  const docker = (
    args,
    { timeoutMs = 30_000, quiet = false, cleanup = false, expectedCode = 0 } = {}
  ) =>
    new Promise((resolve, reject) => {
      const remaining = cleanup ? timeoutMs : Math.min(timeoutMs, deadline - performance.now());
      if (remaining <= 0)
        return reject(new Error('Production image gate exceeded its 7.5-minute execution budget.'));
      const child = spawn('docker', args, { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
      const chunks = [];
      let bytes = 0,
        stopped;
      const timer = setTimeout(() => {
        stopped = new Error(`Docker ${args[0]} exceeded its bounded execution time.`);
        child.kill('SIGKILL');
      }, remaining);
      const output = (data, stream) => {
        bytes += data.length;
        if (bytes > 2 * 1024 * 1024) {
          stopped = new Error(`Docker ${args[0]} exceeded the gate's output limit.`);
          child.kill('SIGKILL');
          return;
        }
        if (quiet) chunks.push(data);
        else stream.write(data);
      };
      child.stdout.on('data', (data) => output(data, process.stdout));
      child.stderr.on('data', (data) => output(data, process.stderr));
      child.once('error', (error) => {
        clearTimeout(timer);
        reject(error);
      });
      child.once('close', (code, signal) => {
        clearTimeout(timer);
        if (stopped) return reject(stopped);
        if (code !== expectedCode)
          return reject(
            new Error(
              `Docker ${args[0]} failed (${signal || code}).${quiet ? ` ${Buffer.concat(chunks).toString('utf8').slice(0, 2000)}` : ''}`
            )
          );
        resolve(Buffer.concat(chunks).toString('utf8').trim());
      });
    });
  const isolation = [
    '--network=none',
    '--memory=2g',
    '--memory-swap=2g',
    '--cpus=1',
    '--pids-limit=256',
    '--env=HTTP_PROXY=',
    '--env=HTTPS_PROXY=',
    '--env=ALL_PROXY=',
    '--env=NO_PROXY=127.0.0.1,localhost',
  ];
  const mounts = async (names) => {
    const args = [];
    for (const name of names) {
      const source = path.join(root, 'mcp', name);
      await access(source);
      if (source.includes(','))
        throw new Error('The checkout path cannot contain a comma for Docker bind mounts.');
      args.push('--mount', `type=bind,src=${source},dst=/app/mcp/${name},readonly`);
    }
    return args;
  };
  const runTests = async (label, files, command, timeoutMs, extra = []) => {
    const name = `lyrics-${label}-${suffix}`;
    containers.push(name);
    console.log(`Production image: ${label} (Node 22, network disabled, 2 GiB limit)`);
    const started = performance.now();
    await docker(
      [
        'run',
        '--name',
        name,
        ...isolation,
        ...(await mounts(files)),
        ...extra,
        '--workdir=/app/mcp',
        '--entrypoint=node',
        imageId,
        ...command,
      ],
      { timeoutMs }
    );
    // Each run's wall, against its limit, so a limit can be set from the log.
    const seconds = ((performance.now() - started) / 1000).toFixed(1);
    console.log(`Production image: ${label} took ${seconds} s of ${timeoutMs / 1000} s`);
  };

  const taggerGrade = `
    import assert from 'node:assert/strict';
    import { Client } from '@modelcontextprotocol/sdk/client/index.js';
    import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
    import { buildServer } from './tools.js';
    import { lyricWorkerState, _workerInternals } from './lyric_tools.js';
    import { execFileSync } from 'node:child_process';
    import { fileURLToPath } from 'node:url';

    const server = buildServer();
    const client = new Client({ name: 'image-tagger', version: '1' }, { capabilities: {} });
    const [caller, endpoint] = InMemoryTransport.createLinkedPair();
    try {
      await Promise.all([server.connect(endpoint), client.connect(caller)]);
      const [lines] = JSON.parse(execFileSync(
        'python3',
        [
          '-B',
          '-c',
          'import json, os, sys; from quality import corpus_lines as drawer; ' +
            'drawer.SONG_DIR = os.environ.get("LYRIC_DRAW_SONGS") or drawer.SONG_DIR; ' +
            'where = drawer.filter_from(letters=True, is_readable=True, plain=True); ' +
            'print(json.dumps(drawer.draw_pairs(1, sys.argv[1], where=where, ' +
            'spread=True, unlike_spelling=True)))',
          'tagger-image-gate',
        ],
        { cwd: fileURLToPath(new URL('../lyric-harness/', import.meta.url)), encoding: 'utf8' }
      ));
      const call = async (name, args, accept) => {
        const reply = await client.callTool({ name, arguments: args });
        assert.notEqual(reply.isError, true, 'the image could not dispatch ' + name);
        return reply.content.map((part) => {
          try { return JSON.parse(part.text); } catch { return null; }
        }).find((value) => value && accept(value));
      };
      const recovered = await call('lyric_recover', { lines }, (value) => value.mandate);
      assert.ok(recovered?.mandate.groups || recovered?.mandate.returns);
      const before = lyricWorkerState();
      const grade = await call(
        'lyric_check',
        { lines: recovered.lines, ...recovered.mandate },
        (value) => value.coverage
      );
      assert.equal(grade?.measurement_status, 'graded');
      assert.equal(
        grade?.coverage.obligations.find(({ id }) => id === 'sentencehood:draft')?.status,
        'answered'
      );
      const warm = process.env.LYRIC_WORKER === '1';
      const state = lyricWorkerState();
      assert.equal(state.enabled, warm);
      assert.equal(state.warm, warm);
      assert.equal(state.served > before.served, warm);
      console.log('Production image: sentencehood answered on the ' + (warm ? 'warm' : 'cold') + ' path');
    } finally {
      _workerInternals.kill();
      await Promise.all([server.close(), client.close()]);
    }
  `;
  const withoutNltk = `
import builtins, runpy, sys
original_import = builtins.__import__
def unavailable(name, *args, **kwargs):
    if name == "nltk":
        raise ModuleNotFoundError("image gate deliberately blocks the NLTK import")
    return original_import(name, *args, **kwargs)
builtins.__import__ = unavailable
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
`;

  const checkTagger = async (songs) => {
    const inventory = '/app/lyric-harness/quality/release_assets.py';
    const check = async (label, pythonArgs, expectedCode) => {
      const name = `lyrics-tagger-${label}-${suffix}`;
      containers.push(name);
      return JSON.parse(
        await docker(
          [
            'run',
            '--name',
            name,
            ...isolation,
            '--entrypoint=python3',
            imageId,
            ...pythonArgs,
            inventory,
            '--check',
          ],
          { timeoutMs: 45_000, quiet: true, expectedCode }
        )
      );
    };
    const ready = await check('present', [], 0);
    assert.equal(ready.ok, true);
    const tagger = ready.assets.find(({ id }) => id === 'tagger_eng');
    assert.equal(tagger?.decision, 'approved');
    assert.ok(tagger.files.length > 0 && tagger.files.every(({ sha256 }) => sha256));
    const refused = await check('missing', ['-c', withoutNltk], 2);
    assert.equal(refused.ok, false);
    assert.deepEqual(refused.errors, [
      'tagger_eng: NLTK package import failed (ModuleNotFoundError)',
    ]);
    assert.equal(refused.manifest_sha256, ready.manifest_sha256);
    assert.deepEqual(refused.assets, ready.assets);
    console.log('Production image: release refuses the missing NLTK import with unchanged assets');

    for (const engine of ['cold', 'warm']) {
      await runTests(`tagger-${engine}`, [], ['--input-type=module', '-e', taggerGrade], 90_000, [
        '--mount',
        `type=bind,src=${songs},dst=/draw-songs,readonly`,
        '--env=LYRIC_DRAW_SONGS=/draw-songs',
        `--env=LYRIC_WORKER=${engine === 'warm' ? '1' : '0'}`,
      ]);
    }
  };

  // Runs inside the actual service container. Only localhost is reachable.
  // The exec limit below is the readiness window, the 10 s status request and
  // 5 s of process start-up and overhead; the 7.5-minute budget still caps it.
  const probeExecMs = READY_MS + 10_000 + 5_000;
  // Neither the signing key nor its hash is written to tool or CI output.
  const probe = `
    import fs from 'node:fs';
    import crypto from 'node:crypto';
    import assert from 'node:assert/strict';
    ${getJson}
    ${waitForHealth}
    const [commit, mode] = process.argv.slice(1);
    assert.equal(process.versions.node.split('.')[0], '22', 'production runtime must be Node 22');
    const health = await waitForHealth('http://127.0.0.1:8080/health', ${READY_MS}, ${ATTEMPT_MS});
    assert.ok(health, 'production server did not become healthy within ${READY_MS / 1000} seconds');
    assert.equal(health.commit, commit, 'health commit must match the built image');
    assert.equal(health.build.commit, commit);
    const baked = JSON.parse(fs.readFileSync('/app/mcp/build_identity.json', 'utf8'));
    assert.equal(baked.commit, commit);
    assert.equal(health.build.release_id, baked.release_id);
    assert.match(health.build.release_id, /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/);
    assert.notEqual(health.build.release_id, 'runtime-cannot-override-this');
    assert.equal(health.recovery.durable, true);
    assert.equal(health.recovery.healthy, true);
    assert.match(health.build.source_sha256, /^[0-9a-f]{64}$/);
    const statusResponse = await getJson('http://127.0.0.1:8080/chat/status', 10_000);
    assert.equal(statusResponse.status, 200);
    const status = statusResponse.body;
    assert.equal(status.enabled, true);
    assert.equal(status.capDurable, true);
    assert.equal(status.accountingBlocked, null);
    const keyFile = '/data/lyrics/chat-secret.key';
    const digestFile = '/data/lyrics/image-gate-signing.digest';
    const key = fs.readFileSync(keyFile, 'utf8').trim();
    if (!/^[0-9a-f]{64}$/.test(key)) throw new Error('Persisted signing key is malformed.');
    if (fs.statSync(keyFile).mode & 0o077) throw new Error('Persisted signing key is not private.');
    const digest = crypto.createHash('sha256').update(key).digest('hex');
    if (mode === 'before') fs.writeFileSync(digestFile, digest, { mode: 0o600 });
    else {
      if (fs.readFileSync(digestFile, 'utf8') !== digest) throw new Error('The signing key changed across a service restart.');
      fs.unlinkSync(digestFile);
    }
    console.log('Production image: healthy pinned build, durable recovery/accounting, private stable signing (' + mode + ' restart)');
  `;

  const checkRestart = async () => {
    await docker(['volume', 'create', volume], { quiet: true });
    volumeCreated = true;
    const server = `lyrics-server-${suffix}`;
    containers.push(server);
    await docker(
      [
        'run',
        '--detach',
        '--name',
        server,
        ...isolation,
        '--mount',
        `type=volume,src=${volume},dst=/data`,
        '--env=LYRIC_RUNTIME_DIR=/data/lyrics',
        '--env=PORT=8080',
        '--env=GEMINI_API_KEY=image-gate-offline-placeholder',
        '--env=BUILD_GIT_COMMIT=runtime-cannot-override-this',
        '--env=RENDER_GIT_COMMIT=runtime-cannot-override-this',
        '--env=BUILD_RELEASE_ID=runtime-cannot-override-this',
        imageId,
      ],
      { quiet: true }
    );
    const config = JSON.parse(await docker(['inspect', server], { quiet: true }))[0];
    assert.equal(config.Image, imageId);
    assert.equal(config.HostConfig.Memory, 2 * 1024 ** 3);
    assert.equal(config.HostConfig.MemorySwap, 2 * 1024 ** 3);
    assert.equal(config.HostConfig.NetworkMode, 'none');
    await docker(['exec', server, 'node', '--input-type=module', '-e', probe, commit, 'before'], {
      timeoutMs: probeExecMs,
    });
    await docker(['restart', '--time=2', server], { quiet: true, timeoutMs: 10_000 });
    await docker(['exec', server, 'node', '--input-type=module', '-e', probe, commit, 'after'], {
      timeoutMs: probeExecMs,
    });
  };

  try {
    imageId = await docker(['image', 'inspect', '--format={{.Id}}', image], { quiet: true });
    assert.match(imageId, /^sha256:[0-9a-f]{64}$/);
    // Use the immutable inspected ID throughout so a moved tag cannot mix builds.
    // The state test draws its lines from the song collection (the owner's
    // rule, 1 Dec 2026: no typed writing in tests). The image ships no corpus,
    // and release_assets.py --check refuses one anywhere under
    // /app/lyric-harness, so the checkout's songs are mounted read-only
    // outside it and named to the drawing tool (mcp/corpus_lines.mjs).
    // Choosing the drawn lines on the real engine costs time. In the image the
    // run took 148.9 s (job 143438616852, PR #957's head), against 88 s for
    // the typed version; the limit is more than twice that. ~~210_000~~ for
    // the typed version. Each run prints its own time against its limit.
    const songs = path.join(root, 'lyric-harness', 'corpus', 'song');
    await access(songs);
    if (songs.includes(','))
      throw new Error('The checkout path cannot contain a comma for Docker bind mounts.');
    // Each lane gets its own container. Wait for all of them before cleanup
    // so one failure cannot interrupt the other checks or leak their state.
    const harness = Promise.allSettled([
      runTests(
        'harness',
        ['test_lyric_state.mjs', 'corpus_lines.mjs', 'rhyme_answer_fixture.mjs'],
        ['test_lyric_state.mjs', '--harness'],
        330_000,
        [
          '--mount',
          `type=bind,src=${songs},dst=/draw-songs,readonly`,
          '--env=LYRIC_DRAW_SONGS=/draw-songs',
        ]
      ),
    ]);
    const shortProbes = Promise.allSettled([
      runTests(
        'persistence',
        ['test_job_store.mjs', 'test_paid_budget.mjs'],
        ['--test', '--test-concurrency=1', 'test_job_store.mjs', 'test_paid_budget.mjs'],
        45_000
      ),
      checkRestart(),
    ]).then(async (results) => {
      const readyFile = process.env.IMAGE_SCAN_READY_FILE;
      if (readyFile && results.every(({ status }) => status === 'fulfilled')) {
        await writeFile(readyFile, '', { flag: 'wx' });
      }
      return results;
    });
    const results = await Promise.allSettled([harness, shortProbes]);
    const failures = results.flatMap((result) =>
      result.status === 'rejected'
        ? [result]
        : result.value.filter(({ status }) => status === 'rejected')
    );
    if (failures.length) throw new Error(failures.map(({ reason }) => reason.message).join('\n'));
    // Do not compete with the existing harness, persistence or restart probes.
    await checkTagger(songs);
    console.log(
      'Production lyrics image gate passed: real harness/worker/proposer/verification and durable restart.'
    );
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  } finally {
    // Killing only the Docker CLI can leave its container alive; remove every
    // named container even after timeout, then remove its private test volume.
    if (containers.length) {
      try {
        await docker(['rm', '--force', ...containers], {
          quiet: true,
          cleanup: true,
          timeoutMs: 10_000,
        });
      } catch (error) {
        console.error(`Container cleanup: ${error.message}`);
        process.exitCode = 1;
      }
    }
    if (volumeCreated) {
      try {
        await docker(['volume', 'rm', '--force', volume], {
          quiet: true,
          cleanup: true,
          timeoutMs: 10_000,
        });
      } catch (error) {
        console.error(`Volume cleanup: ${error.message}`);
        process.exitCode = 1;
      }
    }
  }
}
