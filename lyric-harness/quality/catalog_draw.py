"""Catalog song shapes drawn by seed (2026-12-07).

THE OWNER'S RULINGS. "Yes if one is not named pick with a seed": a plan
that names no shape gets a catalog shape drawn by its own seed
(`order`, read by `quality.plan.make_plan`). And tests do not name a
built-in song shape ("open", "verse-chorus"): one that needs a shape with
some property draws it here by seed (`draw`, `one`), so no shape is the
one the program is proven on, as `quality/corpus_lines.py` is for lines.

THE TABLE and the planner's own `order` live in `quality.catalog_order`
(re-exported here), so the planner imports no test helper.

THE DRAW. A form is drawn first and then one of its settings, so a form
with many settings has no more weight than a form with one, as in the
connector's own draw. `where` states the property a test needs of the
shape (it has a chorus, a section returns, ...): it chooses the premise
and never the outcome under test. The seed is `corpus_lines.seed()`
(`LYRIC_DRAW_SEED`, else the default) mixed with the test's own tag.

Run: python3 quality/catalog_draw.py TAG [N] [--seed S] [--role ROLE]
prints, as JSON, the shapes a test with that tag draws, so a failure at a
printed seed can be read back without running the test.
"""
import argparse
import json
import random
import sys

from quality import corpus_lines as CL
from quality.catalog_order import forms, order, table

__all__ = ["table", "forms", "order", "draw", "one", "roles",
           "has_role", "role_count", "shape_of", "plan_every_group"]


def roles(contract):
    """-> the section roles of a contract, in order."""
    return [s.get("role") for s in contract.get("sections", ())]


def has_role(role):
    """-> a `where` predicate: the shape has a section of `role`."""
    return lambda contract: role in roles(contract)


def role_count(role, at_least):
    """-> a `where` predicate: the shape has `at_least` sections of `role`."""
    return lambda contract: roles(contract).count(role) >= at_least


def draw(n, tag, where=None, seed_value=None, lines=None):
    """-> `n` contracts from `n` different forms, drawn by seed. Fewer when
    fewer forms have a setting that `where` accepts; the caller checks.
    With `lines`, from the settings that fit that many lines
    (`catalog_order.table(lines)`)."""
    seed = CL.seed() if seed_value is None else seed_value
    rng = random.Random(f"catalog-draw:{seed}:{tag}")
    by_form = forms(lines)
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


def one(tag, where=None, seed_value=None, lines=None):
    """-> one contract drawn by seed; raises when no form fits `where`."""
    got = draw(1, tag, where=where, seed_value=seed_value, lines=lines)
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


def plan_every_group(seed, kind, keep_shape=True, **request):
    """-> the plan of `seed` with every rhyme group of kind `kind`, or None
    when that plan lays out another song than the seed's own (with
    `keep_shape`), when a group of it is not of `kind`, or when the planner
    refuses the declared kinds.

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

    `keep_shape=False` drops the layout premise, for a built-in song shape
    (`form=`): there the declared kind decides where a group sits, so the
    second plan almost never lays out the first one's song (3 and 2 of
    seeds 1-40 for the two built-in shapes), while every group comes out of
    `kind` at about half the seeds. The plan is then the seed's plan under
    that declaration, as it was when a kind was declared for the whole
    song (before 2026-12-07).

    The test of how kinds are drawn is not this: it is the harness's
    relation test (`test_production_harness`), which walks seeds until
    each of several kinds has been drawn."""
    from quality import plan as P
    first = P.make_plan(seed, **request)
    labels = list(first.get("relations") or {})
    if not labels:
        return first
    try:
        second = P.make_plan(
            seed, relations={label: kind for label in labels}, **request)
    except P.PlanRefused:
        # Refused under the declared kinds (a label past the groups this
        # draw makes, or no candidate passes the joint gate): passed over.
        return None
    if keep_shape and shape_of(second) != shape_of(first):
        return None
    if set((second.get("relations") or {}).values()) != {kind}:
        return None
    return second


def main(argv=None):
    """-> 0, having printed the draw that `TAG [N] [--seed S] [--role ROLE]`
    asks for: the `N` shapes (default 1) a test tagged `TAG` draws at this
    run's seed (`--seed` for another), only shapes with a section of `ROLE`
    when given, each as its form id, setting and section roles."""
    ap = argparse.ArgumentParser(prog="catalog_draw.py")
    ap.add_argument("tag")
    ap.add_argument("n", nargs="?", type=int, default=1)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--role", default=None)
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    s = CL.seed() if a.seed is None else a.seed
    got = draw(a.n, a.tag, where=has_role(a.role) if a.role else None,
               seed_value=s)
    print(json.dumps({"seed": s, "tag": a.tag, "shapes": [
        {"id": c.get("id"), "variant": c.get("variant"), "roles": roles(c)}
        for c in got]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
