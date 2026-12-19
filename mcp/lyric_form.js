// Connect the declared catalog pattern to the sung-line coordinates of the reader.
import readyCounts from './catalog_ready.js';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { checkReaderForm, describeForm, pindaricTriads, realizeForm } from '../src/song-forms.mjs';
import {
  CREATION_LIMITS,
  openCoupletEnding,
  projectSongFormCreation,
} from '../src/song-form-creation.mjs';
import { gradeObservations } from '../src/song-form-grade.mjs';
import { printedSteps, paragraphCount } from '../src/song-form-printing.mjs';
import { formMandate } from '../src/song-form-mandate.mjs';

import { usesFunctionReadings } from '../src/song-form-function-readings.mjs';

let catalog;
async function formCatalog() {
  return (catalog ??= JSON.parse(
    await readFile(new URL('../data/song-forms.json', import.meta.url), 'utf8')
  ));
}

// A DRAW BY SEED (owner's ruling, 2026-12-07: "if one is not named pick
// with a seed"). ~~`randomInt` from node:crypto~~ drew the catalog setting
// afresh on every sweep, so one seed and one request could plan different
// shapes on two calls. `seededInts(seed)` returns a generator of integers
// below a bound, fixed by the seed alone (a 32-bit mix of the seed's text).
function seededInts(seed) {
  let h = 2166136261;
  for (const ch of `catalog-sweep:${seed}`) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  let state = h >>> 0;
  return (bound) => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((((t ^ (t >>> 14)) >>> 0) / 4294967296) * bound) | 0;
  };
}

export function sweepCount(seed, { minValue, maxValue }) {
  return minValue + seededInts(`count:${seed}`)(maxValue - minValue + 1);
}

function shuffled(values, next) {
  const result = [...values];
  for (let i = result.length - 1; i > 0; i--) {
    const j = next(i + 1);
    [result[i], result[j]] = [result[j], result[i]];
  }
  return result;
}

// THE SPREAD BELOW OFFERS NO SETTING ANY MORE (owner's ruling, 2026-12-14:
// anything not given is drawn by seed). ~~It drove multi-path settings~~;
// those are now drawn by the seed (`drawCounts`). What it keeps still fits
// the length model and fills the shared shuffle, so the stream that orders
// every other form is consumed as before. A single template path uses the
// full generated domain on its own stream.
// Each count path of a variant takes its own value. A variant offers:
//   - the lockstep vectors: every path at min, at min+1, at min+2;
//   - each path stepped alone from the anchor, the others held there: at
//     each SPREAD offset above its min, at its cap, and at its highest ready
//     value (found by bisection below the first refused one).
// The anchor is the first lockstep vector that is ready. If none is, it is
// the first ready vector one path's SPREAD reaches from the all-min vector.
// A path's cap is the smallest of its max, min + CEILING, and the largest
// value whose realization holds at most maxLines lines and maxSections
// sections. A setting is kept only if it projects ready, inside
// CREATION_LIMITS, with no textual-function section.
// Bound: a variant of k paths keeps at most 3 + 12k settings and realizes at
// most 3 + 29k vectors. A stated length adds at most one setting (the length
// search below).
const SPREAD = [0, 1, 2, 4, 8, 16, 32, 64, 128, 256];
const LENGTH_SEARCH = { counted: 4096, projected: 24 };
// No path goes more than this far above its min.
const CEILING = CREATION_LIMITS.maxLines;
const reach = ({ min, max }) => Math.min(max ?? Infinity, min + CEILING);

function repeats(node, path, counts) {
  if (Object.hasOwn(counts, path)) return counts[path];
  return node.times === undefined ? 1 : Array.isArray(node.times) ? node.times[0] : node.times;
}

// The lines and sections a realization of these counts holds, counted on the
// pattern without realizing it.
function extent(node, counts, path = '1') {
  const copies = repeats(node, path, counts);
  const one = { lines: node.unit === 'line' ? 1 : 0, sections: node.unit === 'section' ? 1 : 0 };
  if (copies && node.unit !== 'line')
    node.children?.forEach((child, i) => {
      const inner = extent(child, counts, `${path}.${i + 1}`);
      one.lines += inner.lines;
      one.sections += inner.sections;
    });
  return { lines: copies * one.lines, sections: copies * one.sections };
}

function withinExtent({ lines, sections }) {
  return lines <= CREATION_LIMITS.maxLines && sections <= CREATION_LIMITS.maxSections;
}

// The existing form, variant and window streams must not consume count draws.
function repeatInts(seed, id, variant) {
  const next = seededInts(JSON.stringify(['repeat', seed, id, variant]));
  const size = 2 ** 32;
  return (bound) => {
    let word;
    do word = next(size) >>> 0;
    while (word >= size - (size % bound));
    return word % bound;
  };
}

function knownLines(contract) {
  return contract.sections.reduce((sum, section) => sum + (section.lines ?? 0), 0);
}

function openLength(contract) {
  return contract.sections.some((section) => section.lines === null);
}

function withinLimits(contract) {
  const known = knownLines(contract);
  return (
    contract.sections.length <= CREATION_LIMITS.maxSections &&
    known <= CREATION_LIMITS.maxLines &&
    (openLength(contract) || known >= CREATION_LIMITS.minLines)
  );
}

