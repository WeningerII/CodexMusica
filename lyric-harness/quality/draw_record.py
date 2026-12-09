"""Record every draw a test file makes from `corpus_lines`, as hashes, so two
versions of the drawing tool can be shown to draw the same lines.

WHY. A change to `corpus_lines.py` must not move a line any converted test
draws. A pinned digest in a test would only say "something moved"; this
script says which file, which draw and which seed, and it is run on both
versions of the tool, so the comparison is between two runs and not against
a number somebody typed.

WHAT IS RECORDED. The test file is run once, in this process, with every
draw function wrapped: `draw`, `draw_pairs`, `draw_words`,
`draw_word_pairs`, `nonword`, `runs` and `draw_keyed_pairs` (`lines` calls
`draw` and `run` calls `runs`; a tool that has not got one of these is
wrapped without it). For each call the record holds the function, the tag,
the count and the plain arguments, and a hash of what was drawn. A CALL
THAT IS REFUSED IS RECORDED TOO, as the class of the error and a hash of
its message, and the error is then raised as it was. Then the same call,
with the same filter object the test passed, is made again at each seed of
`--seeds` (1 to 25 unless said), and each of those draws or refusals is
hashed too. Each record also holds the sha256 of the `corpus_lines.py` it
wrapped, and the compare prints both, so two recordings of one version of
the tool cannot pass for a before and an after.

NO DRAWN TEXT IS WRITTEN. What is drawn is written as a hash. A tag is a
name its test gives a draw, and is written as given where the test file
writes it out. Some tests build a tag when they run, a few of them from a
drawn word: any part of a tag (between `/`) that is not written in the
test file or the helper modules, as a string or as a name, and is not a
number, is written as a hash in angle brackets.

WHAT IT DOES NOT SHOW, AND WHAT COVERS THAT. A draw the test file reaches
only at another seed (a fall-back taken when a first draw does not fit) is
not made in this run, so it is not recorded. `--unreached` lists the draw
tags written in the files that the records never drew, with file and row,
and draws each once at every seed. `--table` makes a fixed list of direct
calls that no test has to make, so every parameter is used with a value
that is not its default. A draw made in a child process is not seen; the
command line (`drawn`, `main`) is compared by `--cli`.

THE REPEATS DO NOT DISTURB THE RUN. Each repeat passes its seed as
`seed_value`; a draw builds its own `random.Random` from (seed, tag) and
never touches the shared generator; the pools remembered during the
repeats are dropped when they end; and the tool's own caches hold what the
files say, whoever fills them first. `--seeds=none` records the run with
no repeats, to compare with.

A TEST WHOSE DRAWS CHANGE FROM RUN TO RUN shows up here as a difference
between two runs of the same code. One cause is a list built by walking a
set of strings: its order follows Python's hash seed, which is new in each
process. Record such a file with `PYTHONHASHSEED=0` on both sides to
compare the tool, and report the test.

USE.
    python3 quality/draw_record.py quality/test_x.py > x.json
    python3 quality/draw_record.py --out=DIR quality/test_x.py library/test_y.py
    python3 quality/draw_record.py --cli > cli.json
    python3 quality/draw_record.py --table > table.json
    python3 quality/draw_record.py --unreached=DIR FILE [FILE...] > unreached.json
    python3 quality/draw_record.py --compare before.json after.json
    python3 quality/draw_record.py --compare BEFORE_DIR AFTER_DIR
`--unreached=DIR` reads the records in DIR to learn which tags were drawn;
give it the same DIR before and after, so both sides draw the same list.

THE COMPARE ENDS ONE OF THREE WAYS: every draw the same (exit 0); a
difference, which is also a call made on one side only, a different number
of calls, or records made at different seeds (exit 1); or NOTHING WAS
COMPARED, because neither side holds a draw (exit 2 for two records; a
directory compare counts such records apart and never calls them the
same).
"""

import ast
import collections
import contextlib
import hashlib
import importlib
import io
import json
import os
import runpy
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WRAPPED = ("draw", "draw_pairs", "draw_words", "draw_word_pairs", "nonword",
           "runs", "draw_keyed_pairs")
