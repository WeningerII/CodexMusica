// Evidence dimension only. The authoritative completion fixture must still
// account for the whole JobStore record and measured transaction.
import { randomInt } from 'node:crypto';
import { automaticFormCandidates } from './lyric_form.js';
import { MAX_SWEEP_START } from './lyric_workflow.js';
import {
  B2_ENTRY_BYTES,
  SWEEP_EPISODE_MAX_WINDOWS,
  sweepEvidenceBounds,
} from './sweep_pass_primitives.js';

export async function sweepPassEvidenceSizing() {
  const seed = randomInt(MAX_SWEEP_START + 1);
  // B2 never admits a supplied lines field. automaticSweepArgs adds draw
  // coordinates but no lines value. For this omitted-lines population the
  // actual selector shuffles fixed arrays and does not fit/filter by length.
  const manifest = await automaticFormCandidates({ seed_from: seed });
  if (!Number.isSafeInteger(manifest.length) || manifest.length <= 0)
    throw new Error('The program catalog has no sweep settings.');
  // Windows are independently encoded by the production custody path.
  const bounds = sweepEvidenceBounds(manifest.length);
  return {
    seed,
    settings: manifest.length,
    entryBytes: B2_ENTRY_BYTES,
    windows: SWEEP_EPISODE_MAX_WINDOWS,
    ...bounds,
  };
}
