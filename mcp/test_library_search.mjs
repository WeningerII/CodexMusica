// Library search: the store builder (lyric-harness/library/search_store.py),
// the engine (library_search.js) and the public routes (library_routes.js),
// on a small synthetic export that exercises each SQLite semantic the engine
// reproduces. Parity with the approved Worker on the real 317c corpus is the
// separate golden replay (test_library_search_parity.mjs, library-parity.yml).
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import zlib from 'node:zlib';
import { test } from 'node:test';
import express from 'express';
import { LibrarySearch, searchText, SEARCH_LIMIT } from './library_search.js';
import { libraryPublicRouter, redactLibraryUrl } from './library_routes.js';
import { drawLines } from './corpus_lines.mjs';

// The song word these fixtures search for is drawn by seed from the song
// collection (the owner's rule, 1 Dec 2026: no typed writing in tests): the
// first drawn last word of three to eight lower-case letters that is part of
// none of the fixed words set beside it, so a search finds it only where a
// test put it. The fixed words carry no imagery: `the`, `again`, `song`,
// `and more`, the stock contributor, the query the log must not record
// (`secret`), and the folded words the folding checks are about.
const BESIDE = ['the', 'again', 'song', 'secret', 'and', 'more', 'anon', 'hafez', 'strasse'];
const WORD_DRAW = drawLines({ n: 40, tag: 'library-search/word', letters: true });
const DRAWN_WORDS = WORD_DRAW.lines.map((d) => d.last_word);
const WORD = DRAWN_WORDS.find((w) => /^[a-z]{3,8}$/.test(w) && !BESIDE.some((b) => b.includes(w)));
assert.ok(WORD, `a drawn word to search for (corpus draw seed ${WORD_DRAW.seed})`);
console.log(
  `library-search word: ${WORD}; passed over ${DRAWN_WORDS.indexOf(WORD)} drawn words ` +
    `(corpus draw seed ${WORD_DRAW.seed})`
);

const here = path.dirname(new URL(import.meta.url).pathname);
const harness = path.join(here, '..', 'lyric-harness');
const sha = (b) => createHash('sha256').update(b).digest('hex');

function summary(id, fields = {}) {
  return {
    availability: 'readable',
    collection_ids: ['col_a'],
    completeness: 'complete',
    contributor_search: 'anon',
    language: 'eng',
    reading_revision: `rev_${id}`,
    reading_unit_id: id,
    title: fields.title_search ?? id,
    title_search: id,
    work_id: `work_${id}`,
    ...fields,
  };
}
// One line per body line, with exact identity spans (search == normalized).
function reading(id, text) {
  const lines = [];
  const spans = [];
  let cp = 0,
    utf16 = 0,
    bytes = 0;
  text.split('\n').forEach((row, i) => {
    const n = Array.from(row).length;
    lines.push({
      id: `line_${id}_${i}`,
      physical_line: i + 1,
      normalized_cp_range: [cp, cp + n],
      source_cp_range: [cp, cp + n],
      source_utf16_range: [utf16, utf16 + row.length],
      byte_range: [bytes, bytes + Buffer.byteLength(row)],
      source_text: row,
      transformation_spans: [
        {
          normalized_cp_range: [cp, cp + n],
          source_cp_range: [cp, cp + n],
          source_utf16_range: [utf16, utf16 + row.length],
          byte_range: [bytes, bytes + Buffer.byteLength(row)],
          precision: 'exact',
          kind: 'kept',
        },
      ],
    });
    spans.push({
      search_cp_range: [cp, cp + n],
      normalized_cp_range: [cp, cp + n],
      precision: 'exact',
    });
    cp += n + 1;
    utf16 += row.length + 1;
    bytes += Buffer.byteLength(row) + 1;
  });
  return { reading_unit_id: id, search: { text, spans }, lines };
}

function writeExport(dir, items, chunkParts = []) {
  fs.mkdirSync(path.join(dir, 'packs'), { recursive: true });
  const packs = [];
  const put = (name, kind, value) => {
    const raw = Buffer.from(JSON.stringify(value));
    fs.writeFileSync(path.join(dir, name), zlib.gzipSync(raw));
    packs.push({ path: name, kind, raw_bytes: raw.length, raw_sha256: sha(raw) });
  };
  put('packs/readings-00000.json.gz', 'readings', { snapshot_id: 'snap', readings: items });
  chunkParts.forEach(([name, part]) => put(name, 'reading_chunks', part));
  fs.writeFileSync(
    path.join(dir, 'import_manifest.json'),
    JSON.stringify({ snapshot_id: 'snap', packs })
  );
}

