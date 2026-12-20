// The chain holds only keys admitted by the actual sweep schema. The window
// limit belongs to the sweep policy; transport retries never spend a window.
export function sweepChainLimit(keys, windowLimit) {
  // Thirteen releasable fields plus the empty link, times three normal
  // windows per link today. Width one uses only one. Ending call is separate.
  return (keys.filter((key) => key !== 'form').length + 1) * windowLimit;
}

export function startSuppliedSweep(args, keys, draw) {
  const kept = keys.filter((key) => key !== 'form' && Object.hasOwn(args, key));
  if (!kept.length) return null;
  const order = [...kept];
  // One episode draw, expanded deterministically. The order is kept in the
  // journal and is never reconstructed from a retry's arguments.
  let bit = (draw + 1) >>> 0 || 1;
  for (let i = order.length - 1; i > 0; i--) {
    bit ^= bit << 13;
    bit ^= bit >>> 17;
    bit ^= bit << 5;
    const j = (bit >>> 0) % (i + 1);
    [order[i], order[j]] = [order[j], order[i]];
  }
  return {
    version: 1,
    original: structuredClone(args),
    order,
    kept,
    released: [],
    resetCoordinates: [],
    window: 0,
    completed: 0,
  };
}

export function suppliedSweepArgs(chain) {
  return Object.fromEntries(chain.kept.map((key) => [key, chain.original[key]]));
}

export function creditSuppliedWindow(chain) {
  return { ...chain, window: chain.window + 1, completed: chain.completed + 1 };
}

export function releaseSuppliedUnit(chain, refused = null) {
  const unit = chain.order.find(
    (key) => chain.kept.includes(key) && (refused === null || refused.includes(key))
  );
  if (!unit) return null;
  const removed = chain.kept.filter(
    (key) =>
      key === unit ||
      (unit === 'catalog_form' && ['catalog_variant', 'catalog_counts'].includes(key))
  );
  return {
    ...chain,
    kept: chain.kept.filter((key) => !removed.includes(key)),
    released: [...chain.released, ...removed],
    resetCoordinates: removed.filter((key) => key === 'seed_from' || key === 'count'),
    window: 0,
  };
}

// Apply only on admission of the exact chained successor, after replay and
// stale-call checks. The admitted worker draw is then held by the usual
// operation intent; resuming that operation must not apply this again.
export function applySuppliedCoordinateRelease(session, chain) {
  if (chain.resetCoordinates.includes('seed_from')) {
    delete session.drawn_sweep_start;
    session.sweep_start_origin = 'drawn';
  }
  if (chain.resetCoordinates.includes('count')) delete session.given_sweep_count;
  return { ...chain, resetCoordinates: [] };
}

export function suppliedSweepDisclosure(chain) {
  return {
    kept_fields: [...chain.kept],
    released_fields: [...chain.released],
    completed_windows: chain.completed,
  };
}

// Keep the pre-release journal for a caller following the exact native next
// start, without changing or replaying the native call.
export function stepSuppliedWindow(chain, next, perLink, limit) {
  const { route: _previous, ...saved } = chain;
  const credited = creditSuppliedWindow(saved);
  if (credited.completed >= limit)
    return {
      chain: credited,
      kind: 'limit',
      call: { tool: 'begin_lyrics', args: { phase: 'create' } },
    };
  if (credited.window < perLink)
    return {
      chain: credited,
      kind: 'window',
      call: { tool: 'lyric_sweep', args: { ...suppliedSweepArgs(credited), seed_from: next } },
    };
  const released = releaseSuppliedUnit(credited);
  return {
    chain: released,
    kind: 'released',
    beforeRelease: credited,
    call: { tool: 'lyric_sweep', args: suppliedSweepArgs(released) },
  };
}
