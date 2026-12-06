"""Run and reconcile two disjoint sets of qualification detectors.

Each detector compares the clean and mutated tree on the same runner. The
joined route only handles conclusive comparisons with a green baseline and
complete declared coverage. Other outcomes go to the existing full sweep.
"""
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import production_qualification as qualification
import test_mutation as sweep

PARTS = ("revise", "other")


def _context(component, part):
    env = os.environ
    return {
        "version": 1,
        "component": component,
        "part": part,
        "repository": env["GITHUB_REPOSITORY"],
        "run_id": int(env["GITHUB_RUN_ID"]),
        "run_attempt": int(env["GITHUB_RUN_ATTEMPT"]),
    }


def _names_for(component):
    index = qualification.COMPONENTS.index(component)
    order = sweep.qualification_order([m.name for m in sweep.mutate.MUTATIONS])
    return order[index::qualification.MUTATION_SHARDS]


def _measure(component, part, out):
    if part not in PARTS or os.environ.get("LYRIC_MUTATE_ACTIVE"):
        raise ValueError("Invalid or nested qualification detector partition")
    names = _names_for(component)
    mutations = sweep.selected_mutations(set(names), part)
    if not mutations:
        raise ValueError("Empty qualification detector partition")
    before = qualification.identity()
    if before["commit"] != os.environ["GITHUB_SHA"]:
        raise ValueError("Qualification detector checkout is not the triggering revision")
    jobs = max(1, os.cpu_count() or 2)
    with sweep.SingleInstance(sweep.mutate._scratch_base()) as lock:
        if not lock.held:
            raise ValueError("A different mutation sweep holds the runner lock")
        if part == "revise":
            sweep.mutate.SUITE_SHARD_COUNTS[sweep.REVISION_DETECTOR] = min(jobs, 4)
        try:
            results, baseline, _, problems, changed, stale, elapsed = sweep.run_suite(
                "subset", names, jobs, 2, False, qualification=True, detector_part=part
            )
        finally:
            sweep.mutate.SUITE_SHARD_COUNTS.pop(sweep.REVISION_DETECTOR, None)
    after = qualification.identity()
    if before != after or problems or changed or stale:
        raise ValueError("Qualification detector source or mutation anchors changed")
    qualification.save(out, {
        **_context(component, part), "identity": before, "identity_after": after,
        "baseline": baseline, "results": results, "elapsed": elapsed,
    })
    return 0


def _joined(component, directory, only):
    expected = _names_for(component)
    if expected != only:
        raise ValueError("Qualification detector parts require the complete declared shard")
    before = qualification.identity()
    if before["commit"] != os.environ["GITHUB_SHA"]:
        raise ValueError("Qualification comparison checkout is not the triggering revision")
    merged = {}
    baseline = {}
    elapsed = 0
    for part in PARTS:
        path = Path(directory) / f"qualification-detectors-{component}-{part}-{os.environ['GITHUB_RUN_ATTEMPT']}" / "detectors.json"
        receipt = json.loads(path.read_text())
        if any(receipt.get(key) != value for key, value in _context(component, part).items()):
            raise ValueError(f"Qualification detector receipt has the wrong run or partition: {part}")
        if (receipt.get("identity") != receipt.get("identity_after") or
                qualification.shared_identity(receipt.get("identity")) != qualification.shared_identity(before)):
            raise ValueError(f"Qualification detector receipt has a different source or input identity: {part}")
        mutations = {m.name: m for m in sweep.selected_mutations(set(expected), part)}
        needed = {test for mutation in mutations.values() for test in mutation.subset}
        part_baseline = receipt["baseline"]
        rows = receipt["results"]
        if (not needed or set(part_baseline) != needed or set(baseline) & needed or
                any(row.get("status") != "PASS" for row in part_baseline.values())):
            raise ValueError(f"Qualification detector baseline is incomplete or not green: {part}")
        if len(rows) != len(mutations) or {r.get("name") for r in rows} != set(mutations):
            raise ValueError(f"Qualification detector mutation inventory differs: {part}")
        baseline.update(part_baseline)
        seconds = receipt["elapsed"]
        if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
            raise ValueError(f"Invalid qualification detector timing: {part}")
        elapsed = max(elapsed, seconds)
        for row in rows:
            m = mutations[row["name"]]
            catches = row["caught_by"]
            if (row.get("layer") != m.layer or row.get("file") != m.file or
                    row.get("subset_declared") != list(m.subset) or
                    row.get("tests_run") != sorted(set(m.subset)) or
                    row.get("scope_run") != "subset" or
                    any(row.get(key) for key in ("stale", "indeterminate", "subset_missing_from_green",
                                                  "refused_by", "load_sensitive")) or
                    not set(catches) <= set(m.subset) or
                    any(d.get("status") not in ("FAIL", "ERROR") for d in catches.values())):
                raise ValueError(f"Qualification detector coverage is incomplete: {part} {m.name}")
            result = merged.setdefault(m.name, {**row, "caught_by": {}, "tests_run": [], "seconds": 0})
            result["tests_run"].extend(row["tests_run"])
            result["caught_by"].update(catches)
            result["seconds"] += row["seconds"]

    mutations = sweep.selected_mutations(set(expected))
    if set(merged) != set(expected):
        raise ValueError("Qualification detector parts do not cover every mutation")
    results = []
    for m in mutations:
        row = merged[m.name]
        if sorted(row["tests_run"]) != sorted(set(m.subset)):
            raise ValueError(f"Qualification detector parts do not cover the declared subset: {m.name}")
        row.update(subset_declared=list(m.subset), survived=not row["caught_by"])
        if row["survived"] and m.name not in sweep.ALLOWLIST_PREMISE:
            raise ValueError(f"Qualification mutation {m.name} requires the original full escalation path")
        results.append(row)
    survivors = sweep.mutate.report(results, baseline, elapsed, "subset",
                                    inventory=len(sweep.mutate.discover_tests()))
    return results, baseline, survivors, [], [], [], elapsed


if __name__ == "__main__":
    raise SystemExit(_measure(*sys.argv[1:]))
