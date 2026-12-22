// Only scoped connector song retention uses active time. Public receipt
// timestamps, request deadlines, and every unscoped TTL remain wall time.
import fs from 'node:fs';
import path from 'node:path';
import { SONG_IDLE_MS } from './song_scope.js';
import { randomUUID } from 'node:crypto';
import { performance } from 'node:perf_hooks';

const GENERATION = /^[a-f0-9-]{36}$/;
export const validIdleStamp = (stamp) =>
  !!stamp &&
  typeof stamp.generation === 'string' &&
  GENERATION.test(stamp.generation) &&
  Number.isSafeInteger(stamp.active) &&
  stamp.active >= 0;

export class SongIdleClock {
  constructor({
    file,
    write,
    wall = Date.now,
    monotonic = () => performance.now(),
    draw = randomUUID,
  }) {
    this.file = file;
    this.write = write;
    this.wall = wall;
    this.monotonic = monotonic;
    this.since = null;
    this.pair = null;
    this.scopes = new Map();
    this.aliases = new Map();
    this.connectorScopes = this.newConnectorTracking();
    this.aliasOf = null;
    try {
      const info = fs.lstatSync(file);
      if (!info.isFile() || info.mode & 0o077 || info.size > 512)
        throw new Error('Invalid idle clock file');
      const value = JSON.parse(fs.readFileSync(file, 'utf8'));
      if (validIdleStamp(value) && Number.isSafeInteger(value.wall) && value.wall >= 0)
        this.pair = value;
    } catch {
      // A lost pair never grants permission to age out a retained song at boot.
    }
    this.active = this.pair?.active ?? 0;
    this.generation = this.pair?.generation ?? draw();
  }

  get running() {
    return this.since !== null;
  }

  now() {
    return (
      this.active + (this.running ? Math.max(0, Math.floor(this.monotonic() - this.since)) : 0)
    );
  }

  pause() {
    this.active = this.pair?.active ?? 0;
    this.since = null;
  }

  // Called only after the session store opened healthy. Without a prior pair,
  // no active allowance starts until the new baseline is durably written.
  start(write = this.write) {
    this.write = write;
    if (!this.running) this.save();
    if (!this.running) this.since = this.monotonic();
  }

  save() {
    const pair = { wall: this.wall(), active: this.now(), generation: this.generation };
    try {
      this.write(this.file, JSON.stringify(pair));
    } catch (error) {
      this.pause();
      throw error;
    }
    this.pair = pair;
  }

  // The caller holds the connector lane closed throughout this write.
  async stageResume(write) {
    if (this.running) throw new Error('Idle clock must be frozen during storage recovery');
    const pair = { wall: this.wall(), active: this.active, generation: this.generation };
    await write(this.file, JSON.stringify(pair));
    return pair;
  }

  commitResume(pair, write = this.write) {
    this.pair = pair;
    this.active = pair.active;
    this.write = write;
    this.since = this.monotonic();
  }

  stamp() {
    return this.pair ? { generation: this.generation, active: this.now() } : undefined;
  }

  newConnectorTracking() {
    return { scopes: new Map(), aliases: new Map() };
  }

  track(scope, stamp, wall, target = this) {
    const old = target.scopes.get(scope);
    if (old && this.age(old.stamp, old.wall) <= this.age(stamp, wall)) return;
    const alias = this.aliasOf?.(scope);
    target.scopes.set(scope, { stamp, wall, alias });
    if (alias) target.aliases.set(alias, scope);
  }

  bindAlias(aliasOf) {
    this.aliasOf = aliasOf;
    for (const target of [this, this.connectorScopes]) {
      target.aliases.clear();
      for (const [scope, record] of target.scopes) {
        record.alias = aliasOf(scope);
        if (record.alias) target.aliases.set(record.alias, scope);
      }
    }
  }

  forget(scope) {
    for (const target of [this, this.connectorScopes]) {
      const alias = target.scopes.get(scope)?.alias;
      if (alias) target.aliases.delete(alias);
      target.scopes.delete(scope);
    }
  }

  expiredScopes() {
    const expired = [];
    const all = new Set([...this.scopes.keys(), ...this.connectorScopes.scopes.keys()]);
    for (const scope of all) if (this.knownAge(scope) >= SONG_IDLE_MS) expired.push(scope);
    return expired;
  }

  knownAge(scope, wall = this.wall()) {
    let age = Infinity;
    for (const target of [this, this.connectorScopes]) {
      const known = target.scopes.get(target.aliases.get(scope) ?? scope);
      if (known) age = Math.min(age, this.age(known.stamp, known.wall, wall));
    }
    return age;
  }

  scopeAge(scope, stamp, since, wall = this.wall()) {
    return Math.min(this.age(stamp, since, wall), this.knownAge(scope, wall));
  }

  age(stamp, since, wall = this.wall()) {
    const active = this.now();
    if (validIdleStamp(stamp)) {
      if (stamp.generation !== this.generation) return active;
      return Math.max(0, active - stamp.active);
    }
    return Math.min(Math.max(0, wall - since), active);
  }
}

// Both ledgers load at module initialization, before the server opens either
// JobStore. The clock is frozen at the last save until connector storage opens.
export const connectorSongIdleClock = process.env.LYRIC_RUNTIME_DIR
  ? new SongIdleClock({ file: path.join(process.env.LYRIC_RUNTIME_DIR, 'song-idle-clock.json') })
  : null;