#: The pool builders a draw calls with its filter. While one call is
#: repeated at the other seeds they are remembered, since a pool does not
#: depend on the seed and building it is most of a draw's time.
POOLS = ("pool", "_pairable", "_word_pool")

#: Modules the test files draw through; their tags are read as well.
HELPERS = ("quality/fixtures/drawn_blueprints.py",
           "quality/schema_witnesses.py", "quality/phrase_commonplace.py",
           "quality/fold_series.py")

#: The command-line draws compared by `--cli`: one of each kind the
#: JavaScript tests ask for.
CLI = (
    ["--n=3", "--tag=record/lines"],
    ["--n=3", "--tag=record/filtered", "--words=4-8", "--letters",
     "--readable", "--max-chars=60"],
    ["--n=2", "--tag=record/plain", "--plain", "--keyed", "--syllables=6-10"],
    ["--n=3", "--tag=record/pairs", "--pairs=rhyme", "--spread",
     "--unlike-spelling"],
    ["--n=3", "--tag=record/assonance", "--pairs=assonance"],
    ["--n=4", "--tag=record/words", "--word-list"],
    ["--n=3", "--tag=record/word-pairs", "--word-pairs=rhyme",
     "--like-spelling"],
    ["--n=3", "--tag=record/none", "--word-pairs=none"],
    ["--n=3", "--tag=record/alliteration", "--word-pairs=alliteration"],
    ["--n=1", "--tag=record/nonwords", "--nonwords=3"],
)


def _hash(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=repr)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _plain(value):
    """An argument as the record holds it: a filter is a function, and only
    that it was passed is recorded."""
    if callable(value):
        return "<filter>"
    return value if isinstance(value, (str, int, float, bool, type(None))) \
        else repr(value)


def _seed_names(fn):
    code = fn.__code__
    return code.co_varnames[:code.co_argcount + code.co_kwonlyargcount]


