#!/usr/bin/env python3
"""THE PERSISTENT FLOOR-FIELD STORE — a rhyme field that outlives the process,
keyed on the word AND the declaration it was scored under (`MISSING.md` M-244).

WHAT IT IS FOR, IN THE MEASUREMENT THAT ASKED FOR IT. M-244 profiled a graded
seed and found `RhymeField.field` at 151.5 s of a 171.8 s `Reviser.inspect`,
all of it inside `lyric_harness.score` (2,229,177 calls). The per-object cache
HITS — 1,496 of 1,558 calls — so the cost is the 62 MISSES, one per distinct
end word, ~2.4 s each, and every fresh process pays them again. The entry names
this as the next lever and does not take it: "a field memo that outlives the
process (keyed on the word AND the declaration it was scored under)". This is
that memo.

IT ADDS NO SCORING CODE AND CHANGES NO NUMBER. A field is a pure function of
(word, declaration, lexicon, comparator source); this module stores the answer
and serves it back byte for byte. What it has to get right is the KEY, because
the only way a memo of a deterministic function can be wrong is by answering a
question it was not asked.

WHY IT INSTALLS BY ASSIGNMENT AND NOT BY EDITING THE COMPARATOR.
`quality/features.py` `RhymeField.field` touches `self._cache` with exactly
three operations — `in`, `[]` and `[] =` — so any MutableMapping can stand in
its place, and none of the comparator's own bytes have to move. That matters
beyond tidiness: `quality/features.py` is one of the files
`quality/check_comparator_pin.py` hashes, and editing it would move the
comparator pin, discard the ~2.1 CPU-hour predictability memo, and demand a
cold re-verification. A cache that could only be installed by invalidating
every calibration that depends on it is not a cache. So the attach site is the
CALLER — `quality/floor.py` `SlopFloor.__init__` — and this file.

WHAT IT REUSES. ~~`quality/calibration_rebuild.py` already carries a working
persistent field store~~ (that script was deleted on 2026-11-29 with the
comparator pin, by the owner's ruling of 2026-11-22; its four store pieces
moved here unchanged): `SQLiteFields` over a `fields(fingerprint, word,
value BLOB, PRIMARY KEY(fingerprint, word))` table, `PrimitiveUnpickler` and
`decode_field` (which refuse a blob that is not a list of (str, int, number)),
and `BoundedCache`. They were imported, not rewritten, and now live below. The table shape is
literally the same one, so a file written by either is readable by the other —
and nothing can be SERVED across them, because the fingerprint column is the
namespace and the two modules spell different identities into it.

THE ONE THING THAT IS NOT REUSED, AND IT IS WHY M-244 IS STILL OPEN.
`calibration_rebuild.field_input_record()` records `repr(harness.Declaration())`
-- the DEFAULT declaration, constructed on the spot -- rather than the
declaration the field was actually scored under. For a script that only ever
builds one `QualityFeatures()` with no `decl` that is true by accident; as a
SHARED store it is the silent comparator substitution doctrine 1 exists for,
because a caller holding `Declaration(theta_rhyme=0.9)` would be served the
0.75 field and never learn it. `store_identity()` below reads the instance's
own `decl`, and `quality/test_field_store.py` section 3 is the test that would
have caught it.

THE KEY, IN FULL. A row is addressed by (fingerprint, word.lower()), where the
fingerprint folds:

  1. `store_version` -- this file's own format number.
  2. `declaration` -- `declaration_tuple(decl)` (below; moved here from
     `discriminate.py` 2026-10-27) over EVERY entry of
     `dataclasses.fields(Declaration)`, all ~~21~~ **22** of them
     (REPINNED 2026-09-18: `search` entered under `MISSING.md` M-135, and
     this sentence is the count doctrine 58 warns about -- the only reason
     it did not go stale silently is that `declaration_tuple` is DERIVED, so
     the key was right on the day the field landed and only the prose was
     wrong), and deliberately
     NOT a hand-picked subset. Since 2026-09-22 `field()` admits a word by
     the pair's RELATION SET at `decl.admit` and `theta_by_relation`
     (`admits_decl`), so the relation coordinates move a field result too;
     keying on a measured subset would go incomplete the day another one
     does, and nothing would say so. Keying on all of them also means a
     coordinate ADDED to `Declaration` enters the key by itself, with nobody
     remembering to add it.
  3. `lexicon` -- the type, `strip_parens`, the g2p fallback's (type,
     min_confidence), and the CONTENT digests of `cmudict.dict` and
     `data/opensubtitles_en_50k.tsv`. CONTENT, not path: every tuple a field
     returns carries a `rank` read from `lex.freq_rank`, which is that TSV,
     so a re-fetched frequency table rescales every field in the store while
     the path it lives at says nothing at all (doctrine 58).
  4. `comparator` -- the docstring-stripped digests of `lyric_harness.py` and
     `quality/features.py`, in `_digest_source`'s shape (below).
     `NUC_FLOOR`, the vowel and consonant tables, `anchor`, `syllabify`,
     `vowel_sim` and every line of `score` are constants no declaration names
     and no lexicon carries; a key that skipped them would serve a field
     scored by comparator A to a caller running comparator B, which is the
     defect `quality/check_comparator_pin.py` exists because of. Docstring
     stripping is `_digest_source`'s own argument (a comment cannot move a
     number, and keying on one made fixing a wrong comment cost 2.3
     CPU-hours); it is used here for the same reason and with the same
     over-approximation.

AN IDENTITY THAT CANNOT BE SPELLED IS A MISS, NEVER A HIT. A live
`pronunciations` override, a lexicon already scoped to one occurrence reading,
a data file that cannot be read, a `RhymeField` subclass, a database path that
cannot be opened: `attach()` leaves the plain dicts exactly where they were,
returns a status saying which of those it was, and does not raise. The whole
value of this module is that a hit is an identical question; a store that
guessed at one coordinate to avoid a miss would be worth less than no store.

THERE IS NO INVALIDATION, BY DESIGN. A moved coordinate is a different
fingerprint, hence a different namespace, and the old rows are simply never
addressed again. Nothing is deleted, nothing is discarded, and no run has to
decide whether somebody else's rows are still good. The cost is disk: rows
under a retired fingerprint are dead weight until the file is removed by hand,
which is the same bargain `song_profile_calibration.py` takes with its
predictability TSV and the reason the version rides in the FILENAME as well as
in the key.

`LYRIC_FIELD_STORE=0` bypasses it entirely, in the shape of `LYRIC_FIELD_MEMO`
and `LYRIC_PAIR_MEMO`. `disclosure()` is the one line a caller prints: served,
scored and held, three counts and never a sum (doctrine 79).
"""
import ast
from collections import OrderedDict
from collections.abc import MutableMapping
import hashlib
import io
import os
import pickle
import sqlite3
import sys
import weakref

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))

