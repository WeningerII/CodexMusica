#!/usr/bin/env node
// check_payload_budget.js — what the lazy page costs to download, held to five
// gzip budgets.
//
// Step 9 took the instrument engine out of the lazy codex.html: the page went
// from 1,155,985 B gzipped to 497,884, and the engine tables became one
// internal file, api/engine.json, asked for at the first paint (from <head>
// when a saved session needs it to draw). Step 10 moved the two render tables
// (each tradition's signature, and how common each descriptor is) into that
// file too, and the genre tree's node descriptions into api/browse_prose.json:
// the page went to 354,872 (355,196 once the catalog's gap fill and merge
// landed beside it). Nothing else holds the page to that size.
// build_html --check caps each <script> block at the renderer's 1 MiB parse
// ceiling and proves the engine slots are empty, and check_lazy_app proves the
// first view makes no engine accessor read; all of it passes on a page that
// has regrown by hundreds of kilobytes of something else: the glyph artwork or
// the photo table back inline, a new runtime module, a comment. This gate
// measures the bytes themselves.
//
// THE FIVE BUDGETS, in bytes after Node zlib level 6 (gzip -6: zlib's default
// level, and the one the step-9 and step-10 measurements were taken at). What
// a host sends depends on its own compressor, so these are a fixed yardstick,
// not a transfer size.
//
//   page         codex.html                                  <=   393,216 (384 KiB)
//   critical     codex.html + api/browse_boot.json            <=   710,656 (694 KiB)
//                — the two transfers the first view waits for, each gzipped
//                on its own, as each is served
//   inline-data  every labelled data <script> block of the    <=    86,016 (84 KiB)
//                page, concatenated: each block whose
//                `// ─── label ───` does not start with `runtime: ` (the
//                references tables the page still carries, and the engine
//                block's slots, codec and INSTRUMENT_INDEX). The template's
//                own unlabelled blocks and the runtime modules are not data.
//   engine       api/engine.json                              <=   778,240 (760 KiB)
//                — not on the first view's path, but a restored session's
//                first draw and every action that creates a card wait for it
//                (Engine in src/app.js)
//   add-path     codex.html + api/browse_boot.json            <= 1,399,808 (1,367 KiB)
//                + api/engine.json, each gzipped on its own
//                — everything an early Add, or a restored session's first
//                draw, has to download before it can finish. Step 10 was held
//                to both finishing no later than on step 9's page; this is
//                that bar in bytes. A page that only moves its
//                bytes into api/engine.json passes the page budget and fails
//                this one: the two render tables written there plain, not
//                through scripts/_engine_codec.js, measure 1,440,962.
//
// WHERE THE NUMBERS CAME FROM. Step 10 as built (2026-10-08) measured page
// 354,962, critical 592,076, inline-data 74,529, engine 690,355 and add-path
// 1,282,431. Merged with main's catalog gap fill and duplicate merge (7,755
// traditions; their signatures now come from references/10_tradition_signatures.js),
// it measures page 355,196, critical 645,681, inline-data 74,525, engine
// 712,192 and add-path 1,357,873, and the limits were re-derived from those
// by step 10's rule: the page, critical and inline-data limits a whole number
// of KiB above the figures (9.6%, 10.1% and 15.4% headroom), and add-path the
// KiB nearest the middle between the build and the two tables written plain
// (3.1% headroom), each low enough that what step 10 took out cannot come
// back unseen: the page's 33,924 B of headroom is less than either render
// table would add back (the signatures' references file 74,373 B gzipped, the
// frequencies' src/app.js mirror 75,454), inline-data's 11,491 less than the
// tree's node descriptions (33,502), and add-path's 41,935 about half of what
// the two tables written plain would cost (83,089): a drift of a few KB
// either way neither fails step 10 nor lets that plain write through
// (faults.js 10q). Main before step 10 (97c52d26f) measures page 462,992,
// critical 753,477, inline-data 106,896, engine 729,821 and add-path
// 1,483,298: it fails all four of those budgets, and must. Critical and
// add-path sit above step 10's pre-merge limits (655,360 and 1,318,912), set
// before the catalog grew the boot index by 53 KB gzipped and the signatures
// by 22 KB; against main's own (critical 778,240, no add-path) every limit
// here is lower or new. The engine limit is step 9's, unchanged:
// the step-9 prototype's 713,289 plus headroom, rounded up to a multiple of
// 20 KiB. The step-8 page, with the engine inline, measures 1,155,985 /
// 1,391,523 / 769,171 and has no engine file; it fails here too.
//
// RAISING A BUDGET NEEDS A CITED LIGHTHOUSE RUN. A limit here moves up only in
// a commit that cites, beside the new number, a Lighthouse mobile run of the
// page at its new size, taken as the step-9 prototype's were: the Lighthouse
// version, n >= 5 interleaved runs reported as medians, and the step-8 head
// and a never-boots control in the same session. Step 9's reference point:
// Lighthouse 13.5 mobile, simulated throttling, against a local gzip-6 server,
// medians of 5, the page at 497,884 B: FCP 3.09 s, LCP 4.66 s, TBT 0.81 s,
// TTI 4.85 s, score 0.58 (the step-8 head in the same session: 6.39 s, 8.08 s,
// 1.87 s, 9.26 s, 0.33). The add-path budget stands for a timed bar as well,
// so raising it also needs the slow-phone early Add and restored session
// timed, interleaved, against the page it replaces. A bigger number with no
// run behind it is how a budget stops being one. Lowering a limit needs
// nothing.
//
// THE SHAPE COMES FIRST. The budgets describe the lazy shell with its engine
// block, so they are refused, with exit 2, for any other page: one without the
// builder's `const CODEX_LAZY_API = '…'` switch (an embedded build), one whose
// labelled data blocks declare no `function CODEX_ENGINE_COMMIT` (the engine
// tables are inline again, or the page predates step 9), or a pair missing
// api/browse_boot.json or api/engine.json. The measurements still print, so a
// refusal says how far off the page is.
//
// OVER BUDGET, each budget over is listed with the five largest pieces behind
// it, each gzipped on its own: <script> blocks by label for the page (and the
// markup outside them, template and comments, as one piece), plus the boot
// index for critical; data blocks for inline-data; lines of api/engine.json,
// one engine element each, for engine; and all of those together for
// add-path.
//
// THE LIBRARY ROWS (docs/library-native-design.md, "Byte budgets"). A page
// built with CODEX_LIBRARY=1 carries the Library's stub, and is held to these
// too. The five above are not raised for it:
//
//   library-stub         the stub: the `runtime: src/pages/library.js` block, <=   4,096
//                        the head's Library preload (the unlabelled block
//                        that names library/code/) and every
//                        #surface-library rule of the styles, concatenated
//   library-<chunk>      each code chunk LIBRARY_CHUNKS names, read beside
//                        the page: core and reader 20,480, analysis 30,720,
//                        compare 6,144, inflate 4,096, marks 4,096 (the
//                        connection views' visual system, measured 3,670 B
//                        with #640's factory minifier). A chunk with no row
//                        here fails: a new chunk cannot ship unbudgeted
//   library-shelves-path codex.html + core + library/data/catalog.json  <= 407,200
//                        — what the Library's first view waits for. Reported
//                        absent, not failed, while library/data/ is not
//                        beside the page (PR 2 publishes it)
//   library-growth       with --base=FILE (the same tree built without the  <=   6,144
//                        flag): the flagged page's gzip minus the base's —
//                        what every existing route pays for the Library
//
// MEASURED when the rows arrived (PR 3, over a base that already carried the
// derived 56px brand mark): stub 2,390 (library.js 1,885 of it), core 260 (the
// placeholder PR 4 replaces), growth 2,176. The design's ceilings stand; PR 4
// lowers each chunk's to its measured port +15%.
//
// library-reader-path (codex.html + core + reader + the largest r/ head file,
// <= 425,984) arrives with the reader chunk in PR 4. A flagged page whose stub
// names no chunk, whose head has no Library preload, or whose chunk file is
// missing is refused with exit 2, like any other wrong shape.
//
// No promise is registered for this budget, so this gate carries no coverage
// tag (check_promises.js holds those to a bijection). It runs in test:serial
// after test:lazy, on the committed pair, and in CI's freshness job on the
// fresh build.
//
// Usage:
//   node scripts/check_payload_budget.js                     # codex.html + api/ of this tree
//   node scripts/check_payload_budget.js --html=FILE         # api/ beside FILE, as the page fetches it
//   node scripts/check_payload_budget.js --html=FILE --api=DIR
//   node scripts/check_payload_budget.js --html=FLAGGED --api=DIR --base=DEFAULT
// Relative paths resolve against the repository root.
// Exit 0 within every budget; 1 if any budget is over; 2 if the page is not the
// lazy shell carrying the engine block, or a file the budgets read is missing;
// 3 on a flag this script does not take.

