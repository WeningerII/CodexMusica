// Only a successful trusted workflow supplies this receipt. Bind its exact
// attempt and complete scope to the immutable candidate image before promotion.
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { isDeepStrictEqual } from 'node:util';

// DELIBERATELY A SECOND, INDEPENDENT COPY of scripts/production_qualification
// .py's table -- the deploy verifier re-derives what each component SHOULD have
// run rather than trusting the receipt's own word for it. Two implementations
// are the point; `quality/test_shard.py` §9 is what stops them drifting apart,
// because a drift here fails at DEPLOY time, after a four-hour qualification.
export const MUTATION_SHARDS = 16;
export const COMPONENTS = Object.freeze([
  ...Array.from({ length: MUTATION_SHARDS }, (_, i) => `mutation-${i + 1}`),
]);
export function expectedCommand(component) {
  return fullCommand(component);
}
function fullCommand(component) {
  const shard = /^mutation-(\d+)$/.exec(component);
  if (shard && Number(shard[1]) >= 1 && Number(shard[1]) <= MUTATION_SHARDS)
    return [
      'quality/test_mutation.py',
      `--shard=${shard[1]}/${MUTATION_SHARDS}`,
      '--qualification',
    ];
  // ~~song, short and curves~~ -- the calibration components were deleted on
  // 2026-11-29 with the comparator pin; an unknown component has no command.
  throw new Error(`Unknown qualification component: ${component}`);
}
// What every matrix job must share (production_qualification.py's
// SHARED_IDENTITY): jobs on one runner label can land on different image
// releases, so each receipt's full inputs_sha256 and runtime are per runner and
// checked only against that receipt's identity_after.
export const SHARED_IDENTITY = Object.freeze(['commit', 'source_sha256', 'portable_inputs_sha256']);
const shared = (identity) =>
  JSON.stringify(SHARED_IDENTITY.map((key) => (identity ? identity[key] : undefined)));