function variantSettings(forms, id, root, { index, counts: paths }, named) {
  const projected = new Map();
  const kept = new Map();
  function project(selected) {
    if (named) selected = { ...selected, ...named.counts };
    const key = JSON.stringify(selected);
    if (!projected.has(key)) {
      let contract = null;
      if (withinExtent(extent(root, selected))) {
        try {
          const realization = realizeForm(forms, id, { variant: index, counts: selected });
          const result = projectSongFormCreation(realization, selected);
          if (named && result.status !== 'ready')
            for (const reason of result.reasons) named.reasons.add(reason.code);
          if (
            result.status === 'ready' &&
            result.contract &&
            (named || !result.contract.sections.some((section) => section.textualFunction)) &&
            withinLimits(result.contract)
          )
            contract = result.contract;
        } catch (error) {
          if (!(error instanceof RangeError)) throw error;
          named?.reasons.add(error.message);
        }
      }
      projected.set(key, contract);
    }
    return projected.get(key);
  }
  function keep(selected) {
    const contract = project(selected);
    if (contract) kept.set(JSON.stringify(selected), contract);
    return contract;
  }
  const lockstep = [0, 1, 2].map((offset) =>
    Object.fromEntries(
      paths.map((bound) => [bound.path, Math.min(bound.min + offset, reach(bound))])
    )
  );
  let anchor = lockstep.find(keep);
  lockstep.forEach(keep);
  anchor ??=
    paths
      .flatMap((bound) =>
        SPREAD.filter((offset) => bound.min + offset <= reach(bound)).map((offset) => ({
          ...lockstep[0],
          [bound.path]: bound.min + offset,
        }))
      )
      .find(project) ?? lockstep[0];
  const at = (path, value) => ({ ...anchor, [path]: value });
  for (const bound of paths) {
    const { path, min } = bound;
    let cap = reach(bound);
    if (!withinExtent(extent(root, at(path, cap)))) {
      let low = min;
      while (cap - low > 1) {
        const mid = Math.floor((low + cap) / 2);
        if (withinExtent(extent(root, at(path, mid)))) low = mid;
        else cap = mid;
      }
      cap = low;
    }
    const tried = [...new Set([...SPREAD.map((offset) => min + offset), cap])]
      .filter((value) => value <= cap)
      .sort((a, b) => a - b);
    let top = tried.filter((value) => keep(at(path, value))).at(-1);
    let refused = tried.find((value) => value > top);
    if (top === undefined || refused === undefined) continue;
    while (refused - top > 1) {
      const mid = Math.floor((top + refused) / 2);
      if (project(at(path, mid))) top = mid;
      else refused = mid;
    }
    keep(at(path, top));
  }
  let scalar;
  if (paths.length === 1) {
    const [{ path, min, max }] = paths;
    const values = readyCounts[forms.findIndex((form) => form.id === id)][index];
    // A supplied occurrence can change eligibility. Project the actual pins.
    const domain =
      named && Object.keys(named.counts).length && max != null
        ? Array.from({ length: max - min + 1 }, (_, offset) => min + offset)
        : values;
    scalar = domain.map((value) => project({ [path]: value })).filter(Boolean);
  }
  return {
    scalar,
    id,
    variant: index,
    root,
    paths,
    project,
    settings: [...kept.values()],
    fits: new Map(),
  };
}

// The length model: a setting's known total as a function of one measure of
// its counts. The measure is the realization's line count, or one path's
// count. The model is the identity on line count when every kept setting
// fits it, else the first affine fit that every kept setting satisfies.
// Null when the kept settings fix none.
function lengthModel({ root, paths, settings }) {
  const fixed = settings
    .filter((contract) => !openLength(contract))
    .map((contract) => ({
      counts: contract.counts,
      size: extent(root, contract.counts),
      known: knownLines(contract),
    }));
  const lineCount = (counts, size) => size.lines;
  if (!fixed.length) return null;
  if (fixed.every(({ size, known }) => size.lines === known))
    return { measure: lineCount, r0: 0, k0: 0, dr: 1, dk: 1 };
  for (const measure of [
    lineCount,
    ...paths.map(
      ({ path }) =>
        (counts) =>
          counts[path]
    ),
  ]) {
    const points = fixed.map(({ counts, size, known }) => [measure(counts, size), known]);
    const [r0, k0] = points[0];
    const other = points.find(([value]) => value !== r0);
    if (!other) continue;
    const sign = other[0] > r0 ? 1 : -1;
    const [dr, dk] = [sign * (other[0] - r0), sign * (other[1] - k0)];
    if (dk > 0 && points.every(([value, known]) => (known - k0) * dr === dk * (value - r0)))
      return { measure, r0, k0, dr, dk };
  }
  return null;
}

