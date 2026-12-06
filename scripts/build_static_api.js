#!/usr/bin/env node
// build_static_api.js — pre-compile the codex into a static, server-free "API".
//
// Path A (see README/agent docs): run the deterministic recipe engine at BUILD
// time and write plain files that GitHub Pages already serves. An agent then
// just opens a URL and reads JSON — no server, no key, no per-call cost. All
// compute happens here, once.
//
// Usage:
//   node scripts/build_static_api.js              # full build (all traditions)
//   node scripts/build_static_api.js --limit=20   # sample build (timing/preview)
//   node scripts/build_static_api.js --out=api    # output dir (default: api/)
//   node scripts/build_static_api.js --jobs=1     # force the serial path
//
// PARALLELISM: the per-tradition compile is ~93% of this build's runtime (see
// scripts/_compile_worker.js for the profile) and each tradition is independent,
// so by default the compiles are spread across worker threads. `--jobs=1`
// forces the original serial path — keep it working, it is the reference
// implementation the parallel path must match byte-for-byte.

const fs = require('fs');
const path = require('path');
const os = require('os');
const { Worker } = require('worker_threads');

const C = require('./_loader.js');
const {
  readImageManifest,
  compactInstrumentImages,
  compactTraditionImages,
} = require('./_image_tables.js');
const { AXIS_KEYS, browseItem, bootIndex, proseIndex, starterIds } = require('./_browse_tables.js');
const { engineText } = require('./_page_tables.js');
const { search, seedFromTradition } = require('./search.js');
const { translate } = require('./translate.js');
const {
  buildResolver,
  recordProblems,
  traditionSource,
  RECIPE_CHAR_CEILING,
  stripExpandedVariants,
} = require('./_api_contract.js');

const flags = {};
for (const a of process.argv.slice(2)) {
  if (a.startsWith('--')) {
    const eq = a.indexOf('=');
    if (eq > 0) flags[a.slice(2, eq)] = a.slice(eq + 1);
    else flags[a.slice(2)] = true;
  }
}
// path.resolve (not join) so an ABSOLUTE --out (e.g. a temp dir) is honored,
// while a relative one still resolves against the repo root — matches build_html.
const OUT = path.resolve(__dirname, '..', flags.out || 'api');
const LIMIT = flags.limit ? parseInt(flags.limit, 10) : Infinity;
// The parent waits for the compile workers before writing the catalog.
// Use the process's available CPU count during that phase. Keep the eight
// worker bound because each worker holds its own catalog copy.
const AVAILABLE_CPUS = os.availableParallelism();
const JOBS = flags.jobs ? Math.max(1, parseInt(flags.jobs, 10)) : Math.min(8, AVAILABLE_CPUS);

const EMPTY_OPTS = {
  exclude: new Set(),
  add: new Set(),
  swap: {},
  stapleMode: 'full',
  arrangement: null,
};

function mkdir(p) {
  fs.mkdirSync(p, { recursive: true });
}
function writeJson(p, obj) {
  fs.writeFileSync(p, JSON.stringify(obj, null, 2));
}
// The files the browser app itself fetches are written without indentation:
// browse.json was 10.06 MB pretty-printed and is 7.99 MB compact (2.23 MB vs
// 2.13 MB gzip). The public per-id files stay pretty for people reading them.
function writeJsonCompact(p, obj) {
  fs.writeFileSync(p, JSON.stringify(obj));
}

function compileTradition(t) {
  const seed = seedFromTradition(t.id, [], EMPTY_OPTS);
  if (!seed) return null;
  const result = search(seed, { maxIters: 100 });
  const recipe = translate(result.config, { ceiling: RECIPE_CHAR_CEILING });
  return {
    id: t.id,
    name: t.name,
    family: t.family,
    lineage: t.lineage || null,
    recipe,
    recipe_chars: recipe.length,
    score: Number(result.score.toFixed(3)),
    config: result.config,
    // The raw row fields the lazy-loaded browser app needs to IMPORT this
    // tradition (build workspace cards from it): tuning/room/parts + chain_*.
    // The compiled `config` above is the agent-facing arrangement; the app
    // composes its own cards from these source ids instead.
    source: traditionSource(t),
  };
}