__all__ = ["STORE_VERSION", "Unspellable", "attach", "clear", "default_database",
           "disclosure", "enabled", "fingerprint", "store_identity", "tally"]

#: The store's own format number. It rides in the KEY (so a format change can
#: never serve an old row) and in the FILENAME (so a reader can see which
#: format a file on disk is without opening it), which is
#: `song_profile_calibration.CACHE_VERSION`'s convention and is followed here
#: rather than re-argued.
#:
#: 2 since 2026-09-22 (N-relation model): a field row now means "words standing
#: in an ADMITTED coarse relation at its own cut" (`admits_decl`), no longer
#: "words whose scalar total clears theta_rhyme". Same tuple, different
#: membership, so the version moves rather than relying on the source digest.
STORE_VERSION = 2

#: Decoded fields held in memory at once, per attached store. NOT a clamp: past
#: it the LRU evicts a DECODED field and the SQLite row stays exactly where it
#: was, so the next ask re-decodes instead of re-scoring -- the eviction changes
#: repeated lookup cost and nothing else, which is `BoundedCache`'s own
#: contract and what section 6 of the suite pins.
#:
#: DERIVED FROM THE PLANNER'S ENVELOPE, 12..447 lines (`MISSING.md` M-239): a
#: draft cannot present more distinct end words than it has lines, so 512 holds
#: every field of the longest draft the planner can emit, with room. It is the
#: same number `revise.FIELD_MEMO_CAP` and `calibration_rebuild`'s
#: `--max-cached-fields` default carry, which is a coincidence of the same
#: envelope and is stated so the next reader does not have to guess whether it
#: is one pin or three.
DECODED_FIELDS = 512