// THE LENGTH SEARCH finds the first count vector inside the caps whose known
// total is `lines`. Paths go in catalog order from their min. The measure
// only grows with a count, so a subtree is skipped when its lowest vector is
// past the target or its highest falls short. On the last path, each value
// at the target is projected, lowest first. LENGTH_SEARCH bounds the work.
// Outcomes:
//   open        every kept setting leaves a length open; the filter decides.
//   kept        a kept setting already has this total.
//   found       the search adds the setting it found.
//   infeasible  no vector the model admits is ready at this total.
//   exhausted   the budget ran out first; the search says nothing.
//   unmodeled   no length model, so no search.
function fitLength(variant, lines) {
  if (!variant.fits.has(lines)) variant.fits.set(lines, searchLength(variant, lines));
  return variant.fits.get(lines);
}

function searchLength(variant, lines) {
  const fixed = variant.settings.filter((contract) => !openLength(contract));
  if (!fixed.length) return { outcome: 'open' };
  if (fixed.some((contract) => knownLines(contract) === lines)) return { outcome: 'kept' };
  variant.model ??= lengthModel(variant) ?? false;
  const { model, root, paths } = variant;
  if (!model) return { outcome: 'unmodeled' };
  const budget = { ...LENGTH_SEARCH };
  const work = () => ({
    counted: LENGTH_SEARCH.counted - budget.counted,
    projected: LENGTH_SEARCH.projected - budget.projected,
  });
  if (((lines - model.k0) * model.dr) % model.dk) return { outcome: 'infeasible', ...work() };
  const target = model.r0 + ((lines - model.k0) * model.dr) / model.dk;
  const spent = () => budget.counted <= 0 || budget.projected <= 0;
  const bottom = Object.fromEntries(paths.map(({ path, min }) => [path, min]));
  const top = Object.fromEntries(paths.map((bound) => [bound.path, reach(bound)]));
  const measured = (selected) => {
    budget.counted--;
    const size = extent(root, selected);
    return withinExtent(size) ? model.measure(selected, size) : Infinity;
  };
  function search(i, selected) {
    if (spent()) return null;
    if (measured({ ...bottom, ...selected }) > target) return null;
    if (measured({ ...top, ...selected }) < target) return null;
    const { path, min } = paths[i];
    const high = reach(paths[i]);
    if (i < paths.length - 1) {
      for (let value = min; value <= high; value++) {
        if (measured({ ...bottom, ...selected, [path]: value }) > target) break;
        const found = search(i + 1, { ...selected, [path]: value });
        if (found || spent()) return found;
      }
      return null;
    }
    let [low, up] = [min, high];
    while (low < up) {
      const mid = Math.floor((low + up) / 2);
      if (measured({ ...selected, [path]: mid }) >= target) up = mid;
      else low = mid + 1;
    }
    for (let value = low; value <= high && !spent(); value++) {
      const vector = { ...selected, [path]: value };
      if (measured(vector) !== target) break;
      budget.projected--;
      const contract = variant.project(vector);
      if (contract && !openLength(contract) && knownLines(contract) === lines) return contract;
    }
    return null;
  }
  const contract = search(0, {});
  if (contract) return { outcome: 'found', contract, ...work() };
  return { outcome: spent() ? 'exhausted' : 'infeasible', ...work() };
}

let automaticForms;
async function automaticTable() {
  const forms = await formCatalog();
  automaticForms ??= forms.map(({ id }) => {
    const { patterns, variants } = describeForm(forms, id);
    return variants.map((variant) => variantSettings(forms, id, patterns[variant.index], variant));
  });
  return automaticForms;
}

export async function automaticFormCandidates({ lines, seed_from }, previous, deferred) {
  const table = await automaticTable();
  // The order is drawn from the sweep's first seed, so the same request
  // over the same window tries the same settings in the same order.
  const start = seed_from ?? 0;
  const next = seededInts(start);
  // Each form gets one place in the draw, however many variants or settings
  // it has.
  return shuffled(table, next).flatMap((variants) =>
    shuffledSettings(variants, lines, next, start, previous, deferred)
  );
}

function shuffledSettings(variants, lines, next, seed, previous, deferred) {
  return shuffled(variants, next).flatMap((variant) => {
    const fitted = lines == null || !variant.paths.length ? null : fitLength(variant, lines);
    const fits = fitsLines(lines);
    // Preserve every subsequent variant and multi-path shuffle in the shared stream.
    const prior = shuffled(
      [...variant.settings, ...(fitted?.contract ? [fitted.contract] : [])].filter(fits),
      next
    );
    if (variant.scalar) {
      previous?.push([variant.id, variant.variant, prior.map((contract) => contract.counts)]);
      return shuffled(variant.scalar.filter(fits), repeatInts(seed, variant.id, variant.variant));
    }
    if (variant.paths.length < 2) return prior;
    // MORE THAN ONE COUNT PATH: THE COUNTS ARE DRAWN BY THE SEED (owner's
    // ruling, 2026-12-14: anything not given is drawn by seed). ~~`prior`,
    // the SPREAD sample and the first vector the length search found~~ were
    // fixed settings standing in for a draw. `prior` is still shuffled
    // above, only so the shared stream is consumed as before and every other
    // form's draw is unchanged. The planner, which reads this table once and
    // draws by each plan's own seed, takes `prior` and draws the counts
    // itself (`countsDrawsAt`).
    if (deferred) {
      deferred.push([variant.id, variant.variant]);
      return prior;
    }
    const { contracts, drawn } = drawCounts(variant, seed, lines);
    for (const contract of contracts) countsDraws.set(contract, drawn);
    return contracts;
  });
}

