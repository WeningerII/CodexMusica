"""Catalog facts and the planner's seeded order for a request with no named shape.

A SETTING WITH MORE THAN ONE COUNT PATH HAS ITS COUNTS DRAWN BY THE PLAN'S
OWN SEED (owner's ruling, 2026-12-14: anything not given is drawn by seed).
The table is read once per length; for such a variant it lists the settings
the connector used to offer (a fixed sample and the first vector fitted to
the length), only so `order`'s stream is what it was. When the planner tries
one, `drawn_counts` replaces its counts with those drawn by the plan's seed
(`countsDrawsAt` in `mcp/lyric_form.js`, the connector's own draw), through
one `node` kept for the process.
"""
import atexit
import json
import os
import random
import select
import subprocess
import time

__all__ = ["table", "forms", "order", "drawn_counts", "CountDrawUnread"]

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
_FORM_MODULE = os.path.join(_ROOT, "mcp", "lyric_form.js")
_TABLE = None

_TABLES = {}
_PREVIOUS = {}
#: lines -> the (form id, variant) pairs whose counts each plan draws.
_DEFERRED = {}
#: One `node` for the catalog table and the per-seed count draws, kept for
#: the process (one launch builds the catalog's settings; each answer after
#: it is cheap). A forked
#: child starts its own, since a pipe cannot be shared.
_SERVE = (
    "const m = await import(process.argv[1]);"
    "const rl = (await import('node:readline')).createInterface("
    "{ input: process.stdin });"
    "for await (const line of rl) {"
    " const ask = JSON.parse(line);"
    " let answer;"
    " if ('table' in ask) {"
    "  const previous = [];"
    "  const deferred = [];"
    "  const all = await m.automaticFormCandidates("
    "{ lines: ask.table }, previous, deferred);"
    "  answer = [all, previous, deferred];"
    " } else answer = await m.countsDrawsAt(ask);"
    " process.stdout.write(JSON.stringify(answer) + '\\n');"
    "}"
)
_SERVER = None
_SERVER_PID = None
#: (lines, seed, limits, id, variant) -> (contracts, record)
_DRAWS = {}


