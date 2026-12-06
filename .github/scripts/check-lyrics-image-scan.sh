#!/usr/bin/env bash

set -euo pipefail
mkdir -p image-vuln-evidence
curl -fsSL --retry 2 -o "$RUNNER_TEMP/trivy.tgz" \
  "https://github.com/aquasecurity/trivy/releases/download/v${TRIVY_VERSION}/trivy_${TRIVY_VERSION}_Linux-64bit.tar.gz"
echo "${TRIVY_SHA256}  $RUNNER_TEMP/trivy.tgz" | sha256sum -c -
tar -xzf "$RUNNER_TEMP/trivy.tgz" -C "$RUNNER_TEMP" trivy
trivy="$RUNNER_TEMP/trivy"
"$trivy" image --scanners vuln --list-all-pkgs --image-src docker --exit-code 0 \
  --format json --output image-vuln-evidence/trivy-report.json "$IMAGE_ID"
"$trivy" version --format json > image-vuln-evidence/trivy-version.json
docker image inspect --format '{{.Os}}/{{.Architecture}}' "$IMAGE_ID" \
  > image-vuln-evidence/platform.txt
node - <<'NODE'
const fs = require('fs');
const dir = 'image-vuln-evidence';
const report = JSON.parse(fs.readFileSync(`${dir}/trivy-report.json`, 'utf8'));
const version = JSON.parse(fs.readFileSync(`${dir}/trivy-version.json`, 'utf8'));
const imageId = process.env.IMAGE_ID;
if (report.Metadata?.ImageID !== imageId)
  throw new Error(`report names ${report.Metadata?.ImageID}, not the tested image ${imageId}`);
if (!report.Metadata?.OS?.Family || !Array.isArray(report.Results) || !report.Results.length)
  throw new Error('report has no detected OS or no results: refusing to treat it as clean');
// Coverage, not just a non-empty report: an OS-only result must not
// pass for a full scan. Each expected inventory must be present, with
// the exact installed versions kept as evidence.
const pkgs = (pred) => report.Results.filter(pred).flatMap((r) => r.Packages || []);
const os = pkgs((r) => r.Class === 'os-pkgs');
const py = pkgs((r) => r.Type === 'python-pkg');
const appNode = pkgs((r) => r.Type === 'node-pkg').filter((p) =>
  /(^|\/)app\/mcp\/node_modules\//.test(p.FilePath || ''));
const find = (list, name) => list.filter((p) => p.Name === name).map((p) => p.Version);
const coverage = {
  // Debian packages by Trivy's ID (epoch and revision included) and PURL.
  debian_python3: os.filter((p) => /^python3(\.\d+)?(-minimal)?$/.test(p.Name))
    .map((p) => `${p.ID} ${p.Identifier?.PURL || ''}`.trim()),
  debian_tzdata: os.filter((p) => p.Name === 'tzdata').map((p) => `${p.ID} ${p.Identifier?.PURL || ''}`.trim()),
  python_nltk: find(py, 'nltk'),
  node_zod: find(appNode, 'zod'),
  node_mcp_sdk: find(appNode, '@modelcontextprotocol/sdk'),
  totals: { os: os.length, python: py.length, node_app: appNode.length },
};
const missing = Object.entries(coverage).filter(([k, v]) => k !== 'totals' && !v.length).map(([k]) => k);
fs.writeFileSync(`${dir}/coverage.json`, JSON.stringify({ ...coverage, missing }, null, 2) + '\n');
if (missing.length)
  throw new Error(`coverage incomplete, expected inventories absent: ${missing.join(', ')}`);
const counts = {};
for (const r of report.Results)
  for (const v of r.Vulnerabilities || []) {
    const key = `${v.Severity} ${v.FixedVersion ? 'fix available' : (v.Status || 'no fix')}`;
    counts[key] = (counts[key] || 0) + 1;
  }
const meta = {
  image_id: imageId,
  platform: fs.readFileSync(`${dir}/platform.txt`, 'utf8').trim(),
  os: `${report.Metadata.OS.Family} ${report.Metadata.OS.Name}`,
  scanner: `trivy ${version.Version}`,
  db_updated_at: version.VulnerabilityDB?.UpdatedAt,
  coverage,
  counts,
};
if (!meta.db_updated_at) throw new Error('scanner reported no vulnerability DB timestamp');
fs.writeFileSync(`${dir}/scan-meta.json`, JSON.stringify(meta, null, 2) + '\n');
const rows = Object.entries(counts).sort().map(([k, n]) => `| ${k} | ${n} |`).join('\n');
fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,
  `### Known vulnerabilities in the tested image (report-first)\n\n` +
  `${meta.image_id} · ${meta.platform} · ${meta.os} · ${meta.scanner} · DB ${meta.db_updated_at}\n\n` +
  `| severity / status | count |\n|---|---|\n${rows}\n`);
console.log(JSON.stringify(meta, null, 2));
// The gate, from the same report. Written before failing, so the
// uploaded evidence always names exactly what blocked.
const blockers = report.Results.flatMap((r) => (r.Vulnerabilities || [])
  .filter((v) => (v.Severity === 'HIGH' || v.Severity === 'CRITICAL') && v.FixedVersion)
  .map((v) => ({ id: v.VulnerabilityID, severity: v.Severity, package: v.PkgName,
                 package_id: v.PkgID || null, installed: v.InstalledVersion,
                 fixed: v.FixedVersion, path: v.PkgPath || null, target: r.Target })));
fs.writeFileSync(`${dir}/blockers.json`, JSON.stringify(blockers, null, 2) + '\n');
fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, blockers.length
  ? `\n**Gate: ${blockers.length} fixable HIGH/CRITICAL finding(s) block this image.**\n\n` +
    `| id | severity | package | installed | fixed |\n|---|---|---|---|---|\n` +
    blockers.map((b) => `| ${b.id} | ${b.severity} | ${b.package_id || b.package} | ${b.installed} | ${b.fixed} |`).join('\n') + '\n'
  : `\n**Gate: no fixable HIGH/CRITICAL finding.** Unfixed findings above remain open.\n`);
if (blockers.length)
  throw new Error(`${blockers.length} fixable HIGH/CRITICAL finding(s): ` +
    blockers.map((b) => `${b.id} ${b.package_id || b.package} -> ${b.fixed}`).join('; '));
NODE