def tool_sha256():
    """-> the sha256 of the `corpus_lines.py` this script wraps."""
    with open(os.path.join(HERE, "corpus_lines.py"), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def written_text(paths):
    """-> what the files write out that a tag may be made of: every string
    and every part of one between `/`, and every name (a function, a class,
    a variable, an attribute)."""
    known = set()
    for path in paths:
        full = path if os.path.isabs(path) else os.path.join(ROOT, path)
        try:
            with open(full, encoding="utf-8") as f:
                tree = ast.parse(f.read())
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                known.add(node.value)
                known.update(node.value.split("/"))
            elif isinstance(node, ast.Name):
                known.add(node.id)
            elif isinstance(node, ast.Attribute):
                known.add(node.attr)
            elif isinstance(node, (ast.FunctionDef, ast.ClassDef,
                                   ast.AsyncFunctionDef)):
                known.add(node.name)
    return known


def _tag(tag, known):
    """A tag as the record holds it (`known` None: as given)."""
    if known is None or not isinstance(tag, str) or tag in known:
        return tag
    return "/".join(part if part in known or part.isdigit()
                    else "<" + _hash(part)[:8] + ">"
                    for part in tag.split("/"))


def _refusal(error):
    """A refused draw as the record holds it: the error's class and a hash
    of its message."""
    return f"raises {type(error).__name__} {_hash(str(error))}"


def _modules():
    """The tool, under both names test files import it by: each name is a
    module of its own with its own caches."""
    out = []
    for name in ("quality.corpus_lines", "corpus_lines"):
        out.append(importlib.import_module(name))
    return out


def install(seeds, calls, known=None):
    """Wrap the draw functions of both modules; every outermost call is
    appended to `calls`, a refused one as well."""
    depth = [0]
    for module in _modules():
        memo = [None]

        def remembered(orig, memo=memo):
            def pool_fn(*args, **kwargs):
                if memo[0] is None:
                    return orig(*args, **kwargs)
                key = (orig.__name__,) + tuple(
                    id(a) if callable(a) else a for a in args) + tuple(
                    sorted((k, id(v) if callable(v) else v)
                           for k, v in kwargs.items()))
                if key not in memo[0]:
                    memo[0][key] = orig(*args, **kwargs)
                return memo[0][key]
            pool_fn.__name__ = orig.__name__
            return pool_fn

        for name in POOLS:
            setattr(module, name, remembered(getattr(module, name)))

        def recorded(name, orig, memo=memo, module=module):
            names = _seed_names(orig)

            def draw_fn(*args, **kwargs):
                if depth[0]:
                    return orig(*args, **kwargs)
                depth[0] += 1
                try:
                    bound = dict(zip(names, args), **kwargs)
                    result = error = None
                    try:
                        result = orig(*args, **kwargs)
                    except Exception as e:      # recorded, then raised again
                        error = e
                    plain = {k: _plain(v) for k, v in bound.items()}
                    if "tag" in plain:
                        plain["tag"] = _tag(plain["tag"], known)
                    entry = {"fn": name, "module": module.__name__,
                             "args": plain, "seed": module.seed(),
                             "drawn": (_hash(result) if error is None
                                       else _refusal(error))}
                    if bound.get("seed_value") is None:
                        rest = {k: v for k, v in bound.items()
                                if k != "seed_value"}
                        memo[0] = {}
                        try:
                            entry["at_seeds"] = {}
                            for s in seeds:
                                try:
                                    again = orig(**rest, seed_value=s)
                                    entry["at_seeds"][str(s)] = _hash(again)
                                except Exception as e:
                                    entry["at_seeds"][str(s)] = _refusal(e)
                        finally:
                            memo[0] = None
                    calls.append(entry)
                    if error is not None:
                        raise error
                    return result
                finally:
                    depth[0] -= 1
            draw_fn.__name__ = name
            draw_fn.__doc__ = orig.__doc__
            return draw_fn

        for name in WRAPPED:
            if hasattr(module, name):   # an older tool has fewer draws
                setattr(module, name, recorded(name, getattr(module, name)))


def run_suite(path):
    """Run one test file as its own command would: a file with a
    `__main__` block as a script, any other as a unittest module. -> how
    it ended."""
    path = os.path.abspath(path)
    with open(path, encoding="utf-8") as f:
        script = "__main__" in f.read()
    sink = io.StringIO()
    # A test file's child processes print to the process's own output,
    # past `redirect_stdout`; that output is sent nowhere while the file
    # runs, so the record is all this script prints.
    sys.__stdout__.flush()
    kept, null = os.dup(1), os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    try:
        return _run_suite(path, script, sink)
    finally:
        sys.__stdout__.flush()
        os.dup2(kept, 1)
        os.close(kept)
        os.close(null)


def _run_suite(path, script, sink):
    with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        try:
            if script:
                sys.argv = [path]
                sys.path.insert(0, os.path.dirname(path))
                runpy.run_path(path, run_name="__main__")
                return "ran to its end"
            dotted = os.path.relpath(path, ROOT)[:-3].replace(os.sep, ".")
            program = unittest.main(module=dotted, argv=[path], exit=False)
            result = program.result
            return (f"{result.testsRun} tests, {len(result.failures)} "
                    f"failures, {len(result.errors)} errors")
        except SystemExit as e:
            return f"exit {e.code}"


def record(path, seeds):
    os.chdir(ROOT)
    for entry in (ROOT, HERE):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    calls = []
    install(seeds, calls, written_text([os.path.abspath(path), *HELPERS]))
    ended = run_suite(path)
    return {"suite": os.path.relpath(os.path.abspath(path), ROOT),
            "tool_sha256": tool_sha256(),
            "ended": ended, "seeds": list(seeds), "calls": calls,
            "digest": _hash(calls)}


def _recorded(name, seeds, body):
    """-> a record of the draws `body(module)` makes through the wrapped
    functions, in a test file's record's shape."""
    os.chdir(ROOT)
    for entry in (ROOT, HERE):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    calls = []
    install(seeds, calls)
    extra = body(importlib.import_module("quality.corpus_lines")) or {}
    return dict({"suite": name, "tool_sha256": tool_sha256(),
                 "ended": "ran to its end",
                 "seeds": list(seeds), "calls": calls,
                 "digest": _hash(calls)}, **extra)


def _refusable(call):
    """Make one call of the table. A refusal is a result too: the wrapper
    records it, and its class is returned for the table's own list."""
    try:
        call()
        return None
    except Exception as e:
        return type(e).__name__


def record_table(seeds):
    """A fixed list of direct calls, made on both versions of the tool
    whatever the tests happen to pass: each parameter of each draw is used
    with a value that is not its default, and what `collection` and `pool`
    read is counted."""
    def body(CL):
        first = set(CL.collection()[0][1])
        narrow = lambda line: line in first          # noqa: E731
        short = lambda word: len(word) <= 5          # noqa: E731
        refused = {}
        table = [
            ("draw, no filter", lambda: CL.draw(3, "table/draw")),
            ("draw, where=None by name",
             lambda: CL.draw(2, "table/none", where=None)),
            ("draw, one file's lines, floor 1",
             lambda: CL.draw(2, "table/narrow", narrow, min_files=1)),
            ("draw, one file's lines, default floor (refused)",
             lambda: CL.draw(2, "table/narrow-refused", narrow)),
            ("lines", lambda: CL.lines(4, "table/lines")),
            ("lines, filtered", lambda: CL.lines(
                3, "table/filtered", CL.filter_from(
                    words="4-8", max_chars=60, letters=True,
                    is_readable=True))),
            ("lines, plain keyed syllables", lambda: CL.lines(
                3, "table/plain", CL.filter_from(
                    plain=True, keyed=True, syllable_span="6-10"))),
            ("nonword", lambda: CL.nonword("table/nonword")),
            ("nonword, length 3",
             lambda: CL.nonword("table/nonword3", length=3)),
            ("nonword, length 8",
             lambda: CL.nonword("table/nonword8", length=8)),
            ("words", lambda: CL.draw_words(5, "table/words")),
            ("words, filtered, floor 10", lambda: CL.draw_words(
                4, "table/words-short", short, min_files=10)),
        ]
        for relation in ("rhyme", "assonance"):
            table += [
                (f"pairs {relation}", lambda r=relation: CL.draw_pairs(
                    3, f"table/pairs/{r}", r)),
                (f"pairs {relation}, spread, unlike spelling",
                 lambda r=relation: CL.draw_pairs(
                     3, f"table/pairs-spread/{r}", r, spread=True,
                     unlike_spelling=True)),
                (f"pairs {relation}, filtered, floor 20",
                 lambda r=relation: CL.draw_pairs(
                     2, f"table/pairs-where/{r}", r,
                     CL.filter_from(words="4-9"), min_files=20)),
            ]
        table.append(("pairs rhyme, like spelling", lambda: CL.draw_pairs(
            3, "table/pairs-like", "rhyme", like_spelling=True)))
        for relation in ("rhyme", "assonance", "none", "alliteration"):
            table += [
                (f"word pairs {relation}",
                 lambda r=relation: CL.draw_word_pairs(
                     3, f"table/word-pairs/{r}", r)),
                (f"word pairs {relation}, filtered, floor 10",
                 lambda r=relation: CL.draw_word_pairs(
                     2, f"table/word-pairs-where/{r}", r, short,
                     min_files=10)),
            ]
        table += [
            ("word pairs rhyme, spread, unlike spelling",
             lambda: CL.draw_word_pairs(
                 3, "table/word-pairs-spread", "rhyme", spread=True,
                 unlike_spelling=True)),
            ("word pairs assonance, spread", lambda: CL.draw_word_pairs(
                3, "table/word-pairs-spread-a", "assonance", spread=True)),
            ("word pairs rhyme, like spelling", lambda: CL.draw_word_pairs(
                3, "table/word-pairs-like", "rhyme", like_spelling=True)),
        ]
        for name, call in table:
            got = _refusable(call)
            if got:
                refused[name] = got
        pool = CL.pool(None)
        return {"rows": [name for name, _ in table], "refused": refused,
                "counts": {
                    "collection files": len(CL.collection()),
                    "collection lines": sum(len(ls) for _, ls
                                            in CL.collection()),
                    "pool(None) files": len(pool),
                    "pool(None) lines": sum(map(len, pool.values())),
                    "collection": _hash([(n, list(ls)) for n, ls
                                         in CL.collection()])}}
    return _recorded("fixed table", seeds, body)


#: How each draw is called in a test: the function's name, and where its
#: tag stands among the positional arguments.
TAGGED = {"draw": 1, "lines": 1, "draw_pairs": 1, "draw_words": 1,
          "draw_word_pairs": 1, "nonword": 0, "runs": 2, "run": 1,
          "draw_keyed_pairs": 1}


def written_tags(path):
    """-> ([(row, function, tag, language)], [(row, function)]): the draws
    in one file whose tag is written out (with the language, when that is
    written out too), and the draws whose tag is built when the file runs
    (those cannot be listed)."""
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    plain, built = [], []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in TAGGED):
            continue
        at = TAGGED[node.func.attr]
        tag = (node.args[at] if len(node.args) > at else next(
            (k.value for k in node.keywords if k.arg == "tag"), None))
        if tag is None:
            continue    # another object's method of the same name
        language = next((k.value.value for k in node.keywords
                         if k.arg == "language"
                         and isinstance(k.value, ast.Constant)), None)
        if isinstance(tag, ast.Constant) and isinstance(tag.value, str):
            plain.append((node.lineno, node.func.attr, tag.value, language))
        else:
            built.append((node.lineno, node.func.attr))
    return plain, built