function fitsLines(lines) {
  return (contract) => {
    if (lines == null) return true;
    const known = knownLines(contract);
    return openLength(contract) ? known <= lines : known === lines;
  };
}

// THE COUNT DRAW for a variant with more than one count path. A stream of
// its own, keyed on the seed, the form and the variant, so no other draw
// moves. Up to COUNT_DRAWS.kept ready settings are offered, in the order they
// were drawn; a sweep tries them in that order and a plan takes the first.
//   With no stated length: the paths in a drawn order, each taking a value
//   with equal odds from its min to the largest value that keeps the song
//   inside CREATION_LIMITS and projecting ready (the paths not yet drawn at
//   their mins), found by bisection. A vector that does not project ready
//   is drawn again, up to COUNT_DRAWS.projected draws.
//   With a stated length and a length model: every vector whose length is
//   the stated one is enumerated (up to LENGTH_FITS vectors and the counting
//   budget), shuffled by the stream and projected in that order, which is
//   equal odds over the ready ones. When there are more, a seeded random
//   search: the paths in a drawn order, each path's values in a drawn order.
//   With a stated length and no model: the draw with no length, keeping the
//   vectors that fit it.
// These are WORK BOUNDS, like LENGTH_SEARCH: they cap how long one
// draw may look, and nothing is drawn by them. They are not derived from the
// catalog. What was measured with them (2026-12-18): with no stated length
// every variant with more than one count path drew a ready setting at each
// of 40 seeds; with a stated length, the lengths each form is offered at
// lengths 2 to 150 over six seeds are main's, plus some (the length draw,
// then the draw inside the length, then the kept settings, in that order).
const COUNT_DRAWS = { projected: 24, kept: 4 };
const LENGTH_FITS = 256;
const countsDraws = new WeakMap();

function countInts(seed, id, variant) {
  return repeatInts(`counts:${seed}`, id, variant);
}

// A request's own bounds on lines and sections (`limits`, from its stated
// wants) narrow the creation limits for its draw; they never widen them.
function boundsOf(limits) {
  return {
    maxLines: Math.min(CREATION_LIMITS.maxLines, limits?.maxLines ?? Infinity),
    maxSections: Math.min(CREATION_LIMITS.maxSections, limits?.maxSections ?? Infinity),
  };
}

function boundsText(limits) {
  const said = [];
  if (limits?.maxLines != null) said.push(`at most ${limits.maxLines} lines`);
  if (limits?.maxSections != null) said.push(`at most ${limits.maxSections} sections`);
  return said.length ? `, inside the request's bounds of ${said.join(' and ')}` : '';
}

function drawCounts(variant, seed, lines, limits = null) {
  const next = countInts(seed, variant.id, variant.variant);
  if (lines == null) return drawFree(variant, seed, null, limits, next);
  // With a stated length, a setting FITS it when its known lines equal it,
  // or, when it leaves a section's length open, when its known lines are at
  // or under it (`fitsLines`, main's rule). Three steps, each only when the
  // one before it offered nothing:
  //   1. the drawn vectors that fit the stated length (with a length model);
  //   2. the draw with no length, inside the stated length, keeping the
  //      settings that fit it;
  //   3. not a draw of the counts: the settings the length filter took
  //      before counts were drawn (the kept sample and the first vector the
  //      length search finds), only their order drawn. Only a length neither
  //      draw reached comes here, so a stated length served before is never
  //      lost; the record says `outcome: 'kept'`.
  variant.model ??= lengthModel(variant) ?? false;
  if (variant.model) {
    const found = drawLength(variant, lines, next, seed, limits);
    if (found.contracts.length) return found;
  }
  const inside = {
    maxSections: limits?.maxSections ?? null,
    maxLines: Math.min(lines, limits?.maxLines ?? Infinity),
  };
  const free = drawFree(variant, seed, lines, inside, next, limits);
  if (free.contracts.length) return free;
  return drawKept(variant, seed, lines, limits, next);
}

function drawKept(variant, seed, lines, limits, next) {
  const fits = fitsLines(lines);
  const { maxLines, maxSections } = boundsOf(limits);
  const fitted = variant.paths.length ? fitLength(variant, lines) : null;
  const seen = new Set();
  const contracts = shuffled(
    [...variant.settings, ...(fitted?.contract ? [fitted.contract] : [])].filter(
      (contract) =>
        fits(contract) &&
        contract.sections.length <= maxSections &&
        knownLines(contract) <= maxLines
    ),
    next
  )
    .filter((contract) => {
      const key = JSON.stringify(contract.counts);
      return !seen.has(key) && seen.add(key);
    })
    .slice(0, COUNT_DRAWS.kept);
  return {
    contracts,
    drawn: {
      rule:
        `no drawn vector was ready at ${lines} lines, so the settings the length filter ` +
        'kept for it, in a drawn order' +
        boundsText(limits),
      seed,
      lines,
      outcome: contracts.length ? 'kept' : 'none',
    },
  };
}