_TALLY = {"hit": 0, "miss": 0}
#: Rows this process found already addressable when it attached. It is what
#: "warm" MEANS for a store whose whole claim is cross-process: within one
#: process a field asked twice is a legitimate hit (`words()` and `ranks()`
#: both re-enter `field()`), so a state derived from the hit count says warm on
#: a run that inherited nothing and scored everything -- measured, on this
#: suite's own cold arm, which is how it was found.
_INHERITED = {"rows": 0}
#: Weak refs, so an attached store dies with the `RhymeField` that holds it and
#: a long-lived process is not kept alive by its own tally. `Mapping` sets
#: `__hash__ = None`, so these cannot live in a WeakSet.
_ATTACHED = []


class Unspellable(ValueError):
    """An identity coordinate this store cannot state exactly.

    Raised INSIDE this module only and caught by `attach()`, which turns it
    into a status. It is never allowed to reach a caller, because the caller's
    alternative to a memo is not an error -- it is doing the work.
    """


def enabled():
    """-> whether the store is live. `LYRIC_FIELD_STORE=0` bypasses it."""
    return os.environ.get("LYRIC_FIELD_STORE", "1") != "0"


def default_database():
    """-> the cache path, version in the filename.

    `song_profile_calibration.DEFAULT_CACHE`'s convention, spelled the same
    way: `$XDG_CACHE_HOME` when set, `~/.cache` when not, then
    `lyric-harness/`. Read at CALL time and not frozen at import, so a test
    (or a caller sandboxing its run) can move `XDG_CACHE_HOME` and be obeyed.
    """
    return os.path.join(
        os.environ.get("XDG_CACHE_HOME",
                       os.path.join(os.path.expanduser("~"), ".cache")),
        "lyric-harness", "field_store_v%d.sqlite" % STORE_VERSION)


def _digest_content(path):
    """sha256 of a file's BYTES. Raises OSError when it cannot be read.

    Deliberately NOT `discriminate._digest_file`, whose "ABSENT" marker is the
    right answer for a feature cache that must notice a resource arriving.
    Here an unreadable resource is an identity that cannot be spelled: the
    lexicon in hand was built from SOMETHING, and a store that keyed the
    absence would be keying a fact about this process's permissions rather
    than about the data every rank in the field came from.
    """
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Source digest and declaration spelling, MOVED HERE FROM
# `quality/discriminate.py` 2026-10-27 (owner-approved deletion of the
# human-versus-model comparison, PR "EOD deletions"). This store, the
# reviser's process memo (`quality/revise.py` `_decl_lex_key`) and
# discriminate.py's remaining feature cache all key on these two, so they live
# with the store that outlives the process. Where the docstrings below say
# "this module", they describe the feature cache in discriminate.py they were
# written for; the functions are unchanged byte for byte.
# ---------------------------------------------------------------------------

#: Node types Python attaches a docstring to. A docstring is the FIRST
#: statement and only the first; a string expression anywhere else is left
#: standing, because there it is a statement like any other.
_DOCSTRING_HOLDERS = (ast.Module, ast.ClassDef, ast.FunctionDef,
                      ast.AsyncFunctionDef)