'use strict';
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');

const ROOT = path.join(__dirname, '..');

// Raising one of these needs a cited Lighthouse run: see the header.
const BUDGETS = {
  // ~~389120~~ raised 2026-12-06 to 390,144 (+1,024 B) for Your recipe's
  // select mode and its row and genre actions, which add 688 B: main 334606709c
  // measured 388,834 B, the change 389,522 B. John approved the raise without
  // a Lighthouse run on 2026-12-06 ("Approved", in the session that built it;
  // recorded in the PR's description). Owner-approved exception; no
  // performance certification. ~~390144~~ raised 2026-12-06 to 392,192
  // (+2,048 B) for the phone recipe bar and hide-on-scroll,
  // the fade-through page change, the Instrument Filter and Genre's shared
  // row, which add 1,706 B together: main ef6ce91a5a measured 389,522 B, all
  // four merged 391,228 B. John approved the raise without a Lighthouse run
  // on 2026-12-06 ("Approved, raise the budgets and start"). Owner-approved
  // exception; no performance certification. ~~392192~~ raised 2026-12-07 to
  // 393,216 (+1,024 B) for the one sidebar control (Genre, Instrument, Map,
  // Library, Your recipe), which adds 496 B: main dd56435433 measured
  // 391,717 B, the change 392,213 B. John approved the raise without a
  // Lighthouse run on 2026-12-07 ("Raise by 1 KiB", in the session that built
  // it; recorded in #1037). Owner-approved exception; no performance
  // certification.
  page: 393216,
  critical: 710656,
  'inline-data': 86016,
  engine: 778240,
  'add-path': 1399808,
};
const TOP = 5;
// The Library's rows (see THE LIBRARY ROWS above). Lowering needs nothing;
// raising one needs the same cited run as the five above.
const LIBRARY_BUDGETS = {
  'library-stub': 4096,
  'library-core': 20480,
  'library-reader': 20480,
  // John explicitly approved 30 KiB on 2026-10-31 (Sentinel_216d6218275c8191a7ec41fdeb34b55f).
  // Owner-approved exception to the Lighthouse citation policy above; not certification.
  // Family integration measured 25,425 B gzip-6 (before: 24,272). Preliminary local
  // Chromium 151, 412x823, CPU 4x / Slow-4G, 3 interleaved pairs: median first
  // Connections use 7,230 -> 7,251 ms; warm revisit 468 -> 441 ms. Captured API
  // fixture, zero server delay; small cohort, not production latency or Lighthouse.
  'library-analysis': 30720,
  'library-compare': 6144,
  'library-inflate': 4096,
  'library-marks': 4096,
  'library-works': 12288,
  'library-rights': 12288,
  'library-readertools': 12288,
  // The connection views' DOM bindings and their owner (live region, keys,
  // URL, phone sheet, mount): measured 2,792 B gzip on 2026-10-30 with #640's
  // factory minifier, so 4 KiB with room to grow. A new row, unmerged.
  // John approved this 24-byte increase on 2026-10-31 (Sentinel_4bd356900bb08191b05ddfa56f90483a).
  // Owner-approved exception to the Lighthouse citation policy; no performance certification.
  // ~~4120~~ raised 2026-11-03 to 4,240 (+120 B) for #683's Escape focus fix
  // (#656 item 6), measured at 4,236 B. John's approval, relayed by R2 on #683
  // (comment 6608479966). Same exception policy; no performance certification.
  'library-connection-bindings': 4240,
  // Root-approved new component row: 5,321 B gzip measured on the combined
  // source, 2026-10-30. Existing ceilings are unchanged.
  'library-connection-views': 6144,
  // ~~393216~~ raised 2026-10-25 to 400,640 (the merged interface batch
  // measured 399,587 B, plus ~1 KB headroom). Owner-authorised ship ("merge
  // the built fixes and get them live"). Lighthouse evidence on #519 comment
  // 6400551234: pooled LCP +3.6% (4,202 -> 4,352 ms), FCP +150 ms from a
  // byte-threshold step (one more simulated round trip), not a code path.
  // ~~400640~~ raised 2026-11-03 to 400,720 (+80 B) for #684's genre place
  // line (#656 item 7), measured at 400,710 B after merging main. John's
  // approval, relayed by R2 on #684 (comment 6609415589), replacing the earlier
  // 400,689 figure. Owner-approved exception; no performance certification.
  // ~~400720~~ raised 2026-11-04 to 400,724 (+4 B) for #712's stale Return
  // focus fix, measured at 400,724 B after merging main 661aa6018. First of
  // three steps (#712, #711, #717) toward at most 401,056, approved by John
  // and recorded by R2 on #665 (comment 6632168810). Owner-approved
  // exception; no performance certification.
  // ~~400724~~ raised 2026-11-04 to 401,056 (+332 B), John's ceiling, for
  // release train D (#711, #717, #718, #719, #726). That combined tree,
  // built on main 10b42689f, measures exactly 401,056 B; #717 on that main
  // alone measures 400,933 B, and #711 alone 400,844 B. Third of three steps
  // (#712, #711, #717), approved by John and recorded by R2 on #665
  // (comment 6632168810). Owner-approved exception; no performance
  // certification.
  // ~~401056~~ raised 2026-11-05 to 402,080 (+1,024 B), John's ceiling, for
  // release train F′ (which absorbs train G: #778, #779, #736, and later
  // #732 and the instrument baseline fix). F′ on main fe7c0fafd measures
  // 401,259 B before #732 (+369 B) and the baseline fix (+13 B). Approved by
  // John to R2 on 2026-11-05 and recorded by R2 on #665 (comment
  // 6661728058). Owner-approved exception; no performance certification.
  // ~~402080~~ raised 2026-11-20 to 403,104 (+1,024 B) for #907's model
  // picker, which adds 460 B: main cfea6a84e3 measured 402,071 B (9 B under), the
  // picker 402,531 B. John approved the raise without a Lighthouse run on
  // 2026-11-20, recorded in #907's description. Owner-approved exception; no
  // performance certification. ~~403104~~ raised 2026-12-06 to 404,128
  // (+1,024 B) for the same select mode as the page budget above, which adds
  // 688 B here too: main measured 403,094 B (10 B under), the change 403,782 B.
  // Owner-approved exception (John, 2026-12-06); no performance certification.
  // ~~404128~~ raised 2026-12-06 to 406,176 (+2,048 B) for the same four
  // changes as the page budget above: all four merged measure 405,488 B.
  // Owner-approved exception (John, 2026-12-06); no performance certification.
  // ~~406176~~ raised 2026-12-07 to 407,200 (+1,024 B) for the same sidebar
  // control as the page budget above: main measured 405,934 B, the change
  // 406,435 B. Owner-approved exception (John, 2026-12-07, #1037); no
  // performance certification.
  'library-shelves-path': 407200,
  'library-growth': 6144,
};

