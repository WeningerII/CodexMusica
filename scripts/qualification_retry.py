#!/usr/bin/env python3
"""Download only API-selected comparison archives; verify their ZIP digests.

Receipts are copied byte for byte. A retry never relabels an old receipt as
new execution. The aggregate and deployment verifier retain both attempts.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request
import zipfile

from production_qualification import (
    DETECTOR_PARTS, SPLIT_COMPONENTS, execution_route, shared_identity, validate_provenance,
)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download(repository, artifact_id, token):
    # Authenticate to GitHub only. Never forward its token to the signed blob URL.
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repository}/actions/artifacts/{artifact_id}/zip",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    try:
        response = urllib.request.build_opener(NoRedirect).open(request, timeout=30)
    except urllib.error.HTTPError as error:
        if error.code != 302:
            raise
        url = error.headers.get("Location", "")
        if not url.startswith("https://"):
            raise ValueError("Artifact redirect is not HTTPS") from None
        response = urllib.request.urlopen(url, timeout=30)
    with response:
        data = response.read(100 * 1024 * 1024 + 1)
    if len(data) > 100 * 1024 * 1024:
        raise ValueError("Comparison archive exceeds bounded size")
    return data


def receipt_bytes(entry, archive, name=None):
    if "sha256:" + hashlib.sha256(archive).hexdigest() != entry["artifact_digest"]:
        raise ValueError("Comparison archive digest mismatch")
    name = name or entry["component"] + ".json"
    return member_bytes(archive, name)


def member_bytes(archive, name, limit=4 * 1024 * 1024):
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        matches = [i for i in z.infolist() if i.filename == name]
        if len(matches) != 1 or matches[0].file_size > limit:
            raise ValueError("Missing, duplicated or oversized comparison receipt")
        # Read the exact named member, never extract paths from an archive.
        return z.read(matches[0])


def download_detectors(component, out):
    receipts = detector_archives(
        component, os.environ["GITHUB_REPOSITORY"], int(os.environ["GITHUB_RUN_ID"]),
        int(os.environ["GITHUB_RUN_ATTEMPT"]), os.environ["GITHUB_SHA"],
        os.environ["GITHUB_REF_NAME"], os.environ["GITHUB_TOKEN"],
    )
    for entry, data in receipts:
        destination = Path(out) / entry["artifact_name"]
        destination.mkdir(parents=True, exist_ok=False)
        (destination / "detectors.json").write_bytes(data)
        print(f'{entry["artifact_name"]}: archive digest verified')
    (Path(out) / "verified.json").write_text(json.dumps([entry for entry, _ in receipts]))


def detector_archives(component, repository, run, attempt, sha, branch, token):
    if component not in SPLIT_COMPONENTS:
        raise ValueError("Unknown qualification detector component")
    if (re.fullmatch(r"[\w.-]+/[\w.-]+", repository) is None or not token
            or run < 1 or attempt < 1 or re.fullmatch(r"[0-9a-f]{40}", sha) is None):
        raise ValueError("Invalid qualification detector run identity")
    base = f"https://api.github.com/repos/{repository}/actions/runs/{run}"

    def read(suffix):
        request = urllib.request.Request(base + suffix, headers={
            "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        })
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    metadata = read(f"/attempts/{attempt}")
    head_repository = metadata.get("head_repository") or {}
    run_repository = metadata.get("repository") or {}
    if (metadata.get("id") != run or metadata.get("run_attempt") != attempt
            or metadata.get("head_sha") != sha
            or metadata.get("head_branch") != branch
            or head_repository.get("full_name") != repository
            or run_repository.get("full_name") != repository
            or not run_repository.get("id") or head_repository.get("id") != run_repository["id"]
            or metadata.get("event") not in ("workflow_dispatch", "schedule")):
        raise ValueError("Qualification detector run identity differs")
    def inventory(path, key):
        values = []
        for page in range(1, 21):
            query = "?per_page=100" if page == 1 else f"?per_page=100&page={page}"
            body = read(path + query)
            values.extend(body[key])
            if len(values) == body["total_count"]:
                return values
            if not body[key] or len(values) > body["total_count"]:
                break
        raise ValueError(f"Invalid or incomplete detector {key} inventory")

    jobs = inventory(f"/attempts/{attempt}/jobs", "jobs")
    artifacts = inventory("/artifacts", "artifacts")
    receipts = []
    for part in DETECTOR_PARTS:
        job_name = f"qualification-detectors-{component}-{part}"
        artifact_name = f"{job_name}-{attempt}"
        found = [job for job in jobs if job.get("name") == job_name]
        candidates = [artifact for artifact in artifacts
                      if artifact.get("name") == artifact_name]
        if (len(found) != 1 or found[0].get("run_id") != run or found[0].get("status") != "completed"
                or found[0].get("conclusion") != "success" or found[0].get("run_attempt") != attempt
                or len(candidates) != 1):
            raise ValueError(f"Missing successful current detector partition: {part}")
        job, artifact = found[0], candidates[0]
        provenance = artifact.get("workflow_run", {})
        artifact_id = artifact.get("id")
        if (artifact.get("expired") is not False or type(artifact_id) is not int
                or artifact_id < 1 or provenance.get("id") != run
                or provenance.get("head_sha") != sha or provenance.get("head_branch") != branch
                or provenance.get("repository_id") != run_repository["id"]
                or provenance.get("head_repository_id") != run_repository["id"]
                or type(job.get("id")) is not int or job["id"] < 1
                or not job.get("started_at") or not job.get("completed_at")
                or not job["started_at"] <= artifact.get("created_at", "") <= job["completed_at"]
                or not isinstance(job.get("runner_name"), str) or not job["runner_name"]
                or type(job.get("runner_id")) is not int or job["runner_id"] < 1):
            raise ValueError(f"Invalid detector artifact provenance: {part}")
        data = receipt_bytes({"artifact_digest": artifact.get("digest")},
                             download(repository, artifact_id, token), "detectors.json")
        detector = json.loads(data)
        identity = detector.get("identity")
        if (detector.get("version") != 1 or detector.get("component") != component
                or detector.get("part") != part or detector.get("repository") != repository
                or detector.get("run_id") != run or detector.get("run_attempt") != attempt
                or not isinstance(identity, dict) or identity != detector.get("identity_after")
                or identity.get("commit") != sha or not isinstance(identity.get("runtime"), dict)
                or any(not re.fullmatch(r"[a-f0-9]{64}", identity.get(key, "")) for key in
                       ("source_sha256", "inputs_sha256", "portable_inputs_sha256"))):
            raise ValueError(f"Invalid detector receipt identity: {part}")
        receipts.append(({
            "part": part, "artifact_id": artifact_id, "artifact_name": artifact_name,
            "artifact_digest": artifact["digest"], "job_id": job["id"],
            "runner_id": job["runner_id"], "runner_name": job["runner_name"],
            "identity": identity, "receipt_sha256": hashlib.sha256(data).hexdigest(),
        }, data))
    if any(receipts[0][0][key] == receipts[1][0][key] for key in ("artifact_id", "job_id")):
        raise ValueError("Detector partitions share an artifact or job ID")
    return receipts


def comparison_execution(entry, archive, receipt, detector_lookup):
    component = entry["component"]
    log = member_bytes(archive, component + ".json.log", 64 * 1024 * 1024)
    route = execution_route(log)
    if (receipt.get("version") != 2 or receipt.get("log_sha256") != hashlib.sha256(log).hexdigest()
            or receipt.get("component") != component or receipt.get("run_attempt") != entry["executed_attempt"]):
        raise ValueError(f"Comparison receipt and log disagree: {component}")
    detectors = []
    if route == "split":
        if component not in SPLIT_COMPONENTS:
            raise ValueError(f"Unknown split comparison: {component}")
        detectors = detector_lookup(component, entry["executed_attempt"])
        if (tuple(item["part"] for item in detectors) != DETECTOR_PARTS
                or any(shared_identity(item["identity"]) != shared_identity(receipt["identity"])
                       for item in detectors)):
            raise ValueError(f"Detector inputs differ from the comparison: {component}")
    execution = {"route": route, "detectors": detectors}
    if receipt.get("execution") != execution:
        raise ValueError(f"Comparison route or detector provenance differs: {component}")
    return execution


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("provenance")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out-dir")
    mode.add_argument("--verify-aggregate")
    ap.add_argument("--detectors", action="store_true",
                    help="read this component's two current-attempt detector archives")
    args = ap.parse_args()
    if args.detectors:
        if args.out_dir is None:
            ap.error("--detectors requires --out-dir")
        return download_detectors(args.provenance, args.out_dir)
    provenance = json.load(sys.stdin) if args.provenance == "-" else json.loads(Path(args.provenance).read_text())
    claimed = json.loads(Path(args.verify_aggregate).read_text()) if args.verify_aggregate else None
    attempt = claimed["run_attempt"] if claimed else int(os.environ["GITHUB_RUN_ATTEMPT"])
    validate_provenance(provenance, attempt)
    repository = os.environ["GITHUB_REPOSITORY"]
    token = os.environ.get("GH_TOKEN") or os.environ["GITHUB_TOKEN"]
    run = claimed["run_id"] if claimed else int(os.environ["GITHUB_RUN_ID"])
    sha = claimed["identity"]["commit"] if claimed else os.environ["GITHUB_SHA"]
    branch = "main" if claimed else os.environ["GITHUB_REF_NAME"]
    out = Path(args.out_dir) if args.out_dir else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    if out and list(out.iterdir()):
        raise ValueError("Comparison receipt directory must be empty")

    def detectors(component, executed):
        return [entry for entry, _ in detector_archives(component, repository, run, executed, sha, branch, token)]

    def fetch(entry):
        archive = download(repository, entry["artifact_id"], token)
        data = receipt_bytes(entry, archive)
        receipt = json.loads(data)
        return data, receipt, comparison_execution(entry, archive, receipt, detectors)

    expected = {receipt["component"]: receipt for receipt in claimed["receipts"]} if claimed else {}
    executions, verified_receipts = {}, []
    with ThreadPoolExecutor(max_workers=4) as downloads:
        for entry, (data, receipt, execution) in zip(provenance, downloads.map(fetch, provenance), strict=True):
            component = entry["component"]
            if claimed and receipt != expected.get(component):
                raise ValueError(f"Aggregate comparison differs from its verified archive: {component}")
            if out:
                (out / (component + ".json")).write_bytes(data)
            executions[component] = execution
            verified_receipts.append(receipt)
            if out:
                print(f'{entry["component"]}: execution attempt {entry["executed_attempt"]}, artifact {entry["artifact_id"]}, digest verified')
    if out:
        (out / "executions.json").write_text(json.dumps(executions))
    else:
        print(json.dumps(verified_receipts))


if __name__ == "__main__":
    main()