function build(t, items, chunkParts) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'library-search-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  writeExport(path.join(root, 'export'), items, chunkParts);
  execFileSync(
    'python3',
    ['-m', 'library.search_store', path.join(root, 'export'), path.join(root, 'store')],
    {
      cwd: harness,
      stdio: 'pipe',
    }
  );
  const store = new LibrarySearch(path.join(root, 'store'));
  t.after(() => store.close());
  return { store, dir: path.join(root, 'store') };
}
const item = (id, fields, text) => ({
  summary: summary(id, fields),
  reading: text === undefined ? null : reading(id, text),
  reading_chunks: {},
  reading_is_header: false,
  reading_parts: [],
});
const q = (params) => new URLSearchParams(params);
const ids = (body) => body.items.map((x) => x.reading_unit_id);

test('order is UTF-8 byte order (SQLite BINARY), ties broken by id', (t) => {
  const { store } = build(t, [
    item('u3', { title_search: 'éclair' }, 'x'),
    item('u1', { title_search: 'apple' }, 'x'),
    item('u2', { title_search: 'Zebra' }, 'x'),
    item('u0', { title_search: 'apple' }, 'x'),
  ]);
  assert.deepEqual(ids(store.search(q({}))), ['u2', 'u0', 'u1', 'u3']);
});

test('contributor order puts the empty contributor first, then title, then id', (t) => {
  const { store } = build(t, [
    item('u1', { title_search: 'b', contributor_search: 'zed' }, 'x'),
    item('u2', { title_search: 'a', contributor_search: null }, 'x'),
    item('u3', { title_search: 'a', contributor_search: 'zed' }, 'x'),
  ]);
  assert.deepEqual(ids(store.search(q({ sort: 'contributor' }))), ['u2', 'u3', 'u1']);
});

test('instr: first match, 1-based in code points, projected onto the right line', (t) => {
  const { store } = build(t, [item('u1', {}, `ḤĀFEẒ ${WORD}\nthe ${WORD} again`)]);
  const body = store.search(q({ q: WORD }));
  assert.equal(body.total, 1);
  const hit = body.items[0].search_hit;
  // After the name's 5 code points and a space.
  assert.deepEqual(hit.normalized_cp_range, [6, 6 + WORD.length]);
  assert.equal(hit.line_id, 'line_u1_0');
  assert.equal(hit.row_offset, 0);
  assert.equal(hit.precision, 'exact');
  assert.deepEqual(hit.source_ranges[0].codepoint_range, [6, 6 + WORD.length]);
  assert.equal(body.items[0].snippet, `ḤĀFEẒ ${WORD}`);
});

test('a match never spans two units, and empty bodies never claim one', (t) => {
  const { store } = build(t, [
    item('u1', {}, 'ab'),
    item('u2', { availability: 'held' }),
    item('u3', {}, 'cd'),
  ]);
  assert.equal(store.search(q({ q: 'bc' })).total, 0);
  assert.equal(store.search(q({ q: 'cd' })).items[0].reading_unit_id, 'u3');
});

test("lower() is ASCII-only, and an all-space contributor matches everyone (instr(x,'') = 1)", (t) => {
  const { store } = build(t, [
    item('u1', { contributor_search: 'ÉMILE DUPONT' }, 'x'),
    item('u2', { contributor_search: 'someone' }, 'x'),
  ]);
  assert.deepEqual(ids(store.search(q({ contributor: 'dupont' }))), ['u1']);
  assert.equal(store.search(q({ contributor: 'émile' })).total, 0, 'É is not lowered');
  assert.equal(store.search(q({ contributor: '   ' })).total, 2);
});

