"""memo_scope.py -- ONE SONG'S MEMOS ARE ITS OWN (owner's ruling, 2026-12-14).

The warm worker (`mcp/worker.py`) keeps one Python process for many calls.
The process-wide memos below keep what earlier calls computed, and several
verbs print their counts: the pair memo's and the score/rank memos' hits and
misses, and the replay memo's "runs held: N of 4" and its hits. Before this
module, one song's call printed counts that added up every earlier song's
calls in the same process, and the replay memo held other songs' runs: what
one song did reached another song's output.

A call that belongs to a lyric session names its song (`LYRIC_MEMO_SCOPE`,
set by `mcp/python_bridge.js` from `mcp/song_scope.js`). For that call every
memo and tally listed in `MEMOS` is swapped for the song's own (fresh and
empty the first time; `lyric_harness.main` does this for each request), and
swapped back after, so the song's calls share
their own memos and see their own counts, and nothing else. A call with no
scope keeps the process's shared namespace, exactly as before. `forget`
deletes one song's memos (the session calls it when the song's final result
is delivered); a song idle for `IDLE_SECONDS` is deleted at the next call,
and at most `MAX_SCOPES` songs are held (the least recently used goes first:
a song that is deleted early only recomputes, it never reads another's).

The memos only hold what a deterministic function returned for the same key,
so the swap changes no grade, plan or draw: it changes what is held and what
the counts say.
"""
import importlib
import time
from collections import OrderedDict

IDLE_SECONDS = 60 * 60
MAX_SCOPES = 16

#: module -> the module-level memos and tallies one song owns. A name ending
#: in _TALLY is a counter dict: a fresh one keeps its keys at zero. Any other
#: is a container: a fresh one is an empty container of the same type.
MEMOS = {
    "quality.relations": ("_WVP_MEMO", "_RESOLVE_MEMO", "_PAIR_MEMO",
                          "_PAIR_MEMO_TALLY", "_EDGE_MEMO_TALLY"),
    "quality.revise": ("_FIELD_MEMO", "_FIELD_MEMO_TALLY", "_SCORE_MEMO",
                       "_SCORE_MEMO_TALLY", "_RANK_MEMO", "_RANK_MEMO_TALLY",
                       "_RIME_MEMO", "_RIME_READINGS_MEMO", "_END_PAIR_MEMO",
                       "_BOUND_TOKEN_MEMO"),
    "quality.replay_memo": ("_RUNS",),
}

#: scope -> {"at": last use (monotonic), "memos": {(module, name): object}}
_SCOPES = OrderedDict()
#: The shared namespace, held while a scoped call runs: {(module, name): object}
_SHARED = None
_ACTIVE = None


def _fresh(value, name):
    if name.endswith("_TALLY"):
        return {k: 0 for k in value}
    return type(value)()


def _modules():
    return {name: importlib.import_module(name) for name in MEMOS}


def _drop_idle(now):
    for scope in [s for s, v in _SCOPES.items() if now - v["at"] > IDLE_SECONDS]:
        del _SCOPES[scope]


def enter(scope):
    """Swap in `scope`'s memos for one call. A falsy scope changes nothing."""
    global _SHARED, _ACTIVE
    if not scope or _ACTIVE is not None:
        return
    now = time.monotonic()
    _drop_idle(now)
    mods = _modules()
    shared = {}
    for mod_name, names in MEMOS.items():
        mod = mods[mod_name]
        for name in names:
            shared[(mod_name, name)] = getattr(mod, name)
    held = _SCOPES.pop(scope, None)
    if held is None:
        while len(_SCOPES) >= MAX_SCOPES:
            _SCOPES.popitem(last=False)
        held = {"at": now, "memos": {key: _fresh(value, key[1])
                                     for key, value in shared.items()}}
    held["at"] = now
    _SCOPES[scope] = held
    for (mod_name, name), value in held["memos"].items():
        setattr(mods[mod_name], name, value)
    _SHARED, _ACTIVE = shared, scope


def leave():
    """Keep the song's memos as the call left them; put the shared ones back."""
    global _SHARED, _ACTIVE
    if _ACTIVE is None:
        return
    mods = _modules()
    held = _SCOPES.get(_ACTIVE)
    for (mod_name, name), value in _SHARED.items():
        mod = mods[mod_name]
        if held is not None:
            held["memos"][(mod_name, name)] = getattr(mod, name)
        setattr(mod, name, value)
    if held is not None:
        held["at"] = time.monotonic()
    _SHARED, _ACTIVE = None, None


def forget(scope):
    """Delete one song's memos. -> whether it held any."""
    return _SCOPES.pop(scope, None) is not None


def held():
    """-> how many songs' memos are held (for tests)."""
    return len(_SCOPES)