def record_unreached(directory, files, seeds):
    """The tags written in `files` (and the helper modules) that no record
    in `directory` drew, each drawn once at every seed: by the function it
    is written with, for 2 items (a run: one run of 2 lines), in the
    language written with it, with no filter. The test's own filter cannot
    be rebuilt outside the test; what this shows is that the function
    draws the same for that tag. A keyed pair needs the test's own key and
    is listed, not drawn."""
    drawn = set()
    for name in sorted(os.listdir(directory)):
        if name.endswith(".json") and not name.startswith("_"):
            with open(os.path.join(directory, name), encoding="utf-8") as f:
                for call in json.load(f).get("calls", []):
                    drawn.add(call["args"].get("tag"))
    unreached, built = [], []
    for path in list(files) + [h for h in HELPERS if h not in files]:
        plain, made = written_tags(path)
        unreached += [{"file": path, "row": row, "fn": fn, "tag": tag,
                       **({"language": language} if language else {})}
                      for row, fn, tag, language in plain if tag not in drawn]
        built += [{"file": path, "row": row, "fn": fn} for row, fn in made]

    def body(CL):
        refused, listed = {}, []
        for item in unreached:
            fn = {"lines": "draw", "run": "runs"}.get(item["fn"], item["fn"])
            where = f"{item['file']}:{item['row']}"
            language = ({"language": item["language"]}
                        if item.get("language") else {})
            if fn == "draw_keyed_pairs" or not hasattr(CL, fn):
                listed.append(where)
                continue
            call = ((lambda: CL.nonword(item["tag"])) if fn == "nonword"
                    else (lambda: CL.runs(1, 2, item["tag"], **language))
                    if fn == "runs"
                    else (lambda: getattr(CL, fn)(2, item["tag"],
                                                  **language)))
            got = _refusable(call)
            if got:
                refused[where] = got
        return {"unreached": unreached, "refused": refused,
                "listed_not_drawn": listed, "built_at_run_time": built}
    return _recorded("tags never drawn", seeds, body)