test('filters: equality, "all", collection membership and work', (t) => {
  const { store } = build(t, [
    item('u1', { language: 'eng', collection_ids: ['a', 'b'] }, 'x'),
    item('u2', { language: 'cym', availability: 'held', collection_ids: ['b'] }),
    item('u3', { language: 'eng', completeness: 'excerpt', collection_ids: ['c'] }, 'x'),
  ]);
  assert.deepEqual(ids(store.search(q({ language: 'eng' }))), ['u1', 'u3']);
  assert.equal(store.search(q({ language: 'all' })).total, 3);
  assert.deepEqual(ids(store.search(q({ availability: 'held' }))), ['u2']);
  assert.deepEqual(ids(store.search(q({ completeness: 'excerpt' }))), ['u3']);
  assert.deepEqual(ids(store.search(q({ collection: 'b' }))), ['u1', 'u2']);
  assert.deepEqual(ids(store.search(q({ work: 'work_u3' }))), ['u3']);
});

test('held units: metadata and an empty snippet, never a hit projection', (t) => {
  const { store } = build(t, [item('u1', { availability: 'held', title_search: WORD })]);
  const body = store.search(q({ q: WORD }));
  assert.equal(body.items[0].snippet, '');
  assert.equal(body.items[0].search_hit, null);
  assert.equal(store.metadataById('u1').availability, 'held');
});

test("paging and validation follow the Worker's Number() rules; the page cap is 100", (t) => {
  const { store } = build(
    t,
    Array.from({ length: 120 }, (_, i) => item(`u${String(i).padStart(3, '0')}`, {}, 'x'))
  );
  assert.equal(store.search(q({ limit: '250' })).items.length, SEARCH_LIMIT);
  assert.equal(store.search(q({ limit: '250' }), { maxLimit: 250 }).items.length, 120);
  const page = store.search(q({ offset: '110' }));
  assert.equal(page.items.length, 10);
  assert.equal(page.next_offset, null);
  assert.equal(store.search(q({ limit: ' 5 ' })).items.length, 5, 'Number(" 5 ") is 5');
  for (const bad of [
    { limit: '0' },
    { limit: '' },
    { limit: 'abc' },
    { offset: '-1' },
    { offset: '1.5' },
  ])
    assert.throws(
      () => store.search(q(bad)),
      (e) => e.code === 'BAD_QUERY' && e.status === 400
    );
  assert.throws(
    () => store.search(q({ q: 'a'.repeat(501) })),
    (e) => e.code === 'BAD_QUERY'
  );
  assert.equal(store.search(q({ q: 'a'.repeat(500) })).total, 0);
});

test('a page over 2 MiB drops trailing items, as the Worker did', (t) => {
  const big = 'x'.repeat(1_200_000);
  const { store } = build(t, [
    item('u1', { padding: big }, 'x'),
    item('u2', { padding: big }, 'x'),
  ]);
  const body = store.search(q({}));
  assert.equal(body.items.length, 1);
  assert.equal(body.total, 2);
  assert.equal(body.next_offset, 1);
});

test('header readings: logical chunks are joined and projection reads only what it needs', (t) => {
  const id = 'h1';
  const text = 'first line\nsecond line holds the word';
  const r = reading(id, text);
  const part = (field, index, count, value) => [
    `packs/reading_chunks-${field.replace('.', '_')}-${index}.json.gz`,
    {
      field,
      part_index: index,
      part_count: count,
      reading_unit_id: id,
      reading_revision: `rev_${id}`,
      value,
    },
  ];
  const parts = [
    part('search.text', 0, 2, text.slice(0, 11)),
    part('search.text', 1, 2, text.slice(11)),
    part('search.spans', 0, 1, r.search.spans),
    part('lines', 0, 1, r.lines),
  ];
  const chunks = {};
  for (const [name, p] of parts) (chunks[p.field] ??= []).push(name);
  const { store } = build(
    t,
    [
      {
        summary: summary(id),
        reading: { reading_unit_id: id },
        reading_chunks: chunks,
        reading_is_header: true,
        reading_parts: [],
      },
    ],
    parts
  );
  const hit = store.search(q({ q: 'word' })).items[0].search_hit;
  assert.equal(hit.line_id, 'line_h1_1');
  assert.equal(hit.row_offset, 1);
});

test('searchText folds as the Worker did: NFC, casefold table, whitespace collapse', () => {
  assert.equal(searchText(`  The\u00a0 ${WORD.toUpperCase()}\n\tSTRASSE `), `the ${WORD} strasse`);
  assert.equal(searchText('Straße'), 'strasse');
  assert.equal(searchText('é'), 'é');
});

test('a truncated column refuses to load', (t) => {
  const { dir } = build(t, [item('u1', {}, 'abc')]);
  fs.truncateSync(path.join(dir, 'body.bin'), 1);
  assert.throws(() => new LibrarySearch(dir), /truncated/);
});

