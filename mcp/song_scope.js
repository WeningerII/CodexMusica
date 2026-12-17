// song_scope.js — ONE SONG'S STORED DATA, AND ITS END (owner's ruling,
// 2026-12-14: "I want them deleted as quickly as possible. Immediately after
// they get to me with an exit 0").
//
// A lyric session carries a private random `song` tag (workflow_sessions.js).
// Its digest, the song scope, rides in the execution context of every
// operation the session runs. Everything a song keeps outside its own session
// receipts is filed under that scope, so nothing one song stored can reach
// another song, and all of it can be deleted at once:
//   - the brief ledger's entries (brief_ledger.js): a song's entries are
//     matched only by the same song;
//   - the run cache and the run ledger's entries (run_store.js);
//   - the Python worker's memos and their counters (quality/memo_scope.py):
//     each song gets its own, and the persistent field store is off.
// When the song's final result (exit 0, certified) is delivered, every one of
// these and every receipt of the session is deleted (WorkflowSessions.status).
// A song with no activity for SONG_IDLE_MS is deleted the same way, by each
// store's own idle limit.
import { createHash } from 'node:crypto';

export const SONG_IDLE_MS = 60 * 60 * 1000;

export const songScopeOf = (session) =>
  typeof session?.song === 'string' && session.song
    ? createHash('sha256')
        .update('song\0' + session.song)
        .digest('hex')
        .slice(0, 32)
    : null;

export const SONG_SCOPE = (v) => typeof v === 'string' && /^[0-9a-f]{32}$/.test(v);