function drawFree(variant, seed, lines, limits, next, said = limits) {
  const fits = fitsLines(lines);
  const { maxLines, maxSections } = boundsOf(limits);
  const within = (size) => size.lines <= maxLines && size.sections <= maxSections;
  const kept = (contract) =>
    contract.sections.length <= maxSections && knownLines(contract) <= maxLines;
  const { root, paths } = variant;
  const seen = new Set();
  const contracts = [];
  let projected = 0;
  while (projected < COUNT_DRAWS.projected && contracts.length < COUNT_DRAWS.kept) {
    const selected = Object.fromEntries(paths.map(({ path, min }) => [path, min]));
    for (const bound of shuffled(paths, next)) {
      const { path, min } = bound;
      // The ceiling is the largest value inside the creation limits. A form
      // whose lines are counted by its own units (voices, printed steps)
      // shows no lines on the pattern, so there the ceiling is the largest
      // value that still projects ready.
      const inside = (value) => {
        const counts = { ...selected, [path]: value };
        const size = extent(root, counts);
        if (!within(size)) return false;
        return size.lines > 0 || Boolean(variant.project(counts));
      };
      let [low, cap] = [min, reach(bound)];
      if (!inside(low)) break;
      while (low < cap) {
        const mid = Math.ceil((low + cap) / 2);
        if (inside(mid)) low = mid;
        else cap = mid - 1;
      }
      selected[path] = min + next(low - min + 1);
    }
    projected++;
    const key = JSON.stringify(selected);
    if (seen.has(key)) continue;
    seen.add(key);
    const contract = variant.project(selected);
    if (contract && fits(contract) && kept(contract)) contracts.push(contract);
  }
  return {
    contracts,
    drawn: {
      rule:
        'each count path, in a drawn order, takes a value with equal odds from its min to the ' +
        'largest that keeps the song ready inside the creation limits' +
        boundsText(said) +
        '; a vector that is not ready is drawn again' +
        (lines == null ? '' : `, keeping those of ${lines} lines`),
      seed,
      projected,
    },
  };
}

function drawLength(variant, lines, next, seed, limits = null) {
  const { model, root, paths } = variant;
  const { maxSections } = boundsOf(limits);
  const drawn = (rule, extra) => ({ rule: rule + boundsText(limits), seed, lines, ...extra });
  const none = (outcome) => ({ contracts: [], drawn: drawn('no vector drawn', { outcome }) });
  if (((lines - model.k0) * model.dr) % model.dk) return none('infeasible');
  const target = model.r0 + ((lines - model.k0) * model.dr) / model.dk;
  let budget = { ...LENGTH_SEARCH };
  const bottom = Object.fromEntries(paths.map(({ path, min }) => [path, min]));
  const top = Object.fromEntries(paths.map((bound) => [bound.path, reach(bound)]));
  const measured = (selected) => {
    budget.counted--;
    const size = extent(root, selected);
    return withinExtent(size) ? model.measure(selected, size) : Infinity;
  };
  const ready = (vector) => {
    budget.projected--;
    const contract = variant.project(vector);
    return contract && fitsLines(lines)(contract) && contract.sections.length <= maxSections
      ? contract
      : null;
  };
  // The values of one path at which the measure meets the target.
  const atTarget = (selected, bound) => {
    const { path, min } = bound;
    const high = reach(bound);
    let [low, up] = [min, high];
    while (low < up) {
      const mid = Math.floor((low + up) / 2);
      if (measured({ ...selected, [path]: mid }) >= target) up = mid;
      else low = mid + 1;
    }
    const values = [];
    for (let value = low; value <= high && budget.counted > 0; value++) {
      if (measured({ ...selected, [path]: value }) !== target) break;
      values.push(value);
    }
    return values;
  };
  const inRange = (selected) =>
    measured({ ...bottom, ...selected }) <= target && measured({ ...top, ...selected }) >= target;
  // 1. Enumerate.
  const fitting = [];
  let whole = true;
  function enumerate(i, selected) {
    if (!whole) return;
    if (budget.counted <= 0) return void (whole = false);
    if (!inRange(selected)) return;
    const { path, min } = paths[i];
    if (i < paths.length - 1) {
      for (let value = min; value <= reach(paths[i]) && whole; value++) {
        if (measured({ ...bottom, ...selected, [path]: value }) > target) break;
        enumerate(i + 1, { ...selected, [path]: value });
      }
      return;
    }
    for (const value of atTarget(selected, paths[i])) {
      if (fitting.length >= LENGTH_FITS) return void (whole = false);
      fitting.push({ ...selected, [path]: value });
    }
    if (budget.counted <= 0) whole = false;
  }
  enumerate(0, {});
  if (whole) {
    // 2. Draw among them.
    const contracts = [];
    for (const vector of shuffled(fitting, next)) {
      if (budget.projected <= 0 || contracts.length >= COUNT_DRAWS.kept) break;
      const contract = ready(vector);
      if (contract) contracts.push(contract);
    }
    return {
      contracts,
      drawn: drawn(
        'equal odds over the count vectors whose length is the stated one, enumerated whole',
        { vectors: fitting.length, cap: LENGTH_FITS }
      ),
    };
  }
  // 3. A seeded random search, with a budget of its own.
  budget = { ...LENGTH_SEARCH };
  const spent = () => budget.counted <= 0 || budget.projected <= 0;
  const order = shuffled(paths, next);
  function search(i, selected) {
    if (spent()) return null;
    if (!inRange(selected)) return null;
    const bound = order[i];
    if (i < order.length - 1) {
      // Only the values that keep the target between the lowest and the
      // highest vectors below them: both ends by bisection, since the
      // measure only grows with a count.
      const { path, min } = bound;
      const at = (base, value) => measured({ ...base, ...selected, [path]: value });
      let [lo, hi] = [min, reach(bound)];
      for (let up = hi; lo < up; ) {
        const mid = Math.floor((lo + up) / 2);
        if (at(top, mid) >= target) up = mid;
        else lo = mid + 1;
      }
      for (let low = lo; low < hi; ) {
        const mid = Math.ceil((low + hi) / 2);
        if (at(bottom, mid) <= target) low = mid;
        else hi = mid - 1;
      }
      const values = [];
      for (let value = lo; value <= hi; value++) values.push(value);
      for (const value of shuffled(values, next)) {
        const found = search(i + 1, { ...selected, [bound.path]: value });
        if (found || spent()) return found;
      }
      return null;
    }
    for (const value of shuffled(atTarget(selected, bound), next)) {
      if (spent()) return null;
      const contract = ready({ ...selected, [bound.path]: value });
      if (contract) return contract;
    }
    return null;
  }
  const contract = search(0, {});
  return {
    contracts: contract ? [contract] : [],
    drawn: drawn(
      `a seeded random search over path order and values (more than ${LENGTH_FITS} count vectors ` +
        'fit, or the enumeration budget ran out)',
      { cap: LENGTH_FITS }
    ),
  };
}