async function serve(t, router) {
  const app = express();
  app.use('/library/v1', router);
  const server = http.createServer(app);
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  t.after(() => server.close());
  const base = `http://127.0.0.1:${server.address().port}/library/v1`;
  return (p, init) => fetch(base + p, init);
}

test('routes: health, cacheable search and metadata, refusals', async (t) => {
  const { store } = build(t, [item('u1', { title_search: `${WORD} song` }, `the ${WORD}`)]);
  const get = await serve(t, libraryPublicRouter({ search: store }));
  const health = await (await get('/health')).json();
  assert.equal(health.contract, 1);
  assert.equal(health.snapshot_id, 'snap');
  assert.equal(health.search_ready, true);
  assert.equal(health.analysis_available, false);
  assert.deepEqual(health.counts, { units: 1, readable: 1 });
  // The numbering capability the page reads before it sends a marker.
  assert.deepEqual(health.capabilities, {
    pronunciation_numbering: ['v1', 'v1+voices', 'v2', 'v2+voices'],
  });

  const res = await get(`/search?q=${WORD}`);
  assert.equal(res.status, 200);
  assert.equal(res.headers.get('cache-control'), 'public, max-age=300');
  const etag = res.headers.get('etag');
  assert.equal((await res.json()).total, 1);
  assert.equal(
    (await get(`/search?q=${WORD}`, { headers: { 'If-None-Match': etag } })).status,
    304
  );

  const bad = await get('/search?limit=0');
  assert.equal(bad.status, 400);
  assert.equal(bad.headers.get('cache-control'), 'no-store');
  assert.deepEqual(await bad.json(), {
    error: {
      code: 'BAD_QUERY',
      message: 'Invalid search page.',
      remedy: 'Check the input and try again.',
    },
  });
  assert.equal((await get('/metadata/u1')).status, 200);
  assert.equal((await get('/metadata/nope')).status, 404);
  assert.equal((await get('/metadata/bad%20id')).status, 400);
  assert.equal((await get('/search', { method: 'POST' })).status, 405);
  assert.equal((await get('/nothing')).status, 404);
});

test('without an installed store, search answers 503 and health says so', async (t) => {
  const get = await serve(t, libraryPublicRouter({ search: null }));
  assert.equal((await get('/search?q=x')).status, 503);
  const health = await (await get('/health')).json();
  assert.equal(health.search_ready, false);
  assert.equal(health.snapshot_id, null);
});

test('the request log never records search terms', async (t) => {
  assert.equal(redactLibraryUrl('/library/v1/search?q=my+secret'), '/library/v1/search?<redacted>');
  assert.equal(redactLibraryUrl('/library/v1/search'), '/library/v1/search');
  assert.equal(redactLibraryUrl('/library/v1/metadata/u1'), '/library/v1/metadata/u1');
  assert.equal(redactLibraryUrl('/mcp?x=1'), '/mcp?x=1');
  // Every spelling Express routes to search, through a real app logging the
  // way server_http.js does: each answers 200 and none logs its query.
  const { store } = build(t, [item('u1', { title_search: `${WORD} song` }, `the secret ${WORD}`)]);
  const app = express();
  const logged = [];
  app.use((req, _res, next) => (logged.push(redactLibraryUrl(req.originalUrl)), next()));
  app.use('/library/v1', libraryPublicRouter({ search: store }));
  const server = http.createServer(app);
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  t.after(() => server.close());
  const origin = `http://127.0.0.1:${server.address().port}`;
  for (const p of [
    '/library/v1/search?q=secret',
    '/LIBRARY/v1/search?q=secret',
    '/library/V1/Search?q=secret',
    '/library/v1/search/?q=secret',
  ]) {
    const res = await fetch(origin + p);
    assert.equal(res.status, 200, p);
    assert.equal((await res.json()).total, 1, p);
  }
  assert.equal(logged.length, 4);
  for (const url of logged) assert.doesNotMatch(url, /secret/, url);
});