def record_cli(seeds):
    """The command line's draws at each seed, by the batch command the
    JavaScript tests use."""
    out = {}
    tool = os.path.join(HERE, "corpus_lines.py")
    for s in ["default"] + [str(s) for s in seeds]:
        env = dict(os.environ)
        env.pop("LYRIC_DRAW_SEED", None)
        if s != "default":
            env["LYRIC_DRAW_SEED"] = s
        done = subprocess.run([sys.executable, tool, "--batch"],
                              input=json.dumps(CLI), text=True, env=env,
                              capture_output=True, check=True)
        out[s] = [_hash(one) for one in json.loads(done.stdout)]
    return {"suite": "command line", "tool_sha256": tool_sha256(),
            "flags": CLI, "at_seeds": out, "digest": _hash(out)}


def _counts(record):
    """-> ({function: calls}, the number of different tags) of a record."""
    calls = record.get("calls", [])
    return (dict(collections.Counter(c["fn"] for c in calls)),
            len({c["args"].get("tag") for c in calls}))


def _keyed(record):
    """-> {(function, tag, which call of that function and tag): call}."""
    seen, out = collections.Counter(), {}
    for call in record.get("calls", []):
        key = (call["fn"], call["args"].get("tag"))
        out[key + (seen[key],)] = call
        seen[key] += 1
    return out