// Compile every tradition in `list` across JOBS worker threads.
//
// Returns a dense array parallel to `list`: entry k is { rec } or { rec: null,
// err } for list[k]. Reassembly is by original index, so the result is
// independent of which worker finished first — see the determinism note in
// _compile_worker.js.
function compileAllParallel(list) {
  // Round-robin rather than contiguous blocks. Contiguous slices would be
  // badly unbalanced: the catalog is authored in themed batches, so one worker
  // would get a run of instrument-dense global traditions while another got
  // sparse electronic ones, and the pool would finish at the speed of the
  // slowest block.
  const buckets = Array.from({ length: JOBS }, () => []);
  list.forEach((_, k) => buckets[k % JOBS].push(k));

  const results = new Array(list.length);
  return Promise.all(
    buckets.map(
      (indices, w) =>
        new Promise((resolve, reject) => {
          if (indices.length === 0) return resolve();
          const worker = new Worker(path.join(__dirname, '_compile_worker.js'), {
            workerData: { indices },
          });
          worker.on('message', (batch) => {
            for (const { i, rec, err } of batch) results[i] = { rec, err };
          });
          worker.on('error', reject);
          worker.on('exit', (code) => {
            if (code !== 0) reject(new Error(`compile worker ${w} exited with code ${code}`));
            else resolve();
          });
        })
    )
  ).then(() => results);
}