test('a malformed request answers the JSON, uncached refusal, never an HTML page', async (t) => {
  const { store } = build(t, [item('u1', {}, 'x')]);
  const get = await serve(t, libraryPublicRouter({ search: store }));
  for (const p of ['/metadata/%E0%A4%A', '/metadata/%']) {
    const res = await get(p);
    assert.equal(res.status, 400, p);
    assert.match(res.headers.get('content-type'), /application\/json/, p);
    assert.equal(res.headers.get('cache-control'), 'no-store', p);
    assert.equal((await res.json()).error.code, 'BAD_REQUEST', p);
  }
});

test('the store refuses U+0000, where SQLite and the port would disagree', (t) => {
  for (const [fields, text] of [
    [{}, 'abc\u0000def'],
    [{ title_search: 'a\u0000b' }, 'x'],
    [{ contributor_search: 'a\u0000b' }, 'x'],
  ])
    assert.throws(() => build(t, [item('u1', fields, text)]), /U\+0000/);
});

// The old Library Site's Worker folded with lib/unicode-casefold.json, whose
// bytes this copy matched by sha256 until the Site was removed from the repo
// on 2026-11-05 (#659; last at 92c9b318). This copy is now the only one, so
// the Worker's hash is pinned here instead.
test("the fold table is the Worker's own, byte for byte", () => {
  assert.equal(
    sha(fs.readFileSync(path.join(here, 'library_casefold.json'))),
    '24eb3573c56bae4928187f5f3626de6a271269178f47e4afc82cb36c1e815cc3'
  );
});

test('search has a per-address abuse ceiling of 600 a minute, with Retry-After', async (t) => {
  const { store } = build(t, [item('u1', {}, 'x')]);
  let now = 1_000_000;
  const get = await serve(
    t,
    libraryPublicRouter({ search: store, ipOf: (req) => req.headers['x-test-ip'], now: () => now })
  );
  const from = (ip) => get('/search', { headers: { 'x-test-ip': ip } });
  for (let i = 0; i < 600; i++) assert.equal((await from('a')).status, 200);
  const refused = await from('a');
  assert.equal(refused.status, 429);
  assert.ok(Number(refused.headers.get('retry-after')) >= 1);
  assert.equal((await refused.json()).error.code, 'RATE_LIMITED');
  assert.equal((await from('b')).status, 200, 'another address is unaffected');
  now += 60_000;
  assert.equal((await from('a')).status, 200, 'the next minute is open again');
});

// server_http.js loads the Library stores on FIRST USE, never before listen():
// built at startup they pushed the resident server past the capacity matrix's
// 30 s startup gate (Production qualification runs 86 and 87). /health reports
// the load state without causing a load; the first /library/v1 request loads
// every configured store once; an unusable store is `failed` and named, and
// its routes answer 503.
async function spawnServer(t, env) {
  const { spawn } = await import('node:child_process');
  const net = await import('node:net');
  const listener = net.createServer();
  await new Promise((r) => listener.listen(0, '127.0.0.1', r));
  const port = listener.address().port;
  await new Promise((r) => listener.close(r));
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'library-lazy-'));
  const child = spawn(process.execPath, [path.join(here, 'server_http.js')], {
    cwd: path.join(here, '..'),
    env: {
      ...process.env,
      PORT: String(port),
      GEMINI_API_KEY: '',
      LYRIC_RUNTIME_DIR: root,
      LIBRARY_SEARCH_DIR: '',
      LIBRARY_EXPORT_DIR: '',
      LIBRARY_CORPUS_DIR: '',
      READER_CATALOG_DIR: '',
      ...env,
    },
  });
  let log = '';
  child.stdout.on('data', (c) => (log += c));
  child.stderr.on('data', (c) => (log += c));
  t.after(() => {
    child.kill('SIGKILL');
    fs.rmSync(root, { recursive: true, force: true });
  });
  const base = `http://127.0.0.1:${port}`;
  const deadline = Date.now() + 60_000;
  for (;;) {
    try {
      if ((await fetch(`${base}/health`)).ok) break;
    } catch {}
    if (child.exitCode != null) assert.fail(`the HTTP server exited: ${log}`);
    if (Date.now() > deadline) assert.fail(`/health never answered: ${log}`);
    await new Promise((r) => setTimeout(r, 50));
  }
  const library = async () => (await (await fetch(`${base}/health`)).json()).library;
  return { base, library, log: () => log };
}