// ──────────────────────────── argv ────────────────────────────
const KNOWN_FLAGS = new Set(['html', 'api', 'base']);
const flags = {};
const refused = [];
for (const a of process.argv.slice(2)) {
  const m = a.match(/^--([a-z-]+)=(.+)$/);
  if (m && KNOWN_FLAGS.has(m[1])) flags[m[1]] = m[2];
  else refused.push(a);
}
if (refused.length) {
  for (const a of refused)
    console.error(`check_payload_budget: "${a}" is not a flag of this script`);
  console.error('  flags: --html=FILE --api=DIR --base=FILE (see the header)');
  process.exit(3);
}

const gz = (bytes) => zlib.gzipSync(bytes, { level: 6 }).length;
const n = (v) => String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
const shown = (p) => {
  const rel = path.relative(ROOT, p);
  return rel && !rel.startsWith('..') && !path.isAbsolute(rel) ? rel : p;
};

const htmlPath = path.resolve(ROOT, flags.html || 'codex.html');
if (!fs.existsSync(htmlPath)) {
  console.error(`check_payload_budget: FAIL — no page at ${shown(htmlPath)}`);
  process.exit(2);
}
const pageBuf = fs.readFileSync(htmlPath);
const html = pageBuf.toString('utf8');

// ──────────────────────────── the page's blocks ────────────────────────────
// Read as build_html --check reads them: every <script>…</script>, its label
// the `// ─── label ───` line the builder opens each block with.
const LABEL = /^\s*\/\/ ─── (.*?) ───/;
const blocks = [...html.matchAll(/<script\b[^>]*>[\s\S]*?<\/script>/gi)].map((m) => {
  const block = m[0];
  const body = block.replace(/^<script\b[^>]*>/i, '').replace(/<\/script>$/i, '');
  const label = body.match(LABEL);
  return {
    block,
    at: m.index,
    body,
    labeled: !!label,
    name: label ? label[1] : '(unlabelled) ' + body.trim().split('\n')[0].slice(0, 50),
  };
});
const isRuntime = (b) => b.labeled && b.name.startsWith('runtime: ');
const dataBlocks = blocks.filter((b) => b.labeled && !isRuntime(b));
// The lazy switch is spelled by the builder alone and emitted verbatim, never
// minified (build_html.js), which is why ui_reachability_check.js and tandem.js
// key off the same substring. Its value is where the page fetches api/ from.
const lazySwitch = blocks
  .filter(isRuntime)
  .map((b) => b.body.match(/\bconst CODEX_LAZY_API = '([^']*)';/))
  .find(Boolean);
