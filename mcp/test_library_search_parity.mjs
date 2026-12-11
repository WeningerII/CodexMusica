// Replays the approved Worker's goldens (tests/library/goldens/317c, captured
// by the old Library Site's capture-library-goldens.cjs; the Site was removed
// from the repo on 2026-11-05, #659, and the script is at 92c9b318) against
// the native search store and requires every response to be byte-identical:
// 363 searches and 20 metadata reads, status and JSON body alike.
//
//   node mcp/test_library_search_parity.mjs STORE_DIR CATALOG_ROOT [GOLDENS_DIR]
//
// The store is built from the same pinned 317c export the goldens job
// rebuilds (library-parity.yml). Search pages are replayed at the Worker's own
// cap of 250; /library/v1 caps them at 100, which is the only intended change.
//
// The goldens hold no collection text (2026-12-10, conversion.json). Each
// captured body is its sha256: the sha256 of JSON.stringify(body), the exact
// string this replay compares. A search string copied from the collection is
// its place, `q_at` (file, line, start and length in code points, `lower` for
// a lower-cased name, and the sha256 of the string), read here from
// CATALOG_ROOT, the checkout of the pinned catalog commit that
// library-parity.yml makes. The string's own hash is checked because a search
// for a neighbouring substring can return the same answer.
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { LibrarySearch, errorBody } from './library_search.js';

const [
  storeDir,
  catalogRoot,
  goldens = path.join(
    path.dirname(new URL(import.meta.url).pathname),
    '..',
    'tests/library/goldens/317c'
  ),
] = process.argv.slice(2);
if (!storeDir || !catalogRoot) {
  console.error(
    'usage: node mcp/test_library_search_parity.mjs STORE_DIR CATALOG_ROOT [GOLDENS_DIR]'
  );
  process.exit(2);
}
const store = new LibrarySearch(storeDir);
const lines = (name) =>
  zlib
    .gunzipSync(fs.readFileSync(path.join(goldens, name)))
    .toString('utf8')
    .trim()
    .split('\n')
    .map(JSON.parse);
const sha256 = (text) => crypto.createHash('sha256').update(text).digest('hex');
// A search string's place, read back from the pinned catalog checkout.
const placed = (params) => {
  if (!params.q_at) return params;
  const {
    q_at: { file, line, start, length, lower },
    ...rest
  } = params;
  const row = fs.readFileSync(path.join(catalogRoot, file), 'utf8').split('\n')[line - 1];
  const q = [...(row ?? '')].slice(start, start + length).join('');
  return { q: lower ? q.toLowerCase() : q, ...rest };
};
const answer = (fn) => {
  try {
    return { status: 200, body: fn() };
  } catch (error) {
    if (!error.status) throw error;
    return { status: error.status, body: errorBody(error) };
  }
};
const failures = [];
const check = (label, got, want) => {
  if (got.status !== want.status || sha256(JSON.stringify(got.body)) !== want.body_sha256)
    failures.push(`${label}: status ${got.status} vs ${want.status}`);
};
const queries = JSON.parse(fs.readFileSync(path.join(goldens, 'queries.json'), 'utf8'));
if (store.snapshotId !== queries.snapshot_id)
  throw new Error(`store snapshot ${store.snapshotId} is not the goldens' ${queries.snapshot_id}`);
const search = lines('search.jsonl.gz');
if (search.length !== queries.search.length)
  failures.push('the search golden count differs from queries.json');
const started = Date.now();
search.forEach((want, i) => {
  const asked = queries.search[i];
  if (!asked || asked.label !== want.label) {
    failures.push(`search ${want.label}: queries.json has ${asked?.label} at ${i}`);
    return;
  }
  const params = placed(asked.params);
  if (asked.params.q_at && sha256(params.q) !== asked.params.q_at.sha256)
    failures.push(
      `search ${want.label}: ${asked.params.q_at.file}:${asked.params.q_at.line} no longer holds its search string`
    );
  check(
    `search ${want.label}`,
    answer(() => store.search(new URLSearchParams(params), { maxLimit: 250 })),
    want
  );
});
const metadata = lines('metadata.jsonl.gz');
for (const want of metadata)
  check(
    `metadata ${want.id}`,
    answer(() => store.metadataById(want.id)),
    want
  );
console.log(
  `${search.length} searches and ${metadata.length} metadata reads replayed in ${Date.now() - started} ms; ${failures.length} differ`
);
for (const f of failures.slice(0, 20)) console.log(`  DIFF ${f}`);
process.exit(failures.length ? 1 : 0);