test('server_http loads a configured search store on first use, not at startup', async (t) => {
  const { dir } = build(t, [item('u1', {}, `${WORD} and more`)]);
  const server = await spawnServer(t, { LIBRARY_SEARCH_DIR: dir });
  assert.deepEqual(await server.library(), { state: 'not_loaded', failures: [], corpus: 'absent' });
  assert.deepEqual(
    await server.library(),
    { state: 'not_loaded', failures: [], corpus: 'absent' },
    'twice'
  );
  const res = await fetch(`${server.base}/library/v1/search?q=${WORD}`);
  assert.equal(res.status, 200);
  assert.deepEqual(ids(await res.json()), ['u1']);
  assert.deepEqual(await server.library(), { state: 'ready', failures: [], corpus: 'absent' });
});

test('an unusable store is reported failed, by name, and its routes answer 503', async (t) => {
  const missing = path.join(os.tmpdir(), `library-lazy-missing-${process.pid}`);
  const server = await spawnServer(t, { LIBRARY_SEARCH_DIR: missing });
  assert.deepEqual(await server.library(), { state: 'not_loaded', failures: [], corpus: 'absent' });
  assert.doesNotMatch(server.log(), /search store is unusable/, 'nothing loaded at startup');
  const res = await fetch(`${server.base}/library/v1/search?q=${WORD}`);
  assert.equal(res.status, 503);
  assert.equal((await res.json()).error.code, 'LIBRARY_UNAVAILABLE');
  assert.deepEqual(await server.library(), {
    state: 'failed',
    failures: ['search'],
    corpus: 'absent',
  });
  await fetch(`${server.base}/library/v1/health`);
  assert.equal((await server.library()).state, 'failed');
});

test('with no Library store configured the state is absent after first use', async (t) => {
  const server = await spawnServer(t, {});
  assert.equal((await fetch(`${server.base}/library/v1/search?q=${WORD}`)).status, 503);
  assert.deepEqual(await server.library(), { state: 'absent', failures: [], corpus: 'absent' });
});

// The corpus packages are hashed in the background once the stores load. A
// package that fails its hash must not leave the Library reported ready
// (3PO's #544 review: a same-size corrupted package passed as healthy).
function corpusPackages(t, { corrupt = false } = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'library-lazy-corpus-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const snapshot = 'a'.repeat(64);
  const packages = {};
  for (const [format, size] of Object.entries({ text: 3000, json: 5000, csv: 4000 })) {
    const bytes = randomBytes(size);
    const filename = `codex-musica-library-${format}-${snapshot.slice(0, 12)}.zip`;
    // Same size, different bytes: only the hash can tell.
    fs.writeFileSync(
      path.join(dir, filename),
      corrupt && format === 'json' ? randomBytes(size) : bytes
    );
    packages[format] = {
      format,
      filename,
      sha256: sha(bytes),
      bytes: size,
      entry_count: 1,
      content_type: 'application/zip',
      parts: [],
    };
  }
  fs.writeFileSync(
    path.join(dir, 'package-manifest.json'),
    JSON.stringify({ schema_version: 1, snapshot_id: snapshot, scope: 'all_readable', packages })
  );
  return dir;
}
async function settledCorpus(server) {
  const deadline = Date.now() + 30_000;
  for (;;) {
    const library = await server.library();
    if (library.corpus !== 'verifying') return library;
    if (Date.now() > deadline) assert.fail('corpus verification never finished');
    await new Promise((r) => setTimeout(r, 50));
  }
}

test('verified corpus packages leave the Library ready', async (t) => {
  const server = await spawnServer(t, { LIBRARY_CORPUS_DIR: corpusPackages(t) });
  assert.equal((await fetch(`${server.base}/library/v1/health?load=1`)).status, 200);
  assert.deepEqual(await settledCorpus(server), {
    state: 'ready',
    failures: [],
    corpus: 'verified',
  });
});

test('a corpus package that fails its hash marks the Library failed, by name', async (t) => {
  const server = await spawnServer(t, { LIBRARY_CORPUS_DIR: corpusPackages(t, { corrupt: true }) });
  assert.equal((await fetch(`${server.base}/library/v1/health?load=1`)).status, 503);
  assert.deepEqual(await settledCorpus(server), {
    state: 'failed',
    failures: ['corpus'],
    corpus: 'failed',
  });
  assert.equal(
    (await (await fetch(`${server.base}/library/v1/health`)).json()).search_ready,
    false
  );
});

