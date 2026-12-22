import fs from 'node:fs';
import path from 'node:path';
import { randomBytes } from 'node:crypto';

const { O_CREAT, O_EXCL, O_WRONLY } = fs.constants;
const PROBE = '.sessions-recovery-probe';
const PROBE_BYTES = 'connector-session-store\n';

async function syncDirectory(directory, io) {
  const handle = await io.open(directory, 'r');
  try {
    await handle.sync();
  } finally {
    await handle.close();
  }
}

async function removePrivateFile(file, io) {
  try {
    const stat = await io.lstat(file);
    if (!stat.isFile() || stat.mode & 0o077 || stat.size > Buffer.byteLength(PROBE_BYTES))
      throw new Error('Invalid storage recovery scratch file');
    await io.unlink(file);
    return true;
  } catch (error) {
    if (error.code === 'ENOENT') return false;
    throw error;
  }
}

export async function atomicPrivateWriteAsync(
  file,
  data,
  io = fs.promises,
  temp = `${file}.${randomBytes(12).toString('hex')}.tmp`
) {
  const directory = path.dirname(file);
  let handle;
  let created = false;
  let failure;
  try {
    handle = await io.open(temp, O_CREAT | O_EXCL | O_WRONLY, 0o600);
    created = true;
    await handle.writeFile(data);
    await handle.sync();
    await handle.close();
    handle = undefined;
    await io.rename(temp, file);
    await syncDirectory(directory, io);
  } catch (error) {
    failure = error;
  } finally {
    try {
      await handle?.close();
    } catch (error) {
      failure ||= error;
    }
    if (created) {
      try {
        await io.unlink(temp);
      } catch (error) {
        if (error.code !== 'ENOENT') failure ||= error;
      }
    }
  }
  if (failure) throw failure;
}

export async function clearRecoveryScratch(sessionDirectory, io = fs.promises) {
  const directory = path.dirname(sessionDirectory);
  const probe = path.join(directory, PROBE);
  const partial = await removePrivateFile(`${probe}.tmp`, io);
  const finished = await removePrivateFile(probe, io);
  if (partial || finished) await syncDirectory(directory, io);
}

export async function probeSessionStorage(sessionDirectory, io = fs.promises) {
  const directory = path.dirname(sessionDirectory);
  const probe = path.join(directory, PROBE);
  await clearRecoveryScratch(sessionDirectory, io);
  await atomicPrivateWriteAsync(probe, PROBE_BYTES, io, `${probe}.tmp`);
  if ((await io.readFile(probe, 'utf8')) !== PROBE_BYTES)
    throw new Error('Storage recovery scratch bytes could not be verified');
  if (!(await removePrivateFile(probe, io)))
    throw new Error('Storage recovery scratch file went missing');
  await syncDirectory(directory, io);
}

// Only this connector maintenance owner can stage a reload. The serving
// store remains latched until the final synchronous clock/index publication.
export class SessionStorageRecovery {
  constructor({ sessions, directory, clock, clockWrite, drainMs, monotonic, io = fs.promises }) {
    this.sessions = sessions;
    this.directory = directory;
    this.clock = clock;
    this.clockWrite = clockWrite;
    this.drainMs = drainMs;
    this.monotonic = monotonic;
    this.io = io;
    this.owner = null;
    this.fence = null;
  }

  tick() {
    if (this.owner) return this.owner;
    const { sessions, clock } = this;
    if (!sessions.store.failure || !this.directory || !clock) return Promise.resolve(false);
    if (!this.fence) {
      clock.pause();
      sessions.storageGeneration++;
      this.fence = (sessions.store.latchedAt ?? this.monotonic()) + this.drainMs;
    }
    if (sessions.active.size && this.monotonic() < this.fence) return Promise.resolve(false);
    const owner = this.recover().finally(() => {
      if (this.owner === owner) this.owner = null;
    });
    this.owner = owner;
    return owner;
  }

  async recover() {
    const { sessions, directory, clock, io } = this;
    const store = sessions.store;
    await probeSessionStorage(directory, io);
    const staged = await store.stageReload(directory, io);
    const write = (file, text) => atomicPrivateWriteAsync(file, text, io);
    const blocked = await store.stagePendingRecovery(staged, (id, text) =>
      write(path.join(directory, `${id}.json`), text)
    );
    for (const file of staged.tempFiles) await io.unlink(file);
    if (staged.tempFiles.length) await syncDirectory(directory, io);
    const baseline = await clock.stageResume(write);
    // No awaits after the baseline until the new generation is exposed.
    store.records = staged.records;
    store.sizes = staged.sizes;
    store.bytes = staged.bytes;
    store.directory = directory;
    store.durable = true;
    sessions.uncertainAdmissions.clear();
    sessions.unlinkedAdmissionParents = blocked;
    sessions.active.clear();
    sessions.queued.clear();
    if (staged.songTracking) clock.connectorScopes = staged.songTracking;
    clock.commitResume(baseline, this.clockWrite);
    store.failure = null;
    store.latchedAt = undefined;
    this.fence = null;
    return true;
  }
}