async function main() {
  const t0 = Date.now();
  process.stderr.write(
    `Static API compiler: ${JOBS} job(s), os.availableParallelism()=${AVAILABLE_CPUS}\n`
  );
  mkdir(OUT);
  mkdir(path.join(OUT, 'traditions'));
  mkdir(path.join(OUT, 'instruments'));
  // A FULL build writes every record, so a file left from an earlier build
  // names an id the catalog no longer has (a removed or renamed instrument or
  // tradition); nothing below overwrites it. Cleared first, so the output is
  // exactly this build's. A --limit sample writes a prefix and clears nothing.
  if (LIMIT === Infinity)
    for (const dir of ['traditions', 'instruments'])
      for (const f of fs.readdirSync(path.join(OUT, dir)))
        if (f.endsWith('.json')) fs.unlinkSync(path.join(OUT, dir, f));

  // The static API is the agent-facing PRODUCT, so this build is fail-CLOSED:
  // a tradition that won't compile, or any record that breaks a documented
  // promise (over-ceiling recipe, unresolvable config id), is collected and
  // makes the build exit non-zero — never silently dropped. In the publish
  // workflow this aborts before anything reaches the live site.
  const R = buildResolver(C);
  const failures = []; // [{ id, err }] — traditions that threw / returned null
  const contract = []; // ["<id> — <problem>"] — records that break the contract

  // ---- traditions ----
  const traditions = C.TRADITIONS.slice(0, LIMIT);
  const tindex = [];
  const bundle = [];
  const recById = new Map(); // compiled record per live id, reused by the alias files
  const browseItems = []; // Tier-1 index for the lazy-loaded app (light data only)
  let ok = 0,
    fail = 0;
  // `traditions` is a PREFIX of C.TRADITIONS (slice(0, LIMIT)), so a position in
  // this list is the same position in the catalog — which is what the worker
  // indexes into. Keep it a prefix if this ever gains a filter.
  const compiled = JOBS > 1 ? await compileAllParallel(traditions) : null;

  for (let k = 0; k < traditions.length; k++) {
    const t = traditions[k];
    let rec;
    if (compiled) {
      const r = compiled[k] || { rec: null, err: 'worker returned no result' };
      rec = r.rec;
      if (r.err) failures.push({ id: t.id, err: r.err });
    } else {
      try {
        rec = compileTradition(t);
      } catch (e) {
        rec = null;
        failures.push({ id: t.id, err: e.message });
      }
    }
    if (!rec) {
      fail++;
      continue;
    }
    for (const p of recordProblems(rec, R)) contract.push(`${t.id} — ${p}`);
    writeJson(path.join(OUT, 'traditions', `${t.id}.json`), rec);
    recById.set(t.id, rec);
    tindex.push({ id: t.id, name: t.name, family: t.family, href: `traditions/${t.id}.json` });
    bundle.push({
      id: rec.id,
      name: rec.name,
      family: rec.family,
      recipe: rec.recipe,
      recipe_chars: rec.recipe_chars,
    });
    browseItems.push(browseItem(t, C.TRADITION_EXTRAS[t.id] || {}));
    ok++;
    if (ok % 100 === 0) process.stderr.write(`  ...${ok} traditions\n`);
  }
  // ---- retired ids: each stays a working URL ----
  // A merged duplicate keeps its id as an alias (references/_tradition_aliases.json).
  // traditions/{alias}.json is the surviving tradition's record, byte-for-byte
  // the same object, plus `merged_from` naming the id that was asked for — so an
  // old link still yields a recipe, and says which tradition it now is.
  const aliasRows = [];
  for (const aliasId of Object.keys(C.TRADITION_ALIASES).sort()) {
    const a = C.TRADITION_ALIASES[aliasId];
    const rec = recById.get(a.of);
    if (!rec) continue; // a --limit build that never compiled the target
    const { id, ...rest } = rec;
    writeJson(path.join(OUT, 'traditions', `${aliasId}.json`), {
      id,
      merged_from: aliasId,
      ...rest,
    });
    aliasRows.push({ id: aliasId, name: a.name, of: a.of, href: `traditions/${aliasId}.json` });
  }
  writeJson(path.join(OUT, 'traditions', 'index.json'), {
    count: tindex.length,
    items: tindex,
    aliases: aliasRows,
  });
  const aliasMap = Object.fromEntries(aliasRows.map((r) => [r.id, r.of]));
  const browseAliases = Object.fromEntries(
    aliasRows.map((r) => [r.id, { of: r.of, name: r.name }])
  );

  // ---- browse.json: the published Tier-1 index (api/index.json "browse") ----
  // Everything the BROWSE surfaces show (name/family/lineage/parent/axes/
  // instruments/description/exemplars/crossRefs). Only the few row fields an
  // IMPORT needs (tuning/room/parts/chain_*) stay out — they ride in each
  // traditions/{id}.json as `source`, fetched once per imported tradition. The
  // lazy app no longer fetches it: it boots from browse_boot.json and reads
  // browse_prose.json, written below from the same items.
  writeJsonCompact(path.join(OUT, 'browse.json'), {
    name: 'Codex Musica — browse index (Tier-1 data for the lazy-loaded app)',
    generated: new Date().toISOString().slice(0, 10),
    axisKeys: AXIS_KEYS,
    count: browseItems.length,
    items: browseItems,
    // Retired id -> { of, name }: an old id resolves, an old name is findable.
    aliases: browseAliases,
  });

  // ---- browse_boot.json + browse_prose.json: the lazy shell's two halves of browse.json ----
  // The first view needs every genre's name, classification, axes, roster and
  // catalog status, and prose only for the genres the Genre page opens on
  // (STARTER_TRADITIONS in src/app.js). Prose is 85% of browse.json's transfer,
  // so it arrives after the first paint. scripts/_browse_tables.js is the rule;
  // check_api.js holds both files to the catalog through it.
  const starters = starterIds(fs.readFileSync(path.join(__dirname, '..', 'src', 'app.js'), 'utf8'));
  const strays = starters.filter((id) => !C.TRADITIONS.some((t) => t.id === id));
  if (strays.length)
    throw new Error(
      `STARTER_TRADITIONS (src/app.js) names ${strays.join(', ')}, not in the catalog`
    );
  // The lazy shell boots from this file, so it carries the alias map the app
  // resolves retired ids and old names with (Catalog.bootFromIndex).
  writeJsonCompact(path.join(OUT, 'browse_boot.json'), {
    ...bootIndex(browseItems, C.TRADITION_EXTRAS, starters),
    aliases: browseAliases,
  });
  // The genre tree's node descriptions ride here too, under "tree": the lazy
  // page's TREE_NODES carries only each node's id, name and parent, and the
  // picker leaves a description out until this file lands.
  writeJsonCompact(path.join(OUT, 'browse_prose.json'), proseIndex(browseItems, C.TREE_NODES));

  // ---- nav_glyphs.json: room and preface glyph artwork, fetched on demand ----
  // The lazy shell leaves NAV_GLYPH_SVGS (references/09_nav_glyphs.js) out of
  // codex.html and fetches this the first time a room or preface list draws
  // (navGlyphSvg in src/app.js). Only the artwork: the lookup tables stay in the
  // page, and every picture first paint draws is in an eager store.
  writeJson(path.join(OUT, 'nav_glyphs.json'), {
    name: 'Codex Musica — room and preface glyph artwork (Twemoji, CC-BY 4.0)',
    count: Object.keys(C.NAV_GLYPH_SVGS).length,
    svgs: C.NAV_GLYPH_SVGS,
  });

  // ---- lyric_types.json: the Lyrics page's type menu, fetched on demand ----
  // Every relation-registry type an English song can use, as [registry index,
  // name, display place]. scripts/lyric_type_menu.py derives it from lyric-harness/ (Python,
  // which no builder runs) into src/pages/lyric_types.json, and --check holds
  // that file to the registry; it is copied here byte for byte. The page
  // fetches it the first time the Rhymes tool draws (lyTypesLoad in
  // src/pages/lyrics.js). Internal, like nav_glyphs.json: not an endpoint.
  fs.copyFileSync(
    path.join(__dirname, '..', 'src', 'pages', 'lyric_types.json'),
    path.join(OUT, 'lyric_types.json')
  );

  for (const file of ['song-forms.json', 'song-form-relationships.json']) {
    fs.copyFileSync(path.join(__dirname, '..', 'data', file), path.join(OUT, file));
  }

  // ---- engine.json: the instrument engine the lazy shell fetches at its first paint ----
  // (or from <head>, when a saved session needs it to draw).
  // The page copy of references 01, 02, 03 and 07 (instruments, family parts,
  // rooms, chains, tunings, instrument axes, preface lexicon), unmerged, one
  // element per line, written by scripts/_page_tables.js and held to it by
  // check_api.js. Internal, like nav_glyphs.json: not a published endpoint.
  fs.writeFileSync(
    path.join(OUT, 'engine.json'),
    engineText(path.join(__dirname, '..', 'references'))
  );

  // ---- tradition_images.json / instrument_images.json: the two photo tables ----
  // Derived from references/_image_manifest.json by scripts/_image_tables.js and
  // held to it by check_api.js. The Genre page fetches the first after its first
  // paint; the Instrument page fetches the second the first time it draws (the
  // lazy shell no longer inlines it). Neither is in index.json's endpoints: like
  // nav_glyphs.json they are the app's own data, not a published API.
  {
    const manifest = readImageManifest(
      path.join(__dirname, '..', 'references', '_image_manifest.json')
    );
    const traditionImages = compactTraditionImages(
      manifest,
      C.TRADITIONS.map((t) => t.id)
    );
    writeJsonCompact(path.join(OUT, 'tradition_images.json'), {
      name: 'Codex Musica — tradition photos (openly licensed; for the Genre page)',
      count: Object.keys(traditionImages.traditions).length,
      ...traditionImages,
    });
    const instrumentImages = compactInstrumentImages(manifest) || { source: null, instruments: {} };
    writeJsonCompact(path.join(OUT, 'instrument_images.json'), {
      name: 'Codex Musica — instrument photos (openly licensed; for the Instrument page)',
      count: Object.keys(instrumentImages.instruments).length,
      ...instrumentImages,
    });
  }

  // ---- all.json: every recipe in ONE fetch (the universal "paste one link" payload) ----
  writeJson(path.join(OUT, 'all.json'), {
    name: 'Codex Musica — all recipes',
    description:
      'Every tradition with its compressed recording recipe, in one file. ' +
      'For full structured arrangements per tradition, fetch traditions/{id}.json. ' +
      '`aliases` maps each retired (merged) id to the tradition it was merged into.',
    generated: new Date().toISOString().slice(0, 10),
    count: bundle.length,
    items: bundle,
    aliases: aliasMap,
  });

  // ---- instruments (no compute; straight from catalog) ----
  // The live app + MCP connector serve the universal cross-instrument string
  // materials (auto:false/expanded variants injected at load by _merge.js). The
  // static per-instrument files keep each instrument's CURATED variant list so they
  // don't each balloon by the ~360-material union (multi-MB across the dir). An
  // agent that wants the full set uses the live get_instrument tool.
  const iindex = [];
  for (const inst of C.INSTRUMENTS) {
    writeJson(path.join(OUT, 'instruments', `${inst.id}.json`), stripExpandedVariants(inst));
    iindex.push({
      id: inst.id,
      name: inst.name,
      family: inst.family,
      href: `instruments/${inst.id}.json`,
    });
  }
  writeJson(path.join(OUT, 'instruments', 'index.json'), { count: iindex.length, items: iindex });

  // ---- top-level catalog index ----
  writeJson(path.join(OUT, 'index.json'), {
    name: 'Codex Musica — static recipe API',
    description:
      'Pre-compiled recording recipes for recorded-music traditions. ' +
      'Each tradition resolves to a descriptor-stack "recipe" plus a structured arrangement. ' +
      'Static files only — open a URL and read the JSON. No server, no key.',
    generated: new Date().toISOString().slice(0, 10),
    counts: { traditions: tindex.length, instruments: iindex.length, aliases: aliasRows.length },
    endpoints: {
      traditions_index: 'traditions/index.json',
      tradition: 'traditions/{id}.json',
      instruments_index: 'instruments/index.json',
      instrument: 'instruments/{id}.json',
      all: 'all.json',
      browse: 'browse.json',
    },
    license: 'See repository LICENSE.',
  });

  const secs = ((Date.now() - t0) / 1000).toFixed(1);
  process.stderr.write(
    `Done: ${ok} traditions (${fail} failed), ${iindex.length} instruments in ${secs}s -> ${OUT}\n`
  );

  // ---- self-verify: fail CLOSED if any promise is broken ----
  const isFull = LIMIT === Infinity;
  const errs = [];
  if (failures.length) {
    errs.push(`${failures.length} tradition(s) failed to compile:`);
    for (const f of failures.slice(0, 20)) errs.push(`    ${f.id}: ${f.err}`);
  }
  if (isFull && bundle.length !== C.TRADITIONS.length) {
    errs.push(
      `incomplete: built ${bundle.length} of ${C.TRADITIONS.length} traditions (the "all ${C.TRADITIONS.length}" promise)`
    );
  }
  if (contract.length) {
    errs.push(
      `${contract.length} record(s) break the API contract (<=${RECIPE_CHAR_CEILING} chars, resolvable ids):`
    );
    for (const p of contract.slice(0, 20)) errs.push(`    ${p}`);
  }
  if (errs.length) {
    process.stderr.write('\nAPI BUILD FAILED — refusing to publish a broken artifact:\n');
    for (const e of errs) process.stderr.write(`  ✗ ${e}\n`);
    process.exit(1);
  }
  process.stderr.write(
    isFull
      ? `Self-verify OK: ${bundle.length}/${C.TRADITIONS.length} traditions, all recipes <=${RECIPE_CHAR_CEILING} chars, all ids resolve.\n`
      : `Self-verify OK (sample build, --limit=${LIMIT}): per-record contract holds; completeness not asserted.\n`
  );
  return { tindex, iindex };
}

main().catch((e) => {
  process.stderr.write(`\nAPI BUILD FAILED — ${e && e.stack ? e.stack : e}\n`);
  process.exit(1);
});