// The engine block declares CODEX_ENGINE_COMMIT. src/app.js only CALLS it, so
// the declaration is looked for in the data blocks, where only the builder's
// engine block can put it.
const engineBlock = dataBlocks.find((b) => /\bfunction\s+CODEX_ENGINE_COMMIT\s*\(/.test(b.body));

const apiDir = flags.api
  ? path.resolve(ROOT, flags.api)
  : path.resolve(path.dirname(htmlPath), lazySwitch ? lazySwitch[1] : 'api');
const bootPath = path.join(apiDir, 'browse_boot.json');
const enginePath = path.join(apiDir, 'engine.json');
const bootBuf = fs.existsSync(bootPath) ? fs.readFileSync(bootPath) : null;
const engineBuf = fs.existsSync(enginePath) ? fs.readFileSync(enginePath) : null;

// ──────────────────────────── the pieces behind each budget ────────────────────────────
const piece = (name, text) => {
  const bytes = Buffer.from(text, 'utf8');
  return { name, raw: bytes.length, gzip: gz(bytes) };
};
// Everything between the <script> blocks: the template's markup and styles,
// and any HTML comment, as one piece.
let outside = '';
let from = 0;
for (const b of blocks) {
  outside += html.slice(from, b.at);
  from = b.at + b.block.length;
}
outside += html.slice(from);
const pagePieces = () => [
  ...blocks.map((b) => piece(b.name, b.block)),
  piece('(markup outside <script>: template, styles, comments)', outside),
];
// One engine element per line: `["TABLE", value]`, INSTRUMENTS in runs of
// several lines (scripts/_page_tables.js, engineText).
const enginePieces = () => {
  const lines = engineBuf.toString('utf8').split('\n');
  const tableOf = (line) => (line.match(/^\["([A-Z_][A-Z0-9_]*)"/) || [])[1];
  const total = {};
  for (const line of lines)
    if (tableOf(line)) total[tableOf(line)] = (total[tableOf(line)] || 0) + 1;
  const seen = {};
  return lines.map((line, i) => {
    const table = tableOf(line);
    if (!table) return piece(`api/engine.json line ${i + 1}`, line);
    seen[table] = (seen[table] || 0) + 1;
    const run = total[table] > 1 ? ` [${seen[table]}/${total[table]}]` : '';
    return piece(`api/engine.json line ${i + 1}: ${table}${run}`, line);
  });
};

const dataText = dataBlocks.map((b) => b.body + '\n').join('');
const pageGzip = gz(pageBuf);
const measured = [
  { id: 'page', gzip: pageGzip, what: shown(htmlPath), pieces: pagePieces },
  {
    id: 'critical',
    gzip: bootBuf ? pageGzip + gz(bootBuf) : null,
    what: `${shown(htmlPath)} + ${shown(bootPath)}`,
    pieces: () => [...pagePieces(), piece(shown(bootPath), bootBuf.toString('utf8'))],
  },
  {
    id: 'inline-data',
    gzip: gz(Buffer.from(dataText, 'utf8')),
    what: `${dataBlocks.length} labelled data <script> blocks, concatenated`,
    pieces: () => dataBlocks.map((b) => piece(b.name, b.body)),
  },
  {
    id: 'engine',
    gzip: engineBuf ? gz(engineBuf) : null,
    what: shown(enginePath),
    pieces: enginePieces,
  },
  {
    id: 'add-path',
    gzip: bootBuf && engineBuf ? pageGzip + gz(bootBuf) + gz(engineBuf) : null,
    what: `${shown(htmlPath)} + ${shown(bootPath)} + ${shown(enginePath)}`,
    pieces: () => [
      ...pagePieces(),
      piece(shown(bootPath), bootBuf.toString('utf8')),
      ...enginePieces(),
    ],
  },
];

// ──────────────────────────── the Library's rows ────────────────────────────
const shape = [];
const libraryBlock = blocks.find((b) => b.name === 'runtime: src/pages/library.js');
if (libraryBlock) {
  // The head's preload names the chunks' paths; only it does among the
  // unlabelled blocks (the stub's own LIBRARY_CHUNKS table is labelled).
  const preloads = blocks.filter((b) => !b.labeled && b.body.includes('library/code/'));
  const styles = [...html.matchAll(/<style\b[^>]*>([\s\S]*?)<\/style>/gi)].map((m) => m[1]);
  const libraryCss = styles
    .flatMap((css) => css.match(/[^{}]*#surface-library[^{}]*\{[^{}]*\}/g) || [])
    .join('');
  if (!preloads.length) shape.push('a Library page with no Library preload in <head>');
  const stubText = libraryBlock.body + preloads.map((b) => b.body).join('') + libraryCss;
  measured.push({
    id: 'library-stub',
    gzip: gz(Buffer.from(stubText, 'utf8')),
    what: `src/pages/library.js + ${preloads.length} head preload + ${n(libraryCss.length)} B of #surface-library CSS`,
    pieces: () => [
      piece('runtime: src/pages/library.js', libraryBlock.body),
      ...preloads.map((b) => piece(b.name, b.body)),
      piece('#surface-library CSS', libraryCss),
    ],
  });
  const chunks = new Map(
    [...libraryBlock.body.matchAll(/"(library\/code\/([a-z][a-z0-9_-]*)\.[0-9a-f]{10}\.js)"/g)].map(
      (m) => [m[2], m[1]]
    )
  );
  if (!chunks.size) shape.push('a Library page whose stub names no chunk (an embedded build?)');
  const chunkGzip = {};
  for (const [name, rel] of chunks) {
    const file = path.join(path.dirname(htmlPath), rel);
    if (!fs.existsSync(file)) {
      shape.push(`${shown(file)} (the ${name} chunk) is absent`);
      continue;
    }
    const bytes = fs.readFileSync(file);
    chunkGzip[name] = gz(bytes);
    const id = 'library-' + name;
    if (!(id in LIBRARY_BUDGETS)) LIBRARY_BUDGETS[id] = 0; // no row: fails, and says so
    measured.push({
      id,
      gzip: chunkGzip[name],
      what: shown(file) + (LIBRARY_BUDGETS[id] ? '' : ' — a chunk with no budget row'),
      pieces: () => [piece(shown(file), bytes.toString('utf8'))],
    });
  }
  const catalogPath = path.join(path.dirname(htmlPath), 'library', 'data', 'catalog.json');
  const catalogBuf = fs.existsSync(catalogPath) ? fs.readFileSync(catalogPath) : null;
  measured.push({
    id: 'library-shelves-path',
    gzip: catalogBuf && chunkGzip.core ? pageGzip + chunkGzip.core + gz(catalogBuf) : null,
    what: catalogBuf
      ? `${shown(htmlPath)} + core + ${shown(catalogPath)}`
      : `not measured: no ${shown(catalogPath)} beside the page`,
    pieces: pagePieces,
  });
  if (flags.base) {
    const basePath = path.resolve(ROOT, flags.base);
    if (!fs.existsSync(basePath)) shape.push(`--base ${shown(basePath)} is absent`);
    else
      measured.push({
        id: 'library-growth',
        gzip: pageGzip - gz(fs.readFileSync(basePath)),
        what: `${shown(htmlPath)} minus ${shown(basePath)}`,
        pieces: pagePieces,
      });
  }
  Object.assign(BUDGETS, LIBRARY_BUDGETS);
} else if (flags.base) {
  shape.push("--base measures the Library's growth, but this page has no Library stub");
}

// ──────────────────────────── report ────────────────────────────
console.log(`check_payload_budget — bytes after gzip -6 (Node zlib level 6)`);
console.log(`  ${'budget'.padEnd(12)} ${'gzip'.padStart(11)}  ${'limit'.padStart(9)}`);
for (const m of measured) {
  const limit = BUDGETS[m.id];
  const verdict =
    m.gzip === null
      ? 'absent'
      : m.gzip > limit
        ? `OVER by ${n(m.gzip - limit)}`
        : `${Math.round((m.gzip / limit) * 100)}%`;
  console.log(
    `  ${m.id.padEnd(12)} ${(m.gzip === null ? '—' : n(m.gzip)).padStart(11)}  ${n(limit).padStart(9)}  ${verdict.padEnd(18)} ${m.what}`
  );
}

if (!lazySwitch)
  shape.push(
    "no `const CODEX_LAZY_API = '…'` in a runtime block: this is not the lazy shell (an embedded build?)"
  );
if (!engineBlock)
  shape.push(
    'no labelled data block declares `function CODEX_ENGINE_COMMIT`: the engine tables are inline, or the page predates the engine block'
  );
if (!bootBuf) shape.push(`${shown(bootPath)} is absent`);
if (!engineBuf) shape.push(`${shown(enginePath)} is absent`);
if (shape.length) {
  console.error(
    `check_payload_budget: FAIL — ${shown(htmlPath)} with ${shown(apiDir)} is not the lazy shell carrying the instrument-engine block, so these budgets do not apply to it:`
  );
  for (const s of shape) console.error(`  ✗ ${s}`);
  process.exit(2);
}

const over = measured.filter((m) => m.gzip !== null && m.gzip > BUDGETS[m.id]);
if (over.length) {
  console.error(
    `check_payload_budget: FAIL — ${over.length} budget(s) over. Raising one needs a cited Lighthouse run (see the header).`
  );
  for (const m of over) {
    console.error(
      `  ✗ ${m.id}: ${n(m.gzip)} B gzip, over its ${n(BUDGETS[m.id])} B by ${n(m.gzip - BUDGETS[m.id])} B (${m.what}). Its ${TOP} largest pieces, each gzipped alone:`
    );
    for (const p of m
      .pieces()
      .sort((a, b) => b.gzip - a.gzip)
      .slice(0, TOP))
      console.error(
        `      ${n(p.gzip).padStart(9)} B gzip  ${n(p.raw).padStart(11)} B raw  ${p.name.slice(0, 90)}`
      );
  }
  process.exit(1);
}
const held = measured.filter((m) => m.gzip !== null);
console.log(
  `check_payload_budget: PASS — all ${held.length} budgets hold` +
    (held.length < measured.length
      ? ` (${measured.length - held.length} not measured: ${measured
          .filter((m) => m.gzip === null)
          .map((m) => m.id)
          .join(', ')})`
      : '')
);
