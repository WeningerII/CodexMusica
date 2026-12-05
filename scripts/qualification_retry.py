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
import urllib.error
import urllib.request
import zipfile

from production_qualification import COMPONENTS, validate_provenance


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
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        matches = [i for i in z.infolist() if i.filename == name]
        if len(matches) != 1 or matches[0].file_size > 4 * 1024 * 1024:
            raise ValueError("Missing, duplicated or oversized comparison receipt")
        # Read the exact named member, never extract paths from an archive.
        return z.read(matches[0])


def download_detectors(component, out):
    if component not in COMPONENTS:
        raise ValueError("Unknown qualification detector component")
    repository = os.environ["GITHUB_REPOSITORY"]
    token = os.environ["GITHUB_TOKEN"]
    run = int(os.environ["GITHUB_RUN_ID"])
    attempt = int(os.environ["GITHUB_RUN_ATTEMPT"])
    sha = os.environ["GITHUB_SHA"]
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
            or metadata.get("head_branch") != os.environ["GITHUB_REF_NAME"]
            or head_repository.get("full_name") != repository
            or run_repository.get("full_name") != repository
            or not run_repository.get("id") or head_repository.get("id") != run_repository["id"]
            or metadata.get("event") not in ("workflow_dispatch", "schedule")):
        raise ValueError("Qualification detector run identity differs")
    jobs = read(f"/attempts/{attempt}/jobs?per_page=100")
    artifacts = read("/artifacts?per_page=100")
    if (len(jobs["jobs"]) != jobs["total_count"] or
            len(artifacts["artifacts"]) != artifacts["total_count"]):
        raise ValueError("Qualification detector evidence inventory exceeds one page")
    receipts = []
    for part in ("revise", "other"):
        job_name = f"qualification-detectors-{component}-{part}"
        artifact_name = f"{job_name}-{attempt}"
        found = [job for job in jobs["jobs"] if job.get("name") == job_name]
        candidates = [artifact for artifact in artifacts["artifacts"]
                      if artifact.get("name") == artifact_name]
        if (len(found) != 1 or found[0].get("run_id") != run or found[0].get("status") != "completed"
                or found[0].get("conclusion") != "success" or found[0].get("run_attempt") != attempt
                or len(candidates) != 1):
            raise ValueError(f"Missing successful current detector partition: {part}")
        artifact = candidates[0]
        provenance = artifact.get("workflow_run", {})
        artifact_id = artifact.get("id")
        if (artifact.get("expired") is not False or type(artifact_id) is not int
                or artifact_id < 1 or provenance.get("id") != run
                or provenance.get("head_sha") != sha):
            raise ValueError(f"Invalid detector artifact provenance: {part}")
        data = receipt_bytes({"artifact_digest": artifact.get("digest")},
                             download(repository, artifact_id, token), "detectors.json")
        receipts.append((artifact_name, data))
    for name, data in receipts:
        destination = Path(out) / name
        destination.mkdir(parents=True, exist_ok=False)
        (destination / "detectors.json").write_bytes(data)
        print(f"{name}: archive digest verified")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("provenance")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--detectors", action="store_true",
                    help="read this component's two current-attempt detector archives")
    args = ap.parse_args()
    if args.detectors:
        return download_detectors(args.provenance, args.out_dir)
    provenance = json.loads(Path(args.provenance).read_text())
    validate_provenance(provenance, int(os.environ["GITHUB_RUN_ATTEMPT"]))
    repository = os.environ["GITHUB_REPOSITORY"]
    token = os.environ["GITHUB_TOKEN"]
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if list(out.iterdir()):
        raise ValueError("Comparison receipt directory must be empty")
    def fetch(entry):
        return receipt_bytes(entry, download(repository, entry["artifact_id"], token))

    with ThreadPoolExecutor(max_workers=4) as downloads:
        for entry, data in zip(provenance, downloads.map(fetch, provenance), strict=True):
            (out / (entry["component"] + ".json")).write_bytes(data)
            print(f'{entry["component"]}: execution attempt {entry["executed_attempt"]}, artifact {entry["artifact_id"]}, digest verified')


if __name__ == "__main__":
    main()