// The count draw that produced the selected setting, read off the candidate
// itself: the sweep reports it beside the selection.
export function countsDrawOf(candidates, selection) {
  if (!selection) return null;
  const contract = candidates.find(
    (candidate) =>
      countsDraws.has(candidate) &&
      candidate.id === selection.id &&
      candidate.variant === selection.variant &&
      JSON.stringify(candidate.counts) === JSON.stringify(selection.counts)
  );
  return contract ? { counts: contract.counts, drawn: true, ...countsDraws.get(contract) } : null;
}

// THE PLANNER'S OWN COUNT DRAW. A plan that names no shape reads the table
// once (`quality/catalog_order.py`) and draws a setting's counts by ITS OWN
// seed, as the sweep draws them by its window's first seed. `variants` is
// [[id, variant], ...]; each answer is { contracts, drawn }: the ready
// settings in the order they were drawn (the planner takes the first that
// plans), empty when no vector was drawn at this seed. `limits`, when given,
// holds the request's own { maxLines, maxSections }.
export async function countsDrawsAt({ lines, seed, variants, limits }) {
  const table = (await automaticTable()).flat();
  return variants.map(([id, index]) => {
    const variant = table.find((v) => v.id === id && v.variant === index);
    if (!variant || variant.paths.length < 2) return { drawn: { outcome: 'not drawn' } };
    const { contracts, drawn } = drawCounts(variant, seed, lines ?? null, limits ?? null);
    return { contracts, drawn };
  });
}

// Only incomplete named sweeps come here. Pin supplied paths before searching,
// including counts outside the automatic sample. Realization validates occurrence
// overrides and every candidate still has to pass the native sweep.
export async function namedFormCandidates(args, counts) {
  const forms = await formCatalog();
  const id = args.catalog_form;
  const { patterns, variants } = describeForm(forms, id);
  const named = { counts, reasons: new Set() };
  const choices = variants
    .filter(({ index }) => args.catalog_variant === undefined || index === args.catalog_variant)
    .map(({ index, counts: paths }) => {
      const pinned = paths.map((bound) => {
        const value = counts[bound.path];
        return value === undefined ? bound : { ...bound, min: value, max: value };
      });
      return variantSettings(forms, id, patterns[index], { index, counts: pinned }, named);
    });
  const candidates = shuffledSettings(
    choices,
    args.lines,
    seededInts(args.seed_from),
    args.seed_from
  );
  if (!candidates.length) {
    const why = choices.some((v) => (v.scalar ?? v.settings).length)
      ? `no matching setting was found for lines=${args.lines}`
      : [...named.reasons].join(', ') || 'no setting within creation limits';
    throw new RangeError(`catalog_form ${id}: ${why}`);
  }
  return candidates;
}

// For tests: each variant with count paths, in catalog order, with its
// length-search outcome and the work it took.
export const _formInternals = {
  lengthSearch: async (lines) =>
    (await automaticTable())
      .flat()
      .filter((variant) => variant.paths.length)
      .map((variant) => {
        if (variant.scalar) {
          const fixed = variant.scalar.filter((c) => !openLength(c));
          const outcome = !fixed.length
            ? 'open'
            : fixed.some((c) => knownLines(c) === lines)
              ? 'kept'
              : 'infeasible';
          return { id: variant.id, variant: variant.variant, outcome, projected: 0, counted: 0 };
        }
        const { contract: _found, ...outcome } = fitLength(variant, lines);
        return { id: variant.id, variant: variant.variant, ...outcome };
      }),
  budget: { ...LENGTH_SEARCH },
  countDraws: { ...COUNT_DRAWS },
};

