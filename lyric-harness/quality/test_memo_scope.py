"""test_memo_scope.py -- one song's memos are its own (memo_scope.py).

The owner's ruling (2026-12-14): nothing one song stored may reach another
song. The warm worker keeps one Python process for many calls; these checks
show that, under memo_scope, every memo and tally a song's calls touch is the
song's own, starts empty, never shows another song's entries or counts, and
is deleted when the song ends (forget) or goes idle.

No memo key here is typed: every key is drawn by a seeded generator. The
seed is MEMO_SCOPE_SEED when set, else fresh from the system, and is printed
first, so a failure replays with MEMO_SCOPE_SEED=<printed seed>.
"""

import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from quality import memo_scope as MS  # noqa: E402

SEED = int(os.environ.get("MEMO_SCOPE_SEED") or int.from_bytes(os.urandom(8), "big"))
print(f"memo_scope draw seed: {SEED} (replay with MEMO_SCOPE_SEED={SEED})")
RNG = random.Random(SEED)
FAILED = []


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


def key():
    return "%032x" % RNG.getrandbits(128)


MODS = MS._modules()


def current(mod_name, name):
    return getattr(MODS[mod_name], name)


def snapshot():
    """-> every swapped memo's contents, as plain data."""
    out = {}
    for mod_name, names in MS.MEMOS.items():
        for name in names:
            value = current(mod_name, name)
            out[(mod_name, name)] = (dict(value) if isinstance(value, dict)
                                     else list(value))
    return out


def fill(marks):
    """Put a drawn entry into every container memo and count one on every
    tally. -> the keys written, per memo."""
    written = {}
    for mod_name, names in MS.MEMOS.items():
        for name in names:
            value = current(mod_name, name)
            if name.endswith("_TALLY"):
                for k in value:
                    value[k] += 1
            else:
                k = key()
                value[k] = marks
                written[(mod_name, name)] = k
    return written


def tallies_zero():
    return all(all(v == 0 for v in current(m, n).values())
               for m, names in MS.MEMOS.items() for n in names
               if n.endswith("_TALLY"))


def containers_empty():
    return all(len(current(m, n)) == 0
               for m, names in MS.MEMOS.items() for n in names
               if not n.endswith("_TALLY"))


# The shared namespace before any song: it must come back unchanged.
SHARED = snapshot()
SHARED_IDS = {k: id(current(*k)) for k in SHARED}

# 1. Many songs, drawn in a drawn order, each with drawn writes. Every song
#    starts empty and with its tallies at zero, and sees only its own keys.
songs = [key() for _ in range(RNG.randint(5, 12))]
own = {}
for round_ in range(3):
    order = songs[:]
    RNG.shuffle(order)
    for song in order:
        MS.enter(song)
        if song not in own:
            check(containers_empty() and tallies_zero(),
                  f"song {song[:8]} starts with empty memos and zero counts")
            own[song] = {"keys": {}, "count": 0}
        else:
            mine = own[song]
            seen = all(mine["keys"][k] <= set(current(*k).keys())
                       for k in mine["keys"])
            others = set().union(*[set().union(*own[s]["keys"].values())
                                   for s in own if s != song] or [set()])
            leaked = any(set(current(*k).keys()) & others
                         for k in mine["keys"])
            counts = all(all(v == mine["count"] for v in current(m, n).values())
                         for m, names in MS.MEMOS.items() for n in names
                         if n.endswith("_TALLY"))
            check(seen and not leaked and counts,
                  f"song {song[:8]} round {round_}: its own entries and counts, "
                  "none of another song's")
        for k, written in fill(song).items():
            own[song]["keys"].setdefault(k, set()).add(written)
        own[song]["count"] += 1
        MS.leave()
        check(snapshot() == SHARED
              and all(id(current(*k)) == SHARED_IDS[k] for k in SHARED),
              f"after song {song[:8]}, the shared memos are back unchanged")

# 2. A call with no song changes nothing: the shared namespace stays in place.
MS.enter(None)
check(all(id(current(*k)) == SHARED_IDS[k] for k in SHARED),
      "a call with no song keeps the shared memos")
MS.leave()

# 3. forget deletes a song: entering it again starts empty.
gone = RNG.choice(songs)
check(MS.forget(gone), f"forget deletes song {gone[:8]}")
check(not MS.forget(gone), "a second forget finds nothing")
MS.enter(gone)
check(containers_empty() and tallies_zero(),
      "a forgotten song's memos start empty again")
MS.leave()
MS.forget(gone)

# 4. A song idle past IDLE_SECONDS is deleted at the next call of any song.
idle = next(s for s in songs if s != gone)
real = MS.time.monotonic
try:
    MS.time.monotonic = lambda: real() + MS.IDLE_SECONDS + 1
    fresh = key()
    MS.enter(fresh)
    MS.leave()
    check(idle not in MS._SCOPES, "a song idle for an hour is deleted")
    MS.forget(fresh)
finally:
    MS.time.monotonic = real

# 5. At most MAX_SCOPES songs are held.
for s in list(MS._SCOPES):
    MS.forget(s)
many = [key() for _ in range(MS.MAX_SCOPES + RNG.randint(1, 8))]
for s in many:
    MS.enter(s)
    MS.leave()
check(MS.held() == MS.MAX_SCOPES, f"at most {MS.MAX_SCOPES} songs are held")
for s in many:
    MS.forget(s)
check(MS.held() == 0, "nothing is held once every song is forgotten")
check(snapshot() == SHARED, "the shared memos never changed")

# 6. The harness's own `main` wrapper puts each request under the song the
# connector named in LYRIC_MEMO_SCOPE, and a request with none under the
# shared memos; the shared memos are back after either.
import lyric_harness  # noqa: E402

seen = lyric_harness._request_scoped_memos(lambda: MS._ACTIVE)
named = key()
saved_env = os.environ.get("LYRIC_MEMO_SCOPE")
try:
    os.environ["LYRIC_MEMO_SCOPE"] = named
    check(seen() == named, "a request naming a song runs under that song")
    check(MS._ACTIVE is None and snapshot() == SHARED,
          "the shared memos are back after that request")
    os.environ.pop("LYRIC_MEMO_SCOPE")
    check(seen() is None, "a request naming no song runs under the shared memos")
finally:
    if saved_env is None:
        os.environ.pop("LYRIC_MEMO_SCOPE", None)
    else:
        os.environ["LYRIC_MEMO_SCOPE"] = saved_env
    MS.forget(named)
check(MS.held() == 0, "the wrapper's song is deleted by forget")

print(f"\n{len(FAILED)} failed" if FAILED else "\nall passed")
sys.exit(1 if FAILED else 0)