test('public health observes unloaded stores and concurrent first searches return complete data', async (t) => {
  const { dir } = build(t, [item('u1', {}, `${WORD} and more`)]);
  const server = await spawnServer(t, { LIBRARY_SEARCH_DIR: dir });
  for (let i = 0; i < 2; i++) {
    const health = await (await fetch(`${server.base}/library/v1/health`)).json();
    assert.equal(health.search_ready, false);
    assert.equal(health.stores.state, 'not_loaded');
    assert.equal(health.counts, null);
    assert.equal(health.snapshot_id, null);
  }
  const responses = await Promise.all(
    [1, 2].map(() => fetch(`${server.base}/library/v1/search?q=${WORD}`))
  );
  for (const response of responses) {
    assert.equal(response.status, 200);
    assert.deepEqual(ids(await response.json()), ['u1']);
  }
});

test('a failed first load can recover on explicit retry after the store is repaired', async (t) => {
  const { dir } = build(t, [item('u1', {}, `${WORD} and more`)]);
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'library-retry-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const missing = path.join(root, 'store');
  const server = await spawnServer(t, { LIBRARY_SEARCH_DIR: missing });
  assert.equal((await fetch(`${server.base}/library/v1/search?q=${WORD}`)).status, 503);
  fs.cpSync(dir, missing, { recursive: true });
  await fetch(`${server.base}/library/v1/health`);
  assert.equal((await server.library()).state, 'failed');
  const responses = await Promise.all(
    [1, 2].map(() => fetch(`${server.base}/library/v1/search?q=${WORD}`))
  );
  for (const response of responses) {
    assert.equal(response.status, 200);
    assert.deepEqual(ids(await response.json()), ['u1']);
  }
  assert.equal((await server.library()).state, 'ready');
});

test('constructor closes metadata descriptor when projection is unavailable', (t) => {
  const { dir } = build(t, [item('u1', {}, 'text')]);
  fs.unlinkSync(path.join(dir, 'projection.bin'));
  const before = fs.readdirSync('/proc/self/fd').length;
  for (let i = 0; i < 3; i++) assert.throws(() => new LibrarySearch(dir), /ENOENT/);
  assert.equal(fs.readdirSync('/proc/self/fd').length, before);
});

test('body windows preserve first matches, UTF-8 positions and unit boundaries', (t) => {
  const { store, dir } = build(t, [item('u1', {}, 'text')]);
  assert.equal(store.body, undefined, 'the corpus body must not remain in a resident Buffer');
  const window = 1024 * 1024;
  const texts = [
    '',
    'x'.repeat(window - 2) + '🌊needle' + 'x'.repeat(window) + 'needle',
    '',
    'ab',
    'cd',
    'needle🌊needle',
    'é'.repeat(window) + 'needle',
    '',
  ];
  const parts = texts.map((s) => Buffer.from(s));
  const offsets = [0];
  for (const part of parts) offsets.push(offsets.at(-1) + part.length);
  fs.writeFileSync(path.join(dir, 'body.bin'), Buffer.concat(parts));
  store.offsets.body = Uint32Array.from(offsets);
  const originalRead = fs.readSync;
  const lengths = [];
  fs.readSync = function (fd, buf, offset, length, position) {
    if (fd === store.bodyFd) lengths.push(length);
    // Exercise short reads too, including in the middle of a UTF-8 character.
    return originalRead(fd, buf, offset, Math.min(length, 65537), position);
  };
  t.after(() => {
    fs.readSync = originalRead;
  });
  for (const query of ['needle', '🌊needle', 'é', 'abcd', 'absent', 'x🌊', '🌊n']) {
    const needle = Buffer.from(query);
    const want = new Map();
    parts.forEach((part, i) => {
      const at = part.indexOf(needle);
      if (at >= 0) want.set(i, at);
    });
    assert.deepEqual(store._matches('body', needle, new Map()), want, query);
  }
  const prefix = texts[6].indexOf('needle');
  assert.equal(
    store._bodyCodePoints(offsets[6], offsets[6] + Buffer.byteLength(texts[6].slice(0, prefix))),
    window
  );
  assert.ok(
    Math.max(...lengths) <= window + 10,
    'reads remain bounded independently of corpus size'
  );
  fs.truncateSync(path.join(dir, 'body.bin'), 0);
  assert.throws(() => store._matches('body', Buffer.from('needle'), new Map()), /truncated/);
});