def _tools(a, b):
    """-> one line saying which `corpus_lines.py` each record was made
    with."""
    x, y = a.get("tool_sha256"), b.get("tool_sha256")
    if not x or not y:
        return "tool: not recorded on " + (
            "either side" if not x and not y else
            "the before side" if not x else "the after side")
    if x == y:
        return (f"tool: {x[:12]} ON BOTH SIDES. These are two recordings of "
                f"one corpus_lines.py, not a before and an after")
    return f"tool: {x[:12]} before, {y[:12]} after"


def compare(before, after):
    """-> (the differences between two records, as lines of text; how many
    draws were compared; one line on the tool each was made with). A call
    made on one side only, a different number of calls of a function, and
    records made at different seeds are differences: a draw that stops
    being made must not read as no difference."""
    with open(before, encoding="utf-8") as f:
        a = json.load(f)
    with open(after, encoding="utf-8") as f:
        b = json.load(f)
    out = []
    if a["suite"] != b["suite"]:
        out.append(f"different suites: {a['suite']} and {b['suite']}")
    if "calls" not in a:
        if set(a["at_seeds"]) != set(b["at_seeds"]):
            out.append("command line: recorded at different seeds: "
                       f"{sorted(a['at_seeds'])} before, "
                       f"{sorted(b['at_seeds'])} after")
        for s, hashes in a["at_seeds"].items():
            if s in b["at_seeds"] and hashes != b["at_seeds"][s]:
                out.append(f"command line, seed {s}: draws differ")
        return out, sum(len(h) for h in a["at_seeds"].values()), _tools(a, b)
    if a["ended"] != b["ended"]:
        out.append(f"ended differently: {a['ended']!r} and {b['ended']!r}")
    if a["seeds"] != b["seeds"]:
        out.append(f"recorded at different seeds: {a['seeds']} before, "
                   f"{b['seeds']} after")
    for extra in ("counts", "refused", "rows", "unreached",
                  "listed_not_drawn", "built_at_run_time"):
        if a.get(extra) != b.get(extra):
            out.append(f"{extra} differ: {a.get(extra)!r} before, "
                       f"{b.get(extra)!r} after")
    (calls_a, tags_a), (calls_b, tags_b) = _counts(a), _counts(b)
    for fn in sorted(set(calls_a) | set(calls_b)):
        if calls_a.get(fn, 0) != calls_b.get(fn, 0):
            out.append(f"{fn}: {calls_a.get(fn, 0)} calls before, "
                       f"{calls_b.get(fn, 0)} after")
    if tags_a != tags_b:
        out.append(f"{tags_a} different tags before, {tags_b} after")
    keyed_a, keyed_b = _keyed(a), _keyed(b)
    for key in sorted(set(keyed_a) ^ set(keyed_b), key=repr):
        side = "before" if key in keyed_a else "after"
        out.append(f"{key[0]} {key[1]!r}, call {key[2]}: made {side} only")
    if [c["fn"] for c in a["calls"]] != [c["fn"] for c in b["calls"]] or [
            c["args"].get("tag") for c in a["calls"]] != [
            c["args"].get("tag") for c in b["calls"]]:
        out.append("the draws were made in a different order")
    both = sorted(set(keyed_a) & set(keyed_b), key=repr)
    for key in both:
        x, y = keyed_a[key], keyed_b[key]
        where = f"{key[0]} {key[1]!r}, call {key[2]}"
        if x["args"] != y["args"]:
            out.append(f"{where}: different arguments after")
        elif x["drawn"] != y["drawn"]:
            out.append(f"{where}: differs at the run's seed")
        elif x.get("at_seeds") != y.get("at_seeds"):
            seeds = sorted(set(x.get("at_seeds", {}))
                           | set(y.get("at_seeds", {})), key=int)
            moved = [s for s in seeds if x.get("at_seeds", {}).get(s)
                     != y.get("at_seeds", {}).get(s)]
            out.append(f"{where}: differs at seed(s) {', '.join(moved)}")
    return out, len(both), _tools(a, b)


