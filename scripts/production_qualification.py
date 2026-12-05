#!/usr/bin/env python3
"""Run/attest the complete maintained mutation comparisons (~~and calibration~~:
the three calibration comparisons were deleted 2026-11-29 with the comparator
fingerprint, by the owner's ruling of 2026-11-22).

No caller-supplied commands or reduced calibration scopes are accepted. A timeout
is an incomplete receipt, never qualification. This does not attest a fresh
held-out model-adoption study, hosted capacity, or paid song acceptance.
"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "lyric-harness"
#: MUTATION SHARDS: 4 -> 8 ON 2026-09-10, AND THE ARITHMETIC IS IN M-266.
#: MEASURED: `qualification-mutation-1` COMPLETED in 12,072 s on CI (run
#: 34436960370) while `qualification-mutation-4` was KILLED at 14,400 for the
#: second run running -- the same shard both times, so the deal is uneven
#: rather than unlucky. `--baseline-only` measured the whole-tree baseline
#: every shard pays at **4,992 s** (95/98 green, 98 files), which is 41% of a
#: shard and does not divide.
#: So a shard is B + M/K with B ~= 4,992 fixed: at K=4 that is 4,992 + 7,080,
#: and at K=8 it is 4,992 + 3,540 = 8,532 s, 1.69x inside the bound. THE
#: CHOICE IS ROBUST RATHER THAN FITTED -- solving for K=8 across the whole
#: plausible range of B gives 7,286 s (B=2,500), 8,532 (B=4,992) and 10,036
#: (B=8,000), and every one of them clears 14,400 even with shard 4 carrying
#: 1.5x the average slice. M-263's rule stands and is now quantified: no shard
#: count goes below B, so 4,992 s is the floor and ~~8 is not a step toward 16~~.
#:
#: AND THE FLOOR MOVED ON 2026-09-11 (M-276), BECAUSE B STOPPED BEING PAID.
#: ~~every shard pays the whole-tree baseline~~ -- a shard now baselines only
#: the suites its own mutations DECLARE (the largest of 8 shards needs 14 of
#: 99 files; `quality/test_mutation.py` section 3h pins it) and measures the
#: rest at the moment a mutation escalates, which over a clean sweep is
#: never. MEASURED before the change, run 34534436649 shard 1: 9,288 s, of
#: which the 99-file baseline was 8,506 s and the eight mutations 782 s. So a
#: shard is now b + M/K with b the declared suites' cost, not B the tree's;
#: the 4,992 s floor above is struck, and K=8 stays because the deal was
#: never the problem (M-275) and eight shards is what the workflow runs.
#: The budget below is NOT resized here: a bound comes down on a measurement
#: of the new cost, and no run has made one yet.
#:
#: K=8 -> 16 ON 2026-09-12 (M-282), ON A MEASUREMENT OF THE NEW SHAPE:
#: run 34711865788, shard 2: b = 805 s (14 declared suites), M/K = 823 s
#: (8 mutations), 27.9 min for the shard with setup and queue. Under M-276
#: b is the declared suites' cost, so it shrinks with K as well as M/K does;
#: "8 is not a step toward 16" above was written when every shard paid B and
#: is struck by the same entry that struck B. Sixteen shards plus the three
#: calibration components and the proof are 20 jobs, the account's
#: concurrent cap, when the workflow runs alone.
MUTATION_SHARDS = 16
#: ~~+ ["song", "short", "curves"]~~ -- the three calibration components ran
#: `song_profile_calibration.py --check` and `length_curve_calibration.py
#: check`, deleted 2026-11-29 with the comparator pin by the owner's ruling of
#: 2026-11-22 ("Delete all, strike rule 4").
COMPONENTS = tuple(f"mutation-{i}" for i in range(1, MUTATION_SHARDS + 1))
SPLIT_COMPONENTS = COMPONENTS[6:13]
DETECTOR_PARTS = ("revise", "other")


def spec(component):
    # THE MUTATION BUDGET MOVED 12000 -> 14400 ON 2026-09-10, AND IT IS THE ONE
    # NUMBER HERE THAT A RUN HAS ACTUALLY DISPROVED. Production-qualification
    # run 34404281269 killed `qualification-mutation-4` at 12,001 s against
    # 12,000 -- `run_component` sets 124 on TimeoutExpired, and that shard is
    # the only one of the four that got it. Its siblings finished inside the
    # bound and failed for a different reason entirely (M-262). A bound a run
    # has hit is not an allowance any more; it is a measured floor, and the
    # floor is above 12,000.
    #
    # HOW MUCH ABOVE IS NOT KNOWN, WHICH IS WHAT A TIMEOUT COSTS YOU: a killed
    # run reports where it stopped, never what it needed. So this is not a
    # fitted number. It is the old one plus the 2,400 s that the shared
    # baseline (the `mutation-baseline` job -- STRUCK the same day it shipped,
    # and production-qualification.yml's head comment carries the disproof)
    # takes OUT of every shard, which is the change that should make the bound
    # comfortable rather than the bound itself. If a shard hits 14,400 too, the
    # answer is not 16,000 -- it is that the shard is too big, and the sweep's
    # own comment already says a shard count cannot fix that while every shard
    # pays the whole-tree baseline.
    #
    # ~~STILL 14,400 ON 2026-09-11 AFTER M-276 TOOK THE WHOLE-TREE BASELINE
    # OUT OF THE SHARD~~ -- 14,400 -> 7,200 THE SAME NIGHT, ON THE MEASUREMENT
    # THAT PARAGRAPH SAID TO WAIT FOR. Production-qualification run 34556096487
    # (3cd87d94, the first on the new shape) completed every shard: the
    # comparison step cost 296 s (shard 6, no revise/loop mutation), 997 s
    # (shard 5) and 1,420-1,551 s (shards 1, 2, 3, 4, 7, 8, one QR mutation
    # each, so `test_revise` and `test_loop` run twice: once unmutated, once
    # under the mutation). Slowest measured 1,551 s; M-273's runner spread is
    # 2.4x, which puts the slow tail at 3,722 s; 7,200 is 1.9x THAT, and 4.6x
    # the reading. A kill at 7,200 is a hang or an escalation on a slow runner
    # (2B on that path, M-276), and both are reds a developer reproduces
    # locally -- the point of halving the bound is that they are reported in
    # two hours, not four. The job's `timeout-minutes` stays 300, ~~because the
    # song/short/curves budgets below still need it~~ (those three were deleted
    # 2026-11-29; 300 still clears the mutation bound plus setup).
    if component.startswith("mutation-"):
        # SPLIT, not `component[-1]`: that read the last CHARACTER and would
        # deal `mutation-10` as shard 0 the day this count reaches two digits.
        return ["quality/test_mutation.py",
                f"--shard={component.split('-')[1]}/{MUTATION_SHARDS}",
                "--qualification"], 7200
    # ~~`song`, `short` and `curves`~~ -- deleted 2026-11-29 with their scripts
    # (see COMPONENTS above); their budget history is in this file's git log.
    raise ValueError("Unknown qualification component")


def inventory():
    sys.path.insert(0, str(HARNESS / "quality"))
    import mutate
    return [m.name for m in mutate.MUTATIONS]


def identity():
    sys.path.insert(0, str(HARNESS / "quality"))
    import mutate
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if subprocess.check_output(["git", "diff", "HEAD", "--name-only"], cwd=ROOT):
        raise ValueError("Tracked source differs from the named commit")
    source = subprocess.check_output(["node", "--input-type=module", "-e", "import {runtimeSourceFingerprint} from './mcp/build_identity.js'; console.log(runtimeSourceFingerprint());"], cwd=ROOT, text=True).strip()
    # inputs_sha256 is this runner's full fingerprint (it must not move
    # during the run); portable_inputs_sha256 leaves out the kernel/libc
    # string and is what every matrix job must share (aggregate below).
    return {"commit": sha, "source_sha256": source, "inputs_sha256": mutate.source_fingerprint(),
            "portable_inputs_sha256": mutate.source_fingerprint(portable=True),
            "runtime": mutate.runtime_description()}


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    os.replace(temporary, path)


def terminate(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()


def run_component(component, out, detector_evidence=None):
    if os.environ.get("LYRIC_MUTATE_ACTIVE"):
        raise ValueError("A nested mutation recursion guard cannot provide qualification")
    command, budget = spec(component)
    before = identity()
    receipt = {"version": 2, "component": component, "command": command,
               "budget_s": budget, "identity": before, "inventory": inventory(),
               "repository": os.environ.get("GITHUB_REPOSITORY"),
               "run_id": int(os.environ.get("GITHUB_RUN_ID", "0")),
               "run_attempt": int(os.environ.get("GITHUB_RUN_ATTEMPT", "0")),
               "status": "running", "exit_code": None}
    save(out, receipt)
    started = time.monotonic()
    proc = None
    env = {key: value for key, value in os.environ.items()
           if key != "QUALIFICATION_DETECTOR_EVIDENCE"}
    detectors = []
    if detector_evidence and component in SPLIT_COMPONENTS:
        directory = Path(detector_evidence).resolve()
        try:
            candidates = json.loads((directory / "verified.json").read_text())
            if tuple(entry["part"] for entry in candidates) != DETECTOR_PARTS:
                raise ValueError("Incomplete detector hand-off")
            for entry in candidates:
                name = f'qualification-detectors-{component}-{entry["part"]}-{receipt["run_attempt"]}'
                data = (directory / name / "detectors.json").read_bytes()
                if (entry["artifact_name"] != name
                        or entry["receipt_sha256"] != hashlib.sha256(data).hexdigest()):
                    raise ValueError("Detector bytes differ from the verified hand-off")
        except (OSError, ValueError, KeyError, TypeError):
            pass  # The native command runs the complete comparison.
        else:
            detectors = candidates
            env["QUALIFICATION_DETECTOR_EVIDENCE"] = str(directory)
    try:
        with Path(str(out) + ".log").open("wb") as stream:
            proc = subprocess.Popen([sys.executable, "-u", *command], cwd=HARNESS,
                                    env=env, stdout=stream, stderr=subprocess.STDOUT,
                                    start_new_session=True)
            try:
                code = proc.wait(timeout=budget)
            except subprocess.TimeoutExpired:
                terminate(proc)
                code = 124
        after = identity()
        log = Path(str(out) + ".log").read_bytes()
        if code == 0:
            route = execution_route(log)
            if route == "split" and not detectors:
                raise ValueError("Split comparison did not receive verified detector inputs")
            receipt["execution"] = {"route": route, "detectors": detectors if route == "split" else []}
        receipt.update(exit_code=code, status="completed" if code == 0 and before == after else "incomplete",
                       identity_after=after, elapsed_s=time.monotonic() - started,
                       log_sha256=hashlib.sha256(log).hexdigest())
    finally:
        if proc is not None:
            terminate(proc)
        save(out, receipt)
    print(json.dumps(receipt))
    return 0 if receipt["status"] == "completed" else 1


def run_detectors(component, part, out):
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    _, budget = spec(component)
    command = [sys.executable, "-u", "quality/qualification_parts.py", component, part, str(out)]
    with Path(str(out) + ".log").open("wb") as stream:
        proc = subprocess.Popen(command, cwd=HARNESS, stdout=stream,
                                stderr=subprocess.STDOUT, start_new_session=True)
        try:
            return proc.wait(timeout=budget)
        except subprocess.TimeoutExpired:
            return 124
        finally:
            terminate(proc)


# What every matrix job must share. inputs_sha256 and runtime are per runner:
# jobs on one `ubuntu-24.04` label can land on different image releases
# (kernel and libc), so they are checked only within a job (identity_after).
SHARED_IDENTITY = ("commit", "source_sha256", "portable_inputs_sha256")


def shared_identity(identity):
    if not isinstance(identity, dict):
        return None
    return {key: identity.get(key) for key in SHARED_IDENTITY}


def execution_route(log):
    routes = re.findall(rb"(?m)^Qualification execution route: (full|split)$", log)
    if len(routes) != 1:
        raise ValueError("Expected one execution route in the comparison log")
    return routes[0].decode("ascii")


def validate_provenance(provenance, attempt):
    if (not isinstance(provenance, list) or len(provenance) != len(COMPONENTS)
            or [p.get("component") for p in provenance] != list(COMPONENTS)):
        raise ValueError("Exactly one ordered provenance entry per comparison is required")
    for p in provenance:
        executed = p.get("executed_attempt")
        if (type(executed) is not int or not 1 <= executed <= attempt
                or type(p.get("lookup_attempt")) is not int or p["lookup_attempt"] != attempt
                or any(type(p.get(k)) is not int or p[k] < 1 for k in ("artifact_id", "execution_job_id", "lookup_job_id"))
                or p.get("artifact_name") != f'qualification-{p["component"]}-{executed}'
                or not re.fullmatch(r"sha256:[a-f0-9]{64}", p.get("artifact_digest", ""))
                or not p.get("started_at") or not p.get("completed_at")):
            raise ValueError("Invalid comparison execution/artifact provenance")
    return {p["component"]: p["executed_attempt"] for p in provenance}


def aggregate(receipts, *, commit, repository, run_id, run_attempt, names, provenance=None,
              executions=None):
    if len(receipts) != len(COMPONENTS) or sorted(r.get("component", "") for r in receipts) != sorted(COMPONENTS):
        raise ValueError(f"Every one of {MUTATION_SHARDS} unique mutation shards is required")
    if not names or len(set(names)) != len(names):
        raise ValueError("Mutation inventory is missing or duplicated")
    common = shared_identity(receipts[0].get("identity"))
    # Legacy aggregates remain exact-attempt only. Version 2 is emitted only
    # with API-selected, digest-verified artifacts and retains original receipts.
    attempts = validate_provenance(provenance, run_attempt) if provenance is not None else {}
    if executions is not None and (provenance is None or set(executions) != set(COMPONENTS)):
        raise ValueError("Verified execution routes must cover every comparison")
    for r in receipts:
        command, budget = spec(r["component"])
        # Each failed condition is named with its receipt: the bare refusal
        # hid a runner-image split for three nights (2026-10-20..22).
        checks = (
            ("version", r.get("version") == (2 if executions is not None else 1)),
            ("verified route", executions is None or r.get("execution") == executions[r["component"]]),
            ("status", r.get("status") == "completed"),
            ("exit_code", type(r.get("exit_code")) is int and r["exit_code"] == 0),
            ("command", r.get("command") == command),
            ("budget_s", r.get("budget_s") == budget),
            ("identity (commit, source, portable inputs)", shared_identity(r.get("identity")) == common),
            ("identity_after (moved during the run)", r.get("identity_after") == r.get("identity")),
            ("inventory", r.get("inventory") == names),
            ("repository", r.get("repository") == repository),
            ("run_id", type(r.get("run_id")) is int and r["run_id"] == run_id and run_id >= 1),
            ("run_attempt", type(r.get("run_attempt")) is int and r["run_attempt"] == attempts.get(r["component"], run_attempt) and run_attempt >= 1),
        )
        failed = [name for name, ok in checks if not ok]
        if failed:
            raise ValueError("Incomplete, reduced, stale, mismatched or unsuccessful qualification evidence: "
                             f"{r.get('component')!r} fails {', '.join(failed)}")
        for key in ("source_sha256", "inputs_sha256", "portable_inputs_sha256"):
            value = (r.get("identity") or {}).get(key)
            if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
                raise ValueError(f"Missing source/input fingerprint: {r.get('component')!r} {key}")
        if common.get("commit") != commit or len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit):
            raise ValueError("Qualification commit mismatch")
    return {"version": 3 if executions is not None else 2 if provenance is not None else 1,
            **({"provenance": provenance} if provenance is not None else {}),
            # The scope string keeps its old name on purpose (2026-11-29): it is
            # a receipt field verify_qualification.mjs checks byte for byte, and
            # renaming it would mean a new receipt version for no change in
            # meaning. It now covers the mutation comparisons alone.
            "scope": "complete-maintained-mutation-and-calibration-comparisons",
            "completed": True, "identity": common, "repository": repository,
            "run_id": run_id, "run_attempt": run_attempt, "components": list(COMPONENTS),
            "mutation_inventory": names, "receipts": receipts,
            "limitations": ["No fresh held-out model-adoption fit attested", "No hosted capacity or paid song acceptance attested"]}


def capacity_metadata(receipt_bytes, *, commit, repository, run_id, run_attempt):
    if (len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit)
            or not repository or run_id < 1 or run_attempt < 1):
        raise ValueError("Exact capacity proof CI identity is required")
    return {"version": 1, "commit": commit, "repository": repository,
            "run_id": run_id, "run_attempt": run_attempt,
            "receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest()}


def validate_capacity_metadata(value, receipt_bytes, **expected):
    want = capacity_metadata(receipt_bytes, **expected)
    if not isinstance(value, dict) or value != want or any(type(value.get(k)) is not type(v) for k, v in want.items()):
        raise ValueError("Capacity proof belongs to another commit, run, attempt or receipt")


def capacity_artifact(verb, directory):
    directory = Path(directory)
    receipt_path = directory / "capacity_verification.json"
    metadata_path = directory / "identity.json"
    expected = dict(commit=os.environ["GITHUB_SHA"], repository=os.environ["GITHUB_REPOSITORY"],
                    run_id=int(os.environ["GITHUB_RUN_ID"]), run_attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]))
    actual_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if actual_commit != expected["commit"]:
        raise ValueError("Capacity artifact checkout differs from this workflow commit")
    receipt_bytes = receipt_path.read_bytes()
    if verb == "capacity-accept":
        validate_capacity_metadata(json.loads(metadata_path.read_text()), receipt_bytes, **expected)
    sys.path.insert(0, str(HARNESS))
    from quality.capacity import require_current_proof
    require_current_proof(receipt_path=str(receipt_path.resolve()))
    if receipt_path.read_bytes() != receipt_bytes:
        raise ValueError("Capacity artifact changed during verification")
    if verb == "capacity-record":
        save(metadata_path, capacity_metadata(receipt_bytes, **expected))
    else:
        # Deterministic proof bytes alone join the input fingerprint; workflow
        # identity metadata stays outside it. Every consumer verifies its own
        # installed source/table/runtime before making this receipt available.
        destination = ROOT / "mcp" / "capacity_verification.json"
        temporary = destination.with_suffix(".json.tmp")
        temporary.write_bytes(receipt_bytes)
        os.replace(temporary, destination)
    print("Actual-runtime all-family capacity proof accepted for this exact attempt")
    return 0


def main():
    def interrupted(signum, _frame):
        raise SystemExit(128 + signum)
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="verb", required=True)
    run = sub.add_parser("run")
    run.add_argument("component", choices=COMPONENTS)
    run.add_argument("--out", required=True)
    run.add_argument("--detector-evidence")
    detectors = sub.add_parser("detectors")
    detectors.add_argument("component", choices=COMPONENTS)
    detectors.add_argument("part", choices=("revise", "other"))
    detectors.add_argument("--out", required=True)
    check = sub.add_parser("aggregate")
    check.add_argument("directory")
    check.add_argument("--out", required=True)
    check.add_argument("--provenance")
    for verb in ("capacity-record", "capacity-accept"):
        command = sub.add_parser(verb)
        command.add_argument("directory")
    a = ap.parse_args()
    if a.verb.startswith("capacity-"):
        return capacity_artifact(a.verb, a.directory)
    if a.verb == "run":
        return run_component(a.component, a.out, a.detector_evidence)
    if a.verb == "detectors":
        return run_detectors(a.component, a.part, a.out)
    directory = Path(a.directory)
    execution_file = directory / "executions.json"
    records = [json.loads(p.read_text()) for p in directory.rglob("*.json") if p != execution_file]
    executions = json.loads(execution_file.read_text()) if a.provenance else None
    result = aggregate(records, commit=os.environ["GITHUB_SHA"], repository=os.environ["GITHUB_REPOSITORY"],
                       run_id=int(os.environ["GITHUB_RUN_ID"]), run_attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]), names=inventory(),
                       provenance=json.loads(Path(a.provenance).read_text()) if a.provenance else None,
                       executions=executions)
    save(a.out, result)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        raise SystemExit(1)
