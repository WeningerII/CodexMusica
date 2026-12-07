#!/usr/bin/env python3
"""Regressions for the phonology REGISTRY, whatever languages it holds.

Two sections, and neither reads a word or a line of any language: every
registered module is registered under the name it declares and declares what
it reads (section 11), and no module but `eng` consults the English resource,
checked over the registry itself rather than a hand-written list (section 12).
Both walk `eng` with the rest.

The language sections that stood here (Finnish, Somali, Middle Chinese and
Welsh) were deleted on 7 Dec 2026 by the owner's ruling that the tests of the
non-English readers go. Their section numbers are not reused.

Run: python3 quality/test_phonology.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from quality.phonology import declared, get  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def test_every_module_declares_itself():
    print("\n11. every phonology declares what it reads and what it is")
    # Not a fixed count. A hardcoded set fails the moment a language is added,
    # which trains whoever adds one to edit the assertion rather than read it
    # -- and the assertion that matters is not HOW MANY are registered but that
    # each is registered under its own declared name. A module registered under
    # a copy-pasted key is reachable as the wrong language, which is the exact
    # failure this whole layer exists to prevent.
    check("the four originally unblocked languages are still registered",
          {"fin", "som", "ltc", "cym"} <= set(declared()), str(declared()))
    for lang in declared():
        check(f"{lang} is registered under the name it declares",
              get(lang).language == lang,
              f"registry key {lang!r} vs declared {get(lang).language!r}")
    for lang in declared():
        d = get(lang).declaration()
        for k in ("notation", "grid_unit", "prominence_rule", "relation",
                  "source"):
            check(f"{lang} declares {k}", bool(d.get(k)) and d[k] != "unset",
                  f"{k}: {str(d.get(k))[:70]}" if k == "grid_unit" else "")


def test_no_module_consults_english():
    print("\n12. nothing here falls back to English")
    import ast
    import importlib
    import inspect

    # Iterate the REGISTRY, not a hand-written list. The list version had four
    # names in it and a fifth module was added without being checked -- the
    # test would have kept passing while the thing it exists to prevent walked
    # in beside it. Anything reachable through get() is tested here by
    # construction.
    mods_under_test = [importlib.import_module(f"quality.phonology.{lang}")
                       for lang in declared()]
    check("every REGISTERED module is checked, not a hardcoded list",
          {m.__name__.rsplit(".", 1)[-1] for m in mods_under_test}
          == set(declared()), str(declared()))
    # Parse the IMPORTS rather than grepping the source: cym.py's docstring
    # explains the CMUdict problem at length, and a substring test flagged the
    # explanation as the offence.
    for mod in mods_under_test:
        tree = ast.parse(inspect.getsource(mod))
        mods = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods.add(node.module.split(".")[0])
        # AMENDED 2026-08-10. This rule is about the EIGHT non-English cells
        # not silently falling back to CMUdict when their own rules run out --
        # the monoculture error the module was built to prevent. `eng` is the
        # ninth cell (MISSING F-1, now closed) and consulting CMUdict is its
        # entire job; exempting it by name keeps the rule sharp for the eight
        # it was written for, rather than deleting it.
        if mod.__name__.endswith(".eng"):
            check("eng DOES import the English resource, by declaration",
                  "lyric_harness" in mods,
                  "an explicitly declared eng is the opposite of a DEFAULT to "
                  "English: get('cym') cannot reach it (doctrine: registry)")
            continue
        check(f"{mod.__name__} imports no English resource",
              "lyric_harness" not in mods and "cmudict" not in mods,
              f"imports: {sorted(mods)}")



if __name__ == "__main__":
    for fn in (test_every_module_declares_itself,
               test_no_module_consults_english):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all phonology regressions pass")