def compare_directories(before, after):
    """Compare every record of two directories. -> (lines of text, the
    number of records that differ or are on one side only, the number in
    which a draw was compared)."""
    names = sorted({n for d in (before, after) for n in os.listdir(d)
                    if n.endswith(".json")})
    out, wrong, empty, calls, tools = [], 0, 0, collections.Counter(), set()
    for name in names:
        x, y = os.path.join(before, name), os.path.join(after, name)
        if not (os.path.isfile(x) and os.path.isfile(y)):
            wrong += 1
            out.append(f"{name}: on one side only")
            continue
        found, compared, tool = compare(x, y)
        tools.add(tool)
        with open(x, encoding="utf-8") as f:
            record = json.load(f)
        per, tags = _counts(record)
        calls.update(per)
        if found:
            wrong += 1
            out += [f"{name}: {line}" for line in found]
        elif not compared:
            empty += 1
            out.append(f"{name}: NOTHING COMPARED (no draw on either side)")
        else:
            out.append(f"{name}: the same ({compared} draws"
                       + (f", {tags} tags)" if "calls" in record else ")"))
    out += sorted(tools)
    out.append(f"{len(names)} records: {len(names) - wrong - empty} the "
               f"same, {wrong} differ, {empty} hold no draw; draws "
               f"compared: " + (", ".join(
                   f"{fn} {n}" for fn, n in sorted(calls.items())) or "none"))
    return out, wrong, len(names) - wrong - empty


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    seeds, out_dir, unreached = range(1, 26), None, None
    for a in list(argv):
        if a.startswith("--seeds="):
            lo, _, hi = a.split("=", 1)[1].partition("-")
            seeds = (range(0) if lo == "none"
                     else range(int(lo), int(hi or lo) + 1))
        elif a.startswith("--out="):
            out_dir = a.split("=", 1)[1]
        elif a.startswith("--unreached="):
            unreached = a.split("=", 1)[1]
        else:
            continue
        argv.remove(a)
    if argv[:1] == ["--compare"] and len(argv) == 3:
        if os.path.isdir(argv[1]):
            found, wrong, same = compare_directories(argv[1], argv[2])
            print("\n".join(found))
            return 1 if wrong else 0 if same else 2
        found, compared, tool = compare(argv[1], argv[2])
        print(tool)
        if found:
            print("\n".join(found))
            return 1
        if not compared:
            print("NOTHING WAS COMPARED: neither record holds a draw")
            return 2
        print(f"every recorded draw is the same ({compared} compared)")
        return 0
    if argv == ["--cli"]:
        print(json.dumps(record_cli(seeds), indent=1))
        return 0
    if argv == ["--table"]:
        sys.__stdout__.write(json.dumps(record_table(seeds), indent=1) + "\n")
        return 0
    if not argv or any(a.startswith("-") for a in argv):
        print(__doc__.split("USE.")[1], file=sys.stderr)
        return 2
    if unreached:
        sys.__stdout__.write(json.dumps(
            record_unreached(unreached, argv, seeds), indent=1) + "\n")
        return 0
    if out_dir:
        # One process for each file: a test file's module state, and the
        # tool's caches, are its own.
        os.makedirs(out_dir, exist_ok=True)
        spec = "none" if not len(seeds) else f"{seeds[0]}-{seeds[-1]}"
        for path in argv:
            name = os.path.relpath(os.path.abspath(path), ROOT)
            name = name[:-3].replace(os.sep, "_") + ".json"
            with open(os.path.join(out_dir, name), "w",
                      encoding="utf-8") as f:
                done = subprocess.run(
                    [sys.executable, os.path.abspath(__file__),
                     f"--seeds={spec}", path], stdout=f)
            print(f"{path}: {'recorded' if not done.returncode else 'FAILED'}")
        return 0
    if len(argv) != 1:
        print(__doc__.split("USE.")[1], file=sys.stderr)
        return 2
    out = record(argv[0], seeds)
    sys.__stdout__.write(json.dumps(out, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
