"""The catalog song shapes and the order a plan with no shape named tries
them (2026-12-07).

THE OWNER'S RULING. "Yes if one is not named pick with a seed": a plan
that names no shape gets a catalog shape drawn by its own seed (`order`,
read by `quality.plan.make_plan`).

THE TABLE. Every catalog setting the connector itself can choose from
(`automaticFormCandidates` in `mcp/lyric_form.js`), read once per process
by one `node` launch and sorted, so the draw does not depend on the order
the connector happens to list them in. Each contract is the `song_form`
`quality.plan.make_plan` takes.

A REQUESTED LENGTH CHOOSES THE TABLE (2026-12-08; 3PO's review of #1063).
With a line count, the table is every setting that fits that many lines, as
the connector fits them (`automaticFormCandidates({ lines })`: a form's
counts are fitted to the length, and an open setting fits when its known
lines do not pass it). ~~The null-length table for every request~~: a
setting fitted to the length, such as a ballad's three seven-line verses at
21 lines, is not in the null-length table, so a request naming 21 lines and
no shape could never reach it at any seed. With no length the table, and so
every draw, is what it was.

WHY A MODULE OF ITS OWN. The planner reads this; the tests' own draws of a
shape with some property (`quality.catalog_draw`) read it too, and also the
test-line drawer for their seed. Kept apart so the planner's imports carry
no test helper.
"""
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
    "const all = await m.automaticFormCandidates("
    "{ lines: JSON.parse(process.argv[2]) });"
    "process.stdout.write(JSON.stringify(all));"
)
_TABLES = {}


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
        rows = json.loads(run.stdout)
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
    ids = sorted(by_form)
    rng.shuffle(ids)
    return [rng.choice(by_form[form_id]) for form_id in ids]