export function catalogReadingFlag(plan) {
  if (plan?.status !== 'ready') return null;
  if (paragraphCount(plan)) return '--form-reading=paragraphs';
  if (printedSteps(plan)) return '--form-reading=printing';
  if (plan.id === 'alliterative-verse') return '--form-reading=alliteration';
  if (plan.id === 'rondo') return '--form-reading=rondo';
  function needsRimes(node) {
    return (node.unit === 'syllable' && node.rhyme !== undefined) || node.children.some(needsRimes);
  }
  return plan.tree.some(needsRimes) ? '--form-reading' : '--form-reading=lines';
}

export async function prepareFormReview(args) {
  if (args.catalog_form === undefined) {
    if (args.catalog_variant !== undefined || args.catalog_counts !== undefined)
      throw new RangeError('catalog_variant and catalog_counts require catalog_form');
    return null;
  }
  const options = { variant: args.catalog_variant, counts: suppliedCounts(args) };
  return { options, plan: realizeForm(await formCatalog(), args.catalog_form, options) };
}

const duplicateCount = (path) => 'Duplicate count at ' + path;
function suppliedCounts(args) {
  const counts = Object.create(null);
  for (const entry of args.catalog_counts ?? []) {
    if (Object.hasOwn(counts, entry.path)) throw new RangeError(duplicateCount(entry.path));
    counts[entry.path] = entry.count;
  }
  return counts;
}

export async function catalogCorrection(args, reason) {
  const { catalog_form: id, catalog_variant: selected, catalog_counts: entries = [] } = args;
  const refused = [];
  const indices = new Map();
  for (const [index, { path }] of entries.entries()) {
    if (!indices.has(path)) indices.set(path, []);
    indices.get(path).push(index);
  }
  for (const [key, positions] of indices)
    if (positions.length > 1)
      for (const index of positions)
        refused.push({ path: `catalog_counts[${index}].path`, reason: duplicateCount(key) });
  if (id === undefined) {
    for (const path of ['catalog_form', 'catalog_variant', 'catalog_counts'])
      if (path === 'catalog_form' || args[path] !== undefined) refused.push({ path, reason });
    return { refused };
  }
  const forms = await formCatalog();
  let variants;
  try {
    ({ variants } = describeForm(forms, id));
  } catch (error) {
    if (forms.some((f) => f.id === id)) throw error;
    return {
      refused: [...refused, { path: 'catalog_form', reason: error.message }],
      alternatives: { catalog_form: forms.map((f) => f.id) },
    };
  }
  if (!variants.length) return refused.length ? { refused } : undefined;
  const choices = variants.filter((v) => selected === undefined || v.index === selected);
  if (!choices.length) {
    try {
      realizeForm(forms, id, { variant: selected });
    } catch (error) {
      return {
        refused: [...refused, { path: 'catalog_variant', reason: error.message }],
        alternatives: { catalog_variant: variants.map((v) => v.index) },
      };
    }
    return;
  }
  const catalog_counts = choices.map(({ index: variant, counts }) => ({ variant, counts }));
  // Only refusals of the original counts on every applicable variant count.
  // A sampled completion can fail even when a sibling setting is live.
  if (!refused.length) {
    if (!entries.length) return;
    const counts = suppliedCounts(args);
    for (const { variant } of catalog_counts) {
      try {
        realizeForm(forms, id, { variant, counts });
        return;
      } catch (error) {
        if (!error.cause?.refused?.length) return;
        for (const { key, field, reason } of error.cause.refused) {
          const [index] = indices.get(key);
          refused.push({ path: `catalog_counts[${index}].${field}`, reason, variant });
        }
      }
    }
  }
  return { refused, alternatives: { catalog_counts } };
}

export async function catalogDigest() {
  return createHash('sha256')
    .update(JSON.stringify(await formCatalog()))
    .digest('hex');
}

// Source positions survive selection, projection and refusal. A missing count
// is a live draw, even when the bounded sweep has no matching sample.
export async function catalogPopulation(args) {
  const forms = await formCatalog();
  const settings = [];
  const counts = suppliedCounts(args);
  const named = args.catalog_form !== undefined;
  if (args.form === undefined) {
    for (const [row, { id }] of forms.entries()) {
      if (named && id !== args.catalog_form) continue;
      const { variants } = describeForm(forms, id);
      if (!variants.length && args.catalog_variant === undefined)
        settings.push({ row, variant: null, status: 'deferred' });
      for (const { index: variant } of variants) {
        if (args.catalog_variant !== undefined && variant !== args.catalog_variant) continue;
        const at = { row, variant };
        let plan;
        try {
          plan = realizeForm(forms, id, { variant, counts });
        } catch (error) {
          if (error instanceof RangeError)
            settings.push({ ...at, status: 'limited', reason: error.message });
          else if (error instanceof TypeError && args.catalog_counts?.length)
            settings.push({ ...at, status: 'invalid', reason: error.message });
          else throw error;
          continue;
        }
        const { status, needs, reasons, contract } = projectSongFormCreation(plan, counts);
        if (status === 'needs-input') settings.push({ ...at, status: 'unresolved', needs });
        else if (!contract) settings.push({ ...at, status, reasons });
        else if (!named && contract.sections.some((s) => s.textualFunction))
          settings.push({ ...at, status: 'ineligible' });
        else settings.push({ ...at, status: 'fixed', contract });
      }
    }
  }
  return { digest: await catalogDigest(), settings };
}