def _stop(server):
    """Close the draw's `node` at exit (it ends when its input closes)."""
    if os.getpid() != _SERVER_PID:
        return
    try:
        server.stdin.close()
        server.wait(timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        server.kill()
    if server.stdout:
        server.stdout.close()


#: How long one answer may take before the child counts as gone, when the
#: call has no deadline of its own (a run from the command line): the bound
#: the table read had when it ran a `node` of its own (a 300-second
#: timeout); a table read is the longest answer the child gives, and a count
#: draw is a small part of one. A call through the connector carries its
#: deadline (`LYRIC_REQUEST_DEADLINE_MS`), and `_answer_end` keeps both
#: tries inside it, a reserve before it.
_ANSWER_SECONDS = 300


def _answer_end():
    """-> the monotonic time by which every try of one `_ask` must have its
    answer, or None when the call has no deadline (each try then waits
    `_ANSWER_SECONDS`). Worked out ONCE per `_ask`, so the second try keeps
    the first one's reserve: the time left before the call's deadline
    (`LYRIC_REQUEST_DEADLINE_MS`, the time the connector cuts the call),
    less a reserve for stopping the child and delivering the refusal. The
    reserve is the one the connector keeps before a deadline
    (mcp/python_bridge.js: 5% of what is left, at most one second), so with
    a real call's time left the tries end one second before the cut."""
    raw = os.environ.get("LYRIC_REQUEST_DEADLINE_MS")
    try:
        left = float(raw) / 1000 - time.time()
    except (TypeError, ValueError):
        return None
    if left != left:  # NaN
        return None
    reserve = min(1.0, max(0.0, left * 0.05))
    return time.monotonic() + max(0.0, left - reserve)


def _wait_seconds(end):
    """-> how long the next try may wait for its answer: `_ANSWER_SECONDS`,
    and never past `end` (`_answer_end`) when the call has a deadline."""
    if end is None:
        return _ANSWER_SECONDS
    return max(0.0, min(_ANSWER_SECONDS, end - time.monotonic()))


def _start():
    global _SERVER, _SERVER_PID
    _SERVER = subprocess.Popen(
        ["node", "--input-type=module", "-e", _SERVE,
         "file://" + _FORM_MODULE],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    _SERVER_PID = os.getpid()
    atexit.register(_stop, _SERVER)


def _drop():
    """Forget the child, killing it if it is still there."""
    global _SERVER
    server, _SERVER = _SERVER, None
    if server is not None and server.poll() is None:
        try:
            server.kill()
            server.wait(timeout=_ANSWER_SECONDS)
        except (OSError, subprocess.TimeoutExpired):
            pass


class CountDrawUnread(RuntimeError):
    """The `node` child gave no answer. The planner refuses the request
    with this text, which names the next call; this module imports nothing
    from quality, so the planner does the refusing."""


def _ask(request):
    """-> `countsDrawsAt`'s answer to `request`.

    A child that has died since the last draw is started again once, so two
    tries: the first may meet the dead child, the second meets a fresh one.
    When neither answers before `_answer_end()`, or `node` cannot start,
    the plan is REFUSED (`CountDrawUnread`, which the planner turns into
    its refusal of kind "repeat", whose scope names the next call), never a
    traceback (owner's ruling, 2026-12-14: every stop ends in a call, at
    exit 0). Passing over
    the shapes whose counts are drawn would tilt the draw toward the others,
    so the whole request is refused and sent again."""
    line = json.dumps(request) + "\n"
    end = _answer_end()
    waited = 0.0
    why = "it did not answer"
    for _attempt in (0, 1):
        try:
            if _SERVER is None or _SERVER_PID != os.getpid() \
                    or _SERVER.poll() is not None:
                _start()
            _SERVER.stdin.write(line)
            _SERVER.stdin.flush()
            wait = _wait_seconds(end)
            waited += wait
            ready, _, _ = select.select([_SERVER.stdout], [], [], wait)
            answer = _SERVER.stdout.readline() if ready else ""
            if answer:
                return json.loads(answer)
            why = ("it did not answer within "
                   f"{waited:.3g} seconds" if not ready
                   else "it stopped without answering")
        except FileNotFoundError:
            why = "`node` could not be started"
        except (BrokenPipeError, OSError, ValueError) as exc:
            why = f"it failed ({type(exc).__name__})"
        _drop()
    raise CountDrawUnread(
        f"the count draw in mcp/lyric_form.js could not be read: {why}. "
        "Nothing was planned, and nothing was decided about the seed or "
        "the request.")


def table(lines=None):
    """-> every catalog setting, or with `lines` every setting that fits
    that many lines, sorted by (form id, variant, contract)."""
    if lines is not None:
        lines = int(lines)
    if lines not in _TABLES:
        # The same `node` that answers the count draws, so the catalog's
        # settings are built once per process, not once for the table and
        # again for the draws.
        rows, previous, deferred = _ask({"table": lines})
        _DEFERRED[lines] = {(name, variant) for name, variant in deferred}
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


def drawn_counts(contract, seed, lines=None, limits=None):
    """-> (the settings to plan, in the order they were drawn; the count
    draw's record or None).

    A setting of a variant with more than one count path comes back as the
    ready settings its counts drew by `seed` (fitted to `lines` when given),
    up to the draw's own limit; the planner takes the first that plans, and
    the record says how they were drawn. `limits`, a request's own bounds
    ({"maxLines": n, "maxSections": m}, either may be absent), narrows the
    range each count is drawn over. When no vector is drawn at this seed
    the list is empty. Any other setting comes back alone, as it is."""
    if lines is not None:
        lines = int(lines)
    table(lines)
    variant = (contract["id"], contract.get("variant", 0))
    if variant not in _DEFERRED[lines]:
        return [contract], None
    limits = {k: int(v) for k, v in (limits or {}).items() if v is not None}
    key = (lines, str(seed), tuple(sorted(limits.items()))) + variant
    if key not in _DRAWS:
        request = {"lines": lines, "seed": str(seed), "variants": [list(variant)]}
        if limits:
            request["limits"] = limits
        answer, = _ask(request)
        _DRAWS[key] = (answer.get("contracts") or [], answer.get("drawn") or {})
    drawn, record = _DRAWS[key]
    return list(drawn), dict(record, drawn=bool(drawn))