def _strip_docstrings(tree):
    """Remove every module/class/function docstring from `tree`, in place.

    An emptied body becomes `pass` rather than `[]`, so the stripped tree is
    still a WELL-FORMED AST -- `ast.Module.body` and friends are non-empty in
    the grammar, and a tree that cannot be compiled or unparsed is a trap for
    the next reader who tries. It also makes `def f(): "doc"` digest as
    `def f(): pass`, which is what those two functions actually are.

    The substituted `pass` INHERITS THE DOCSTRING'S LOCATION, which costs the
    digest nothing -- `_digest_source` dumps without attributes, so no
    `lineno` reaches it either way -- and buys the sentence above being true.
    A bare `ast.Pass()` carries no `lineno`, and `compile()` on a tree
    containing one raises `TypeError: required field "lineno" missing from
    stmt` unless the caller knows to run `ast.fix_missing_locations` first.
    MEASURED, not assumed: that TypeError is what a bare `ast.Pass()` gave
    here, on a module whose only function body was a docstring.
    """
    for node in ast.walk(tree):
        if not isinstance(node, _DOCSTRING_HOLDERS):
            continue
        body = node.body
        if (body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            node.body = (body[1:]
                         or [ast.copy_location(ast.Pass(), body[0])])
    return tree


def _digest_source(path, n=16):
    """Digest of a SOURCE file's CODE -- docstrings and comments excluded.

    Returns `ast:<sha>`, or `raw:<sha>` when the file could not be parsed, or
    `ABSENT`. The prefix is part of the value on purpose; see below.

    WHY THIS IS NOT `_digest_file` (CHANGED 2026-08-13; doctrine 17, the
    superseded behaviour is stated rather than removed). Until this date every
    entry of `SOURCE_FILES` was keyed on `_digest_file`, a sha256 of the file's
    BYTES. That is a conservative over-approximation of "everything that, if
    changed, makes a stored vector a different number", and it was correct in
    the direction that matters -- it never wrongly REUSES. It was also
    expensive in the other direction, and the price was measured rather than
    argued: a discard rebuilds this module's 384 vectors at **1,050 CPU-s,
    MEASURED 2026-08-13 twice (1049.5 s and 1067.8 s)** plus
    `song_profile_calibration`'s predictability cache at ~7,400 CPU-s, so
    ~8,450 CPU-s / ~2.3 CPU-hours per discard. `quality/features.py` paid it
    THREE times in one session and the third payment was 94 bytes of
    docstring (`b8047e8 -> ef21639`) with not one executable byte moved.
    The consequence is a perverse incentive rather than merely a slow run: the
    cheapest way to preserve a 2.3-CPU-hour cache becomes leaving a wrong
    comment in place, in a repo whose own record-adversary has found four
    stale records in a week. `quality/RESULTS_CACHE_IDENTITY.md` is the
    measurement and the argument.

    `ast.dump` is taken WITHOUT attributes (the default, spelled out below
    because it is the whole mechanism): `lineno`/`col_offset` are excluded, so
    adding a line to a docstring does not shift the digest of every function
    beneath it. Comments never reach `ast.parse` at all, so they come free.

    STILL AN OVER-APPROXIMATION, NARROWED AND NOT ELIMINATED. `ast.dump`
    carries identifiers, so a pure variable rename registers as a change;
    reordering two independent function definitions registers; and the dump
    format is a coordinate of the PYTHON VERSION, so the same file can digest
    differently under a different interpreter. All three discard when they did
    not have to. None of them reuses when it should not, which is the
    direction this key exists to protect.

    ON A FILE THAT DOES NOT PARSE, the byte digest is used and the value says
    so. Raising here would turn a broken edit into a `SyntaxError` three
    frames down inside a cache-key builder, naming this module rather than the
    file the writer just broke. Falling back is also the CONSERVATIVE answer
    on its own terms: a file we cannot read the structure of is the case where
    we know least, and the byte digest is the strictest key available. Through
    this module's own path the fallback is nearly unreachable -- all three
    `SOURCE_FILES` are imported at the top of this file, so a file that does
    not parse has already killed the import. The case it is really for is the
    one `audit_joint_auc_null.py` recorded: a concurrent cell editing
    `features.py` under a running rebuild, where a half-written working-tree
    state gets read (digest `2efbffbe`, a state that is in no commit). The
    mode rides IN the digest so the degradation cannot be silent -- `main`
    prints these values on every run, and `raw:` on a source line is a
    reader's notice that the structure was never consulted. It also means a
    cache written while the file was broken can never be served to a run in
    which it parses, since `ast:` and `raw:` are different strings.

    Read whole rather than chunked: `_digest_file`'s 1 MiB loop is there for
    `cmudict.dict` at 3.6 MB, and the largest file on THIS path is
    `lyric_harness.py` at 236 KB. `ast.parse` wants the whole buffer anyway.
    """
    if not os.path.exists(path):
        return "ABSENT"
    with open(path, "rb") as f:
        raw = f.read()
    try:
        # include_attributes=False is the DEFAULT and is spelled out because
        # it is the thing being relied on: with attributes the digest would
        # move whenever a docstring changed line count, which is the defect.
        blob = ast.dump(_strip_docstrings(ast.parse(raw)),
                        include_attributes=False).encode("utf-8")
        tag = "ast"
    except (SyntaxError, ValueError, RecursionError):
        # SyntaxError: a broken edit. ValueError: a NUL byte, which is what a
        # partially-flushed write looks like. RecursionError: `ast.dump` on a
        # pathologically nested expression -- it recurses, and a cache key is
        # not the place to discover that.
        blob, tag = raw, "raw"
    return f"{tag}:{hashlib.sha256(blob).hexdigest()[:n]}"


def declaration_tuple(decl):
    """The declared coordinates of the rhyme comparator, as a stable mapping.

    Doctrine 1. `theta_rhyme` moving by a hundredth changes every rhyme field
    and therefore every predictability value; if the cache cannot see that, the
    band is a setting nobody wrote down (doctrine 58).
    """
    import dataclasses
    if dataclasses.is_dataclass(decl):
        return {f.name: repr(getattr(decl, f.name))
                for f in dataclasses.fields(decl)}
    return {k: repr(v) for k, v in sorted(vars(decl).items())
            if not k.startswith("_")}


def comparator_sources():
    """-> the source files whose CODE decides what a field answers.

    A function rather than a constant so the paths resolve against the modules
    actually imported, and so section 4 of the suite can point it at a moved
    copy and watch the fingerprint follow.
    """
    import lyric_harness
    import quality.features
    return (lyric_harness.__file__, quality.features.__file__)


def lexicon_resources():
    """-> the data files the lexicon READ, as the lexicon's own module names
    them. `Lexicon.__init__` opens exactly these two."""
    import lyric_harness
    return (lyric_harness.CMUDICT_PATH, lyric_harness.FREQ_PATH)


def _module_digest(value):
    """-> the docstring-stripped digest of the file defining `value`'s type.

    For the g2p fallback and for a `Lexicon` subclass: the SPEC for this key
    names the fallback's (type, min_confidence), and a type name alone is a
    promise about code this store never looked at. Digesting the defining
    module closes that without widening the key for the common case, where
    there is no fallback and the lexicon is `lyric_harness.Lexicon`, whose
    source is already in `comparator`.
    """
    import inspect
    try:
        path = inspect.getfile(type(value))
    except TypeError as error:                      # a builtin/extension type
        raise Unspellable(f"{type(value).__name__} is not file-backed: {error}")
    return _digest_source(path)


def _lexicon_identity(lex):
    """-> the lexicon's exact coordinates, or raise `Unspellable`."""
    # A LIVE OCCURRENCE READING IS NOT A LEXICON COORDINATE AND MUST NOT BE
    # TREATED AS ONE. `quality/pronunciation.py` applies a declared reading by
    # copying the lexicon and layering a ChainMap over `entries` for ONE token
    # of ONE line. The field this store holds is keyed by WORD, with no line
    # and no token in it, so there is no key under which a scoped lexicon's
    # answer is the same question as an unscoped one's. Refuse, and let the
    # caller score it.
    if getattr(lex, "pronunciations", ()):
        raise Unspellable("the lexicon carries live pronunciation overrides")
    for attribute in ("_pronunciation_line", "_pronunciation_tokens",
                      "_pronunciation_choice"):
        if getattr(lex, attribute, None):
            raise Unspellable("the lexicon is scoped to a declared occurrence "
                              f"reading ({attribute})")
    if type(getattr(lex, "entries", None)) is not dict:
        raise Unspellable("the lexicon's entries are layered over another "
                          "mapping and are not a plain dictionary")
    if type(getattr(lex, "freq_rank", None)) is not dict:
        raise Unspellable("the lexicon's frequency ranks are not a plain "
                          "dictionary")
    fallback = getattr(lex, "g2p_fallback", None)
    kind = type(lex)
    identity = {
        "type": kind.__module__ + "." + kind.__qualname__,
        "strip_parens": repr(getattr(lex, "strip_parens", None)),
        "fallback": None if fallback is None else {
            "type": type(fallback).__module__ + "."
                    + type(fallback).__qualname__,
            "min_confidence": repr(getattr(fallback, "min_confidence", None)),
            # The fallback SPELLS pronunciations for words the dictionary does
            # not carry, so its code is a coordinate of every field that
            # reaches one. A name and a threshold do not pin an algorithm.
            "source": _module_digest(fallback),
        },
    }
    # A SUBCLASS'S OWN SOURCE, for the same reason and only when there is one:
    # `lyric_harness.Lexicon`'s file is already digested under `comparator`.
    if kind.__module__ != "lyric_harness":
        identity["type_source"] = _module_digest(lex)
    resources = {}
    for path in lexicon_resources():
        try:
            resources[os.path.basename(path)] = _digest_content(path)
        except OSError as error:
            raise Unspellable(f"{os.path.basename(path)} cannot be read: "
                              f"{error.strerror or error}")
    # THE REVIEWED SUPPLEMENT, when the lexicon reads one: a third resource
    # (quality/lexicon_supplement.py). Absent, the key is exactly as before.
    supplement = getattr(lex, "supplement_path", None)
    if supplement:
        try:
            resources[os.path.basename(supplement)] = _digest_content(supplement)
        except OSError as error:
            raise Unspellable(f"{os.path.basename(supplement)} cannot be read: "
                              f"{error.strerror or error}")
    identity["resources"] = resources
    return identity


def store_identity(rhyme_field):
    """-> everything that, if it changed, would make a stored field a
    different list. Raises `Unspellable` when one of them cannot be stated.

    The argument is the `RhymeField` ITSELF, not a declaration handed in
    beside it, so the identity cannot drift from the object whose cache it is
    about to key. That is the whole of M-244's open defect in one line.
    """
    from quality.features import RhymeField
    # A SUBCLASS MAY OVERRIDE `field`, `NUC_FLOOR` OR THE BUCKETING and this
    # key describes none of that. `type(...) is not` rather than
    # `isinstance`: the whole question here is whether the code that will
    # write into this store is the code the key names.
    if type(rhyme_field) is not RhymeField:
        raise Unspellable(
            f"{type(rhyme_field).__name__} is not quality.features.RhymeField; "
            "a subclass may score a field this key does not describe")
    return {
        "store_version": STORE_VERSION,
        "declaration": declaration_tuple(rhyme_field.decl),
        "lexicon": _lexicon_identity(rhyme_field.lex),
        "comparator": {os.path.basename(p): _digest_source(p)
                       for p in comparator_sources()},
    }


def fingerprint(identity):
    """-> the namespace one identity addresses. Full sha256, not a prefix: it
    is a table column rather than something a human reads off a report, so
    there is nothing to be gained by shortening it and a collision here is a
    wrong number."""
    import json
    blob = json.dumps(identity, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class _Tallying:
    """The hit/miss counter, mixed in over `SQLiteFields`.

    `RhymeField.field` asks `key in self._cache` and scores the word when the
    answer is no. So `__contains__` IS the hit/miss boundary -- there is no
    other place to count it, and counting anywhere else would be counting
    something adjacent and calling it a hit rate.
    """

    def __contains__(self, key):
        got = super().__contains__(key)
        _TALLY["hit" if got else "miss"] += 1
        return got


#: THE FOUR STORE PIECES, moved here unchanged from `quality/calibration_rebuild.py`
#: on 2026-11-29, when that script was deleted with the comparator pin. The
#: deferred import that bound them (a cycle through `song_profile_calibration`
#: into `floor.py`) went with the script: they are plain module definitions now.
class PrimitiveUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        raise ValueError("field checkpoint may contain primitive values only")


def decode_field(raw):
    value = PrimitiveUnpickler(io.BytesIO(raw)).load()
    if not isinstance(value, list) or any(
        not isinstance(row, (list, tuple)) or len(row) != 3
        or not isinstance(row[0], str) or type(row[1]) is not int
        or type(row[2]) not in (int, float) for row in value
    ):
        raise ValueError("invalid field checkpoint shape")
    return value


class BoundedCache(OrderedDict):
    """Operational memory bound; eviction changes only repeated lookup cost."""

    def __init__(self, limit):
        super().__init__()
        self.limit = limit

    def __getitem__(self, key):
        value = super().__getitem__(key)
        self.move_to_end(key)
        return value

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        self.move_to_end(key)
        if len(self) > self.limit:
            self.popitem(last=False)


#: How long a write waits for another process's lock on the cache file
#: before it gives up and keeps the field in memory only (SQLite's own
#: default is 5 s, which a pool of graders on one file outlasted in CI).
LOCK_WAIT_SECONDS = 30


class SQLiteFields(MutableMapping):
    """Exact prewarmed fields, decoded on demand rather than all into RAM."""

    def __init__(self, database, fingerprint, limit):
        self.database, self.fingerprint = database, fingerprint
        self.keys_available = {word for (word,) in database.execute(
            "SELECT word FROM fields WHERE fingerprint=?", (fingerprint,))}
        self.decoded = BoundedCache(limit)

    def __contains__(self, key):
        return key in self.keys_available or key in self.decoded

    def __len__(self):
        return len(self.keys_available)

    def __iter__(self):
        return iter(self.keys_available)

    def __getitem__(self, key):
        if key not in self.decoded:
            row = self.database.execute("SELECT value FROM fields WHERE fingerprint=? AND word=?",
                                        (self.fingerprint, key)).fetchone()
            if row is None:
                raise KeyError(key)
            self.decoded[key] = decode_field(row[0])
        return self.decoded[key]

    def __setitem__(self, key, value):
        raw = pickle.dumps(value, protocol=5)
        decode_field(raw)
        self.decoded[key] = value
        # A LOCKED FILE IS A SLOW CACHE, NEVER A FAILED GRADE. Processes of
        # one pool share the file; a write that waits out `LOCK_WAIT_SECONDS`
        # keeps the field in memory and leaves the file without it, so a
        # later process computes it again (`quality/test_field_store.py` 8).
        try:
            self.database.execute(
                "INSERT OR REPLACE INTO fields VALUES (?,?,?)",
                (self.fingerprint, key, raw))
            self.database.commit()
        except sqlite3.OperationalError:
            self.database.rollback()
            return
        self.keys_available.add(key)

    def __delitem__(self, key):
        raise TypeError("persistent exact fields are not deleted by an in-memory cache eviction")


_FIELDS_CLASS = type("TallyingFields", (_Tallying, SQLiteFields), {})


def _fields_class():
    """-> `_Tallying` over `SQLiteFields`."""
    return _FIELDS_CLASS


def _open(path):
    """-> an open connection with the table present, or raise.

    `CREATE TABLE IF NOT EXISTS` is also the WRITE PROBE: a path that is a
    directory, or under an unwritable parent, or on a read-only file system
    fails HERE, at attach, where the answer is still a status. Discovering it
    at the first `[] =` instead would raise out of `RhymeField.field` -- a
    memo turning a slow grade into a failed one.
    """
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    database = sqlite3.connect(path, timeout=LOCK_WAIT_SECONDS)
    database.execute("CREATE TABLE IF NOT EXISTS fields (fingerprint TEXT, "
                     "word TEXT, value BLOB, PRIMARY KEY(fingerprint,word))")
    database.commit()
    return database


def attach(rhyme_field, database=None, limit=DECODED_FIELDS):
    """Give one `RhymeField` a persistent cache. -> a status dict; never raises.

    `{"attached": bool, "reason": str, "fingerprint": str|None,
      "database": str|None, "rows": int}` -- `rows` being how many fields are
    already addressable under this fingerprint, which is what makes a cold run
    and a warm one distinguishable in a log rather than merely different in
    wall clock (doctrine 20).

    EVERY FAILURE PATH LEAVES THE PLAIN DICTS IN PLACE. The assignment to
    `_cache` is the LAST statement, after the identity is spelled, the
    database is open and writable, and anything the object had already cached
    has been carried across. A caller that ignores this status entirely still
    gets correct fields, slowly, which is the only acceptable failure mode for
    a cache.
    """
    if not enabled():
        return {"attached": False, "reason": "off (LYRIC_FIELD_STORE=0)",
                "fingerprint": None, "database": None, "rows": 0}
    path = default_database() if database is None else database
    try:
        if type(rhyme_field._cache) is not dict:
            raise Unspellable("the field cache is not a plain dictionary; it "
                              "is already attached or held by something else")
        mark = fingerprint(store_identity(rhyme_field))
    except Unspellable as error:
        return {"attached": False, "reason": f"unspellable: {error}",
                "fingerprint": None, "database": None, "rows": 0}
    except Exception as error:                      # never a raise, ever
        return {"attached": False,
                "reason": f"unspellable: {type(error).__name__}: {error}",
                "fingerprint": None, "database": None, "rows": 0}
    try:
        database_ = _open(path)
        store = _fields_class()(database_, mark, limit)
        inherited = len(store)
        # Carry across anything already computed, so attaching cannot LOSE a
        # field. If any of these is a shape the store refuses, we raise here
        # with `_cache` still the original dict and nothing assigned.
        for word, value in rhyme_field._cache.items():
            store[word] = value
    except Exception as error:
        return {"attached": False,
                "reason": f"unusable store at {path}: "
                          f"{type(error).__name__}: {error}",
                "fingerprint": mark, "database": path, "rows": 0}
    rhyme_field._cache = store
    _ATTACHED.append(weakref.ref(store))
    _INHERITED["rows"] += inherited
    return {"attached": True, "reason": "attached", "fingerprint": mark,
            "database": path, "rows": len(store)}


def tally():
    """-> the three counts, never summed (doctrine 79).

    `held` is read from the live stores rather than counted as they are
    written, so it is what is ADDRESSABLE under this fingerprint now --
    including rows a previous process wrote, which is the whole point.
    """
    held, live = 0, []
    for reference in _ATTACHED:
        store = reference()
        if store is not None:
            live.append(reference)
            held += len(store)
    _ATTACHED[:] = live
    return {"hit": _TALLY["hit"], "miss": _TALLY["miss"], "held": held}


def clear():
    """Zero the tally and forget every attached store.

    For tests, and for a caller that wants to be sure a count it is about to
    print belongs to the work it just did. It does NOT delete a row: there is
    no invalidation in this design, and a function named `clear` that silently
    dropped somebody's fields would be the worst possible place to hide one.
    """
    for key in _TALLY:
        _TALLY[key] = 0
    _INHERITED["rows"] = 0
    _ATTACHED.clear()


def disclosure():
    """-> the one line a caller prints about this store, in the shape of
    `revise.memo_disclosure`'s and `relations.pair_memo_disclosure`'s: served
    and scored apart, never summed, and OFF spelled as off rather than as a
    row of zeroes that reads exactly like a cold run (doctrine 20)."""
    if not enabled():
        return ("  FIELD STORE: off (LYRIC_FIELD_STORE=0) — every rhyme field "
                "this process asked for was scored in full")
    t = tally()
    state = "warm" if _INHERITED["rows"] else "cold"
    return (f"  FIELD STORE: {state} — {t['hit']} field(s) served from the "
            f"persistent store, {t['miss']} scored and recorded "
            f"({t['held']} row(s) held under this fingerprint, "
            f"{_INHERITED['rows']} inherited from an earlier process)")
