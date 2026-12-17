"""Catalog facts and the planner's seeded order for a request with no named shape."""
import json
import os
import random
import subprocess

__all__ = ["table", "forms", "order"]

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
_FORM_MODULE = os.path.join(_ROOT, "mcp", "lyric_form.js")
_TABLE = None

_DUMP = (
    "const m = await import(process.argv[1]);"
    "const previous = [];"
    "const all = await m.automaticFormCandidates("
    "{ lines: JSON.parse(process.argv[2]) }, previous);"
    "process.stdout.write(JSON.stringify([all, previous]));"
)
_TABLES = {}
_PREVIOUS = {}


def table(lines=None):
    """-> every catalog setting, or with `lines` every setting that fits
    that many lines, sorted by (form id, variant, contract)."""
    if lines is not None:
        lines = int(lines)
    if lines not in _TABLES:
        run = subprocess.run(
            ["node", "--input-type=module", "-e", _DUMP,
             "file://" + _FORM_MODULE, json.dumps(lines)],
            capture_output=True, text=True, timeout=300, check=True)
        rows, previous = json.loads(run.stdout)
        _PREVIOUS[lines] = {
            (name, variant): {json.dumps(c, sort_keys=True) for c in counts}
            for name, variant, counts in previous}
        if lines is not None:
            # A setting fitted to the length can equal a listed one.
            rows = list({json.dumps(c, sort_keys=True): c
                         for c in rows}.values())
        _TABLES[lines] = sorted(rows, key=lambda c: (
            c["id"], c.get("variant", 0), json.dumps(c, sort_keys=True)))
    return _TABLES[lines]


def forms(lines=None):
    """-> {form id: [its settings]}, in table order."""
    out = {}
    for contract in table(lines):
        out.setdefault(contract["id"], []).append(contract)
    return out


def order(seed, lines=None):
    """-> one setting of every catalog form, in the order a plan with no
    shape named tries them: forms shuffled by the plan's own `seed`, then one
    of each form's settings by the same draw. The planner plans the first
    and moves on only when that shape refuses the request at this seed.
    With `lines`, the forms and settings are those that fit that many lines
    (`table`), so every setting that fits is drawn at some seed."""
    rng = random.Random(f"catalog-shape:{seed}")
    by_form = forms(lines)
    previous = _PREVIOUS[None if lines is None else int(lines)]
    prior = {}
    domains = {}
    for name, settings in by_form.items():
        for setting in settings:
            key = (name, setting["variant"])
            if key in previous:
                domains.setdefault(key, []).append(setting)
                if json.dumps(setting["counts"], sort_keys=True) not in previous[key]:
                    continue
            prior.setdefault(name, []).append(setting)

    # Keep the existing shuffle and choice stream for every other variant.
    ids = sorted(prior)
    rng.shuffle(ids)
    chosen = {name: rng.choice(prior[name]) for name in ids}
    extra = random.Random(f"catalog-extra:{seed}")
    for name in sorted(by_form.keys() - prior.keys()):
        ids.insert(extra.randrange(len(ids) + 1), name)
        chosen[name] = extra.choice(by_form[name])
    for name in ids:
        variant = chosen[name]["variant"]
        options = domains.get((name, variant))
        if options:
            repeat = random.Random(f"catalog-repeat:{seed}:{name}:{variant}")
            chosen[name] = repeat.choice(options)
    return [chosen[name] for name in ids]
