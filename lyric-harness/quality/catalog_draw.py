"""Catalog song shapes drawn by seed (2026-12-07).

THE OWNER'S RULINGS. "Yes if one is not named pick with a seed": a plan
that names no shape gets a catalog shape drawn by its own seed
(`order`, read by `quality.plan.make_plan`). And tests do not name a
built-in song shape ("open", "verse-chorus"): one that needs a shape with
some property draws it here by seed (`draw`, `one`), so no shape is the
one the program is proven on, as `quality/corpus_lines.py` is for lines.

THE TABLE. Every catalog setting the connector itself can choose from
(`automaticFormCandidates` in `mcp/lyric_form.js`), read once per process
by one `node` launch and sorted, so the draw does not depend on the order
the connector happens to list them in. Each contract is the `song_form`
`quality.plan.make_plan` takes.

THE DRAW. A form is drawn first and then one of its settings, so a form
with many settings has no more weight than a form with one, as in the
connector's own draw. `where` states the property a test needs of the
shape (it has a chorus, a section returns, ...): it chooses the premise
and never the outcome under test. The seed is `corpus_lines.seed()`
(`LYRIC_DRAW_SEED`, else the default) mixed with the test's own tag.
"""
import json
import os
import random
import subprocess

from quality import corpus_lines as CL

__all__ = ["table", "forms", "order", "draw", "one", "roles",
           "has_role", "role_count", "shape_of", "plan_every_group"]

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
_FORM_MODULE = os.path.join(_ROOT, "mcp", "lyric_form.js")
_TABLE = None

_DUMP = (
    "const m = await import(process.argv[1]);"
    "const all = await m.automaticFormCandidates({ lines: null });"
    "process.stdout.write(JSON.stringify(all));"
)


def table():
    """-> every catalog setting, sorted by (form id, variant, contract)."""
    global _TABLE
    if _TABLE is None:
        run = subprocess.run(
            ["node", "--input-type=module", "-e", _DUMP,
             "file://" + _FORM_MODULE],
            capture_output=True, text=True, timeout=300, check=True)
        rows = json.loads(run.stdout)
        _TABLE = sorted(rows, key=lambda c: (
            c["id"], c.get("variant", 0), json.dumps(c, sort_keys=True)))
    return _TABLE


def forms():
    """-> {form id: [its settings]}, in table order."""
    out = {}
    for contract in table():
        out.setdefault(contract["id"], []).append(contract)
    return out


def order(seed):
    """-> one setting of every catalog form, in the order a plan with no
    shape named tries them: forms shuffled by the plan's own `seed`, then one
    of each form's settings by the same draw. The planner plans the first
    and moves on only when that shape refuses the request at this seed."""
    rng = random.Random(f"catalog-shape:{seed}")
    by_form = forms()
    ids = sorted(by_form)
    rng.shuffle(ids)
    return [rng.choice(by_form[form_id]) for form_id in ids]


def roles(contract):
    """-> the section roles of a contract, in order."""
    return [s.get("role") for s in contract.get("sections", ())]


def has_role(role):
    """-> a `where` predicate: the shape has a section of `role`."""
    return lambda contract: role in roles(contract)


def role_count(role, at_least):
    """-> a `where` predicate: the shape has `at_least` sections of `role`."""
    return lambda contract: roles(contract).count(role) >= at_least


def draw(n, tag, where=None, seed_value=None):
    """-> `n` contracts from `n` different forms, drawn by seed. Fewer when
    fewer forms have a setting that `where` accepts; the caller checks."""
    seed = CL.seed() if seed_value is None else seed_value
    rng = random.Random(f"catalog-draw:{seed}:{tag}")
    by_form = forms()
    ids = sorted(by_form)
    rng.shuffle(ids)
    out = []
    for form_id in ids:
        settings = list(by_form[form_id])
        rng.shuffle(settings)
        fit = [c for c in settings if where is None or where(c)]
        if fit:
            out.append(fit[0])
            if len(out) == n:
                break
    return out


def one(tag, where=None, seed_value=None):
    """-> one contract drawn by seed; raises when no form fits `where`."""
    got = draw(1, tag, where=where, seed_value=seed_value)
    if not got:
        raise LookupError(f"no catalog form fits the premise of {tag!r}")
    return got[0]


def shape_of(plan):
    """-> what a plan lays out, without the kinds its rhymes take: the
    sections (with their meter), the line slots, the returns, and each
    rhyme group as the set of lines it binds."""
    groups = sorted(
        tuple(sorted({int(x.split(".")[0]) for x in g.split(",")}))
        for g in str(plan.get("groups") or "").split(";") if g)
    return (plan.get("total_lines"), plan.get("subdivision"),
            json.dumps(plan.get("sections"), sort_keys=True),
            json.dumps(plan.get("line_slots"), sort_keys=True),
            plan.get("returns") or "", groups)


def plan_every_group(seed, kind, **request):
    """-> the plan of `seed` with every rhyme group of kind `kind`, or None
    when that plan lays out another song than the seed's own.

    WHY (2026-12-07). A plan takes no rhyme kind for the whole song (owner's
    ruling, "Remove the setting"): the seed draws each group's kind from
    every eligible kind, so a plan of any size holds several. A test that
    writes a song keeping every rhyme of its plan (the return-plan test's
    `build_draft` writes rhyming line ends) can write one kind. So it plans
    the seed twice: once to learn its groups, and once with each of them
    set to `kind` through the per-group choice the website offers
    (`relations`, as `group_types` reaches it). The shape is still the
    seed's: the second plan must lay out the first plan's song
    (`shape_of`) with every group of `kind`, else the seed is passed over.
    The planner can redraw the meter and line layout under the declared
    kinds (the joint gate), so some seeds are passed over (3 of seeds 1-20
    when this was written).

    The test of how kinds are drawn is not this: it is the harness's
    relation test (`test_production_harness`), which walks seeds until
    each of several kinds has been drawn."""
    from quality import plan as P
    first = P.make_plan(seed, **request)
    labels = list(first.get("relations") or {})
    if not labels:
        return first
    second = P.make_plan(
        seed, relations={label: kind for label in labels}, **request)
    if (shape_of(second) != shape_of(first)
            or set((second.get("relations") or {}).values()) != {kind}):
        return None
    return second