// The source reader retains the complete printed header. The page places its
// line and rhythm declarations after a spaced em dash. Keep an exact catalog
// role ahead of stripping an occurrence number or folding a compound spelling.
function sectionObservations(sections, plan) {
  if (!sections?.length || !sections.every((section) => section.classified === true)) return;
  const roles = new Set(plan.sections.map((section) => section.role).filter(Boolean));
  if (plan.id === 'alliterative-verse') return '--form-reading=alliteration';
  if (plan.id === 'rondo') for (const role of [...roles]) roles.add(role.slice('part-'.length));
  const triads = pindaricTriads(plan);
  if (triads) {
    for (const triad of triads) {
      for (const stanza of triad.children) roles.add(stanza.role);
    }
  }
  // A printed grade stamp and the editor's setup rows carry no section role.
  // Preserve following sung rows in their preceding declared section.
  const marked = [];
  for (const section of sections) {
    if (/^(?:FINISHED|GRADED)\b|^SETUP\s+—\s+/i.test(section.name)) {
      if (section.lines && !marked.length) return;
      if (marked.length) marked.at(-1).lines += section.lines;
    } else {
      marked.push({ ...section });
    }
  }
  if (!marked.length) return;
  let nextLine = 0;
  return marked.map((section) => {
    const [name] = section.name.trim().split(/\s+—\s+/);
    const role = name.toLowerCase().replace(/[\s_]+/g, '-');
    const unnumbered = role.replace(/-?\d+$/, '');
    const candidates = [role, unnumbered];
    for (const value of [...candidates]) {
      if (/^(?:pre|post)-chorus$/.test(value)) candidates.push(value.replace('-', ''));
    }
    const observed = { role: candidates.find((value) => roles.has(value)) ?? role };
    if (plan.coverage.lines === 'complete' || triads || plan.id === 'rondo') {
      observed.lineSpan = [nextLine, nextLine + section.lines];
      nextLine += section.lines;
    }
    return observed;
  });
}

export function reviewRecoveredForm({ options, plan }, record) {
  const result = {
    id: plan.id,
    scope: plan.scope,
    status: plan.status,
    variant: plan.variant,
    needs: plan.needs,
  };
  if (plan.status !== 'ready') return { ...result, verdict: 'unknown' };
  const observations = record.lines.map((text, i) => ({
    text,
    sungWords: null,
    ...record.form_reading?.[i],
    ...(record.printed_lines && { printedText: record.printed_lines[i] }),
    ...(record.paragraph_starts && { paragraphStart: record.paragraph_starts[i] }),
  }));
  const sections = sectionObservations(record.sections, plan);
  // A printed header can locate a neutral stanza even though it has no song
  // function. Leave absent or incomplete markings unassigned.
  const root = plan.tree[0];
  const markedSequence =
    plan.tree.length === 1 &&
    (['verse-sequence', 'stanza-group'].includes(root.unit)
      ? sections?.length === root.children.length
      : openCoupletEnding(plan) && sections?.length === 2) &&
    sections.every(({ lineSpan }) => lineSpan && lineSpan[1] > lineSpan[0]) &&
    sections.at(-1).lineSpan[1] === observations.length &&
    projectSongFormCreation(plan, options.counts).arrangement?.divisions.length === sections.length;
  const check =
    markedSequence || plan.id === 'alliterative-verse' ? gradeObservations : checkReaderForm;
  const measurement = check(catalog, plan.id, {
    ...options,
    lines: observations,
    sections,
  });
  if (usesFunctionReadings(plan.id)) {
    // A printed section header can locate a function; it cannot attest its meaning.
    measurement.checks.push({
      kind: 'declared-textual-function',
      basis: 'no attributed reading',
      outcome: 'unknown',
    });
    if (measurement.verdict === 'pass') measurement.verdict = 'unknown';
  }
  return {
    ...result,
    verdict: measurement.verdict,
    checks: measurement.checks,
    ...(plan.id === 'rondo' && { lyricalReturns: record.rondo_text_returns ?? [] }),
    ...(paragraphCount(plan) && {
      scope: 'setting',
      catalogScope: plan.scope,
      basis: 'printed unwrapped, blank-separated paragraphs with sentence-final punctuation',
    }),
    coverage: plan.coverage,
    mandate: formMandate(plan),
    ...(printedSteps(plan) && {
      printedRowCount: printedSteps(plan).reduce((n, count) => n + count, 0),
    }),
    meter_basis:
      'coordinates shared by all listed readings of each fully aligned word; function-word demotion applied, primary and secondary stress merged; unread or guessed measurements withheld',
  };
}