const HEX64 = /^[a-f0-9]{64}$/;
function validExecution(receipt) {
  const { route, detectors } = receipt.execution || {};
  if (!Array.isArray(detectors)) return false;
  if (route === 'full') return detectors.length === 0;
  return (
    route === 'split' &&
    COMPONENTS.slice(6, 14).includes(receipt.component) &&
    detectors.length === 2 &&
    detectors[0]?.artifact_id !== detectors[1]?.artifact_id &&
    detectors[0]?.job_id !== detectors[1]?.job_id &&
    detectors.every(
      (item, i) =>
        item?.part === ['revise', 'other'][i] &&
        item.artifact_name ===
          `qualification-detectors-${receipt.component}-${item.part}-${receipt.run_attempt}` &&
        [item.artifact_id, item.job_id, item.runner_id].every(
          (id) => Number.isSafeInteger(id) && id > 0
        ) &&
        typeof item.runner_name === 'string' &&
        item.runner_name.length > 0 &&
        /^sha256:[a-f0-9]{64}$/.test(item.artifact_digest || '') &&
        HEX64.test(item.receipt_sha256 || '') &&
        HEX64.test(item.identity?.inputs_sha256 || '') &&
        item.identity?.runtime &&
        shared(item.identity) === shared(receipt.identity)
    )
  );
}
export function validateQualification(value, image, verified, repository, provenance, originals) {
  const evidence = verified?.qualification;
  const routed = value?.version === 3;
  const retry = value?.version === 2 || routed;
  // Provenance is re-derived from GitHub at deployment, not accepted merely
  // because the aggregate declares it. Legacy v1 stays exact-attempt only.
  if (
    retry &&
    (!Array.isArray(provenance) ||
      provenance.length !== COMPONENTS.length ||
      !Array.isArray(value.provenance) ||
      value.provenance.length !== COMPONENTS.length ||
      provenance.some(
        (p, i) =>
          p.component !== COMPONENTS[i] ||
          !Number.isSafeInteger(p.executed_attempt) ||
          p.executed_attempt < 1 ||
          p.executed_attempt > evidence?.run_attempt ||
          p.lookup_attempt !== evidence?.run_attempt ||
          !value.provenance[i] ||
          Object.keys(p).length !== Object.keys(value.provenance[i]).length ||
          Object.keys(p).some((k) => p[k] !== value.provenance[i][k])
      ))
  ) {
    throw new Error('Production requires independently verified comparison provenance.');
  }
  if (
    routed &&
    (!Array.isArray(originals) ||
      originals.length !== COMPONENTS.length ||
      !Array.isArray(value.receipts) ||
      originals.some(
        (r, i) =>
          r.component !== COMPONENTS[i] ||
          r.version !== 2 ||
          !validExecution(r) ||
          !isDeepStrictEqual(
            r,
            value.receipts.find((item) => item.component === r.component)
          )
      ))
  ) {
    throw new Error('Production requires the exact archive-verified execution receipts.');
  }
  if (
    !evidence ||
    (value?.version !== 1 && !retry) ||
    value.completed !== true ||
    value.scope !== 'complete-maintained-mutation-and-calibration-comparisons' ||
    value.repository !== repository ||
    value.run_id !== evidence.run_id ||
    value.run_attempt !== evidence.run_attempt ||
    !Number.isSafeInteger(evidence.run_id) ||
    evidence.run_id < 1 ||
    !Number.isSafeInteger(evidence.run_attempt) ||
    evidence.run_attempt < 1 ||
    value.identity?.commit !== verified.commit ||
    image?.commit !== verified.commit ||
    evidence.commit !== verified.commit ||
    !/^[a-f0-9]{40}$/.test(verified.commit || '') ||
    !/^[a-f0-9]{64}$/.test(value.identity?.source_sha256 || '') ||
    !HEX64.test(value.identity?.portable_inputs_sha256 || '') ||
    value.identity.source_sha256 !== image.repository_source_sha256 ||
    JSON.stringify(value.components) !== JSON.stringify(COMPONENTS) ||
    !Array.isArray(value.receipts) ||
    value.receipts.length !== COMPONENTS.length ||
    JSON.stringify(value.receipts.map((r) => r.component).sort()) !==
      JSON.stringify([...COMPONENTS].sort()) ||
    !Array.isArray(value.mutation_inventory) ||
    value.mutation_inventory.length < 1 ||
    new Set(value.mutation_inventory).size !== value.mutation_inventory.length ||
    value.receipts.some(
      (r) =>
        JSON.stringify(r.command) !== JSON.stringify(fullCommand(r.component)) ||
        JSON.stringify(r.inventory) !== JSON.stringify(value.mutation_inventory) ||
        r.status !== 'completed' ||
        r.exit_code !== 0 ||
        r.run_id !== evidence.run_id ||
        r.run_attempt !==
          (retry
            ? provenance.find((p) => p.component === r.component)?.executed_attempt
            : evidence.run_attempt) ||
        r.repository !== repository ||
        shared(r.identity) !== shared(value.identity) ||
        !HEX64.test(r.identity?.inputs_sha256 || '') ||
        JSON.stringify(r.identity_after) !== JSON.stringify(r.identity)
    )
  ) {
    throw new Error(
      'Production requires complete mutation evidence for this exact source and verified attempt.'
    );
  }
  return true;
}
if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try {
    const [receipt, manifest, evidence] = process.argv
      .slice(2)
      .map((p) => JSON.parse(readFileSync(p, 'utf8')));
    const repository = process.env.GITHUB_REPOSITORY;
    const { qualificationProvenance, githubReader, requireLegacyQualification } =
      await import('./qualification_provenance.mjs');
    const get = githubReader(repository);
    if (receipt.version !== 3)
      await requireLegacyQualification(
        get,
        evidence.qualification?.run_id,
        evidence.qualification?.run_attempt
      );
    let provenance, originals;
    if (receipt.version === 2 || receipt.version === 3) {
      provenance = await qualificationProvenance({
        get,
        repository,
        runId: evidence.qualification?.run_id,
        attempt: evidence.qualification?.run_attempt,
        sha: evidence.commit,
      });
    }
    if (receipt.version === 3) {
      const script = fileURLToPath(new URL('./qualification_retry.py', import.meta.url));
      originals = JSON.parse(
        execFileSync('python3', [script, '-', '--verify-aggregate', process.argv[2]], {
          input: JSON.stringify(provenance),
          encoding: 'utf8',
          timeout: 180_000,
          maxBuffer: 8 * 1024 * 1024,
        })
      );
    }
    validateQualification(receipt, manifest, evidence, repository, provenance, originals);
    console.log('Complete maintained comparisons match the verified image source.');
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
