"""Sung lines drawn by seed from the real song collection: the one source of
song text for tests and measuring tools.

THE OWNER'S RULE (1 Dec 2026). No typed writing in the engine's or the
connector's tests and tools, human- or AI-written. A test that needs a sung
line draws one here instead of typing it, and prints the seed it drew with,
so a failure can be replayed exactly.

WHAT IS DRAWN. Every English file under `corpus/song/` (`eng_*.txt`), all of
it public domain (`data/sources.tsv`), read by the register's own rule
(`quality/audit_register.py` D2, `quality/counters.py` `english_corpus`): a
sung line is a non-blank line that does not begin `#`, `---` or `[`. The
song program itself never reads `corpus/` (`map/files.md`); only tests and
measuring tools call this.

AS WIDE AS IT CAN BE, NOT A SMALL GROUP.
  * A FILE FIRST, THEN A LINE IN IT. Files hold very different numbers of
    lines: two of them carry 23% and 15% of the staged items (MISSING.md
    K-1a), so drawing lines directly would mostly draw those two files.
  * FILES WITHOUT REPLACEMENT. n lines come from n different files while the
    pool has that many files.
  * A POOL TOO SMALL IS REFUSED. A filter narrows the pool to what a test
    needs (a word count, a length); a filtered pool that spans fewer than
    `MIN_FILES` files raises `PoolTooSmall` instead of drawing from a
    handful.
  * EVERY DRAW IS KEYED BY (seed, tag). Two tests with the same seed draw
    independently; the same seed and tag draw the same lines every time.

THE SEED. `LYRIC_DRAW_SEED` in the environment, else `DEFAULT_SEED`. A pull
request's run uses the default, so its result can be replayed; a run can set
another seed to draw other lines. A test's name or id must never contain
drawn text: test inventories are compared by name.

COMMAND LINE (for the connector's JavaScript tests, so there is one
implementation and one random generator):
    python3 quality/corpus_lines.py --n=3 --tag=NAME [--seed=S]
        [--words=MIN-MAX] [--syllables=MIN-MAX] [--max-chars=N]
        [--letters] [--plain] [--readable] [--keyed]
        [--pairs=rhyme|assonance | --word-list
         | --word-pairs=rhyme|assonance|none|alliteration] [--spread]
        [--unlike-spelling | --like-spelling] [--nonwords=K]
prints one JSON object: seed, tag, and the drawn lines (with the pool's
size), line pairs, words or word pairs, plus K drawn non-words.
    python3 quality/corpus_lines.py --batch < [[FLAGS...], ...]
reads a JSON list of flag lists on stdin and prints the list of their
draws, each the object those flags print alone: one start loads the
collection and the dictionary once for every draw a test needs.

PAIRS, WORDS AND DEFECTS. `draw_pairs` draws two lines whose last words
rhyme (or share their vowels from the last stressed one on) by the
pronouncing dictionary itself, never by the engine's judge, so a test of
the judge does not choose its lines with the judge. `draw_words` and
`draw_word_pairs` do the same for single words, taken from the last words
of sung lines; a "none" pair shares neither rhyme nor stressed vowel.
`nonword` draws an unreadable word for a test that needs one.

OTHER LANGUAGES (7 Dec 2026). The collection holds songs in other languages
too (`languages()`), in files named `<language>_*.txt` and read by the same
rule. `pool`, `draw`, `lines`, `runs`, `run` and `draw_keyed_pairs` take
`language=`, by keyword only; left out, it is "eng", and an English draw
runs the code it always ran. For another language:
  * THE FLOOR is `MIN_FILES` or the number of files the language has,
    whichever is smaller (Malay has one file, Old Norse seven). A lower floor
    has to be asked for with `min_files`.
  * NO LINE TWICE. `draw` takes files in rounds and never returns a line a
    second time; asked for more lines than the pool holds, it refuses.
  * ENGLISH-ONLY TOOLS REFUSE BY NAME (`EnglishOnly`). The pair and word
    draws and the `letters`, `plain`, `is_readable`, `syllable_span` and
    `keyed` filters read the English pronouncing dictionary or keep ASCII
    letters; given another language they say so, and never hand back an
    empty pool with no reason. The `words` filter counts space-separated
    words and refuses a language written without spaces
    (`UnspacedLanguage`). `draw_keyed_pairs` pairs lines by a key the
    caller gives.
  * ONLY SONG FILES. Text elsewhere under `corpus/` is not drawn; a test
    that needs one of those lines cites it (`cite`).
A LINE A PERSON VERIFIED IS CITED, NOT DRAWN: where a test's expected answer
was checked by hand for one real line, the test names that line by file,
row and digest (`cite`) and keeps its answer. A draw is for a test whose
expected answer is computed from the line itself.

RUNS. `runs` draws neighbouring sung lines that lie inside ONE song: a file
holds many songs, each under header rows that begin `---`, and a run never
crosses such a row. Unless `across_stanzas` is set, no stanza mark, note or
blank row lies among its lines either. No two runs of one call share a
line. A run comes with its file, its first row's number as `cite` counts
rows, and its song's `--- TITLE:` row, so it can be cited.

The command line draws English only and is unchanged.
"""

import argparse
import collections
import functools
import hashlib
import json
import os
import random
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SONG_DIR = os.path.join(ROOT, "corpus", "song")
SEED_ENV = "LYRIC_DRAW_SEED"
DEFAULT_SEED = 20261201
#: The fewest files a filtered pool may span. Below this a draw would come
#: from a handful of poets, which is the narrowing this module exists to
#: prevent. 50 is under 4% of the 1,344 English files.
MIN_FILES = 50
#: A line made only of letters, spaces and ordinary punctuation (`--letters`).
_PLAIN = re.compile(r"[A-Za-z][A-Za-z ,.;:!?'\"-]*")
#: The same with no dash or double quote (`--plain`): a line the reader's two
#: token numberings read alike, for a test that sends it to a real grade
#: (a word with two hyphens after it is one token under one numbering and
#: two under the other, and the grade refuses to guess).
_STRICT = re.compile(r"[A-Za-z][A-Za-z ,.;:!?']*")


class PoolTooSmall(ValueError):
    """The filtered pool spans fewer files than a fair draw needs."""


def sung_lines(text):
    """-> the sung lines of one file's text, by the register's rule."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith(("#", "---", "[")):
            out.append(s)
    return out


@functools.lru_cache(maxsize=1)
def collection():
    """-> ((file name, (sung line, ...)), ...): every English file with at
    least one sung line, in file-name order."""
    out = []
    for name in sorted(os.listdir(SONG_DIR)):
        if name.startswith("eng_") and name.endswith(".txt"):
            with open(os.path.join(SONG_DIR, name), encoding="utf-8") as f:
                lines = tuple(sung_lines(f.read()))
            if lines:
                out.append((name, lines))
    return tuple(out)


class EnglishOnly(ValueError):
    """A draw or filter that reads the English pronouncing dictionary, or
    keeps ASCII letters only, was asked for another language."""


class UnspacedLanguage(ValueError):
    """A filter that counts the words a line's spaces part was asked of a
    language written without spaces."""


@functools.lru_cache(maxsize=None)
def _unspaced(language):
    """-> (sung lines that hold no space, all sung lines) of a language."""
    lines = [line for _, kept in _collection_of(language) for line in kept]
    return sum(1 for line in lines if len(line.split()) == 1), len(lines)


def _english_only(what, language):
    if language != "eng":
        raise EnglishOnly(
            f"{what} reads the English pronouncing dictionary and cannot "
            f"draw language {language!r}; `draw`, `lines`, `runs` and "
            f"`draw_keyed_pairs` take a language")


def languages():
    """-> the languages of the song collection, sorted: the letters before
    the first `_` of each file's name ("eng", "fas", ...)."""
    return tuple(sorted({name.split("_", 1)[0]
                         for name in os.listdir(SONG_DIR)
                         if name.endswith(".txt") and "_" in name}))


@functools.lru_cache(maxsize=None)
def _collection_of(language):
    """-> what `collection` gives, for the files `<language>_*.txt` of
    another language. English is read by `collection` alone."""
    if language not in languages():
        raise ValueError(
            f"the song collection holds no language {language!r}; it holds "
            + ", ".join(languages()))
    out = []
    for name in sorted(os.listdir(SONG_DIR)):
        if name.startswith(language + "_") and name.endswith(".txt"):
            with open(os.path.join(SONG_DIR, name), encoding="utf-8") as f:
                lines = tuple(sung_lines(f.read()))
            if lines:
                out.append((name, lines))
    return tuple(out)


def _files_of(language):
    """-> ((file name, (sung line, ...)), ...) for any language."""
    return collection() if language == "eng" else _collection_of(language)


def said(where=None, *, language="eng", seed_value=None):
    """-> what a test prints beside the lines it drew, so a failure can be
    replayed: the seed, the language, and how many of the language's files
    hold a line `where` keeps. Give it the `seed_value` the draw was given,
    when it was given one: the seed printed is then that one, and
    otherwise the run's. With a filter this reads the whole pool once, so
    call it once where the draw is made and keep the words; do not build
    them inside every check's message."""
    files = len(_files_of(language))
    kept = files if where is None else len(pool(where, language=language))
    used = seed() if seed_value is None else int(seed_value)
    return (f"{SEED_ENV}={used}, language {language}, pool {kept} of "
            f"{files} files")


def seed():
    """-> the seed every draw in this run uses."""
    raw = os.environ.get(SEED_ENV, "").strip()
    return int(raw) if raw else DEFAULT_SEED


def pool(where=None, *, language="eng"):
    """-> {file name: [sung line, ...]}: the lines `where` keeps (all when
    None), files with none left out."""
    if language != "eng":
        return {name: kept for name, kept in (
            (name, [l for l in lines if where is None or where(l)])
            for name, lines in _collection_of(language)) if kept}
    out = {}
    for name, lines in collection():
        kept = [l for l in lines if where is None or where(l)]
        if kept:
            out[name] = kept
    return out


def draw(n, tag, where=None, seed_value=None, min_files=MIN_FILES, *,
         language="eng"):
    """-> [{"line": ..., "file": ..., "last_word": ..., "last_phones": ...},
    ...]: n sung lines, each with its last word as `words_of` reads it and
    that word's first dictionary reading ("" when it has none).

    A file is drawn first (without replacement while files last), then a
    line in it, from the pool `where` keeps; raises `PoolTooSmall` when that
    pool spans fewer than `min_files` files. The same (seed, tag) always
    draws the same lines.

    For another `language` each line comes as {"line", "file", "language"}
    (the English dictionary does not read its last word), no line is drawn
    twice, and the floor is the smaller of `min_files` and the language's
    number of files (`_draw_of`)."""
    if language != "eng":
        return _draw_of(language, n, tag, where, seed_value, min_files)
    if not tag:
        raise ValueError("a draw needs a tag naming its caller")
    s = seed() if seed_value is None else int(seed_value)
    lines_of = pool(where)
    files = sorted(lines_of)
    # An EMPTY pool is refused whatever the floor (fix pass, 2026-12-07):
    # with `min_files=0` it passed the floor and the loop below sampled
    # nothing for ever. The other-language draw already refuses it.
    if not files or len(files) < min_files:
        raise PoolTooSmall(
            f"{tag}: the pool spans {len(files)} files, fewer than "
            f"{max(min_files, 1)}; widen the filter")
    rng = random.Random(f"{s}/{tag}")
    picked = []
    while len(picked) < n:
        picked += rng.sample(files, min(n - len(picked), len(files)))
    out = []
    for name in picked:
        line = rng.choice(lines_of[name])
        ws = words_of(line)
        last = ws[-1] if ws else ""
        out.append({"line": line, "file": name, "last_word": last,
                    "last_phones": " ".join(cmudict().get(last, ()))})
    return out


#: CITED LINES. A test that needs one real line of the corpus, not a drawn
#: one, names it by file, line and digest (the owner's ruling of 1 Dec
#: 2026: real source text is cited, never quoted). `cite` reads it; it was
#: `schema_witnesses.cite`, which re-exports it, and lives here so a test
#: can cite without importing the witness tables.
class CitationMoved(ValueError):
    """A cited corpus line no longer holds the text its digest names."""


@functools.lru_cache(maxsize=None)
def _file_lines(path):
    with open(os.path.join(ROOT, "corpus", path), encoding="utf-8") as f:
        return tuple(f.read().split("\n"))


def cite(path, line, digest):
    """-> line `line` (counted from 1) of `corpus/<path>`, read as a sung
    line: the spaces around it dropped, as `sung_lines` reads
    every line. `digest` is the first ten hex digits of the sha256 of the
    line as the file holds it (UTF-8, newline dropped). A corpus edit that
    moves or changes the line raises `CitationMoved`, naming the file and
    line, so no row grades text its citation does not hold."""
    lines = _file_lines(path)
    text = lines[line - 1] if 0 < line <= len(lines) else None
    got = (hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]
           if text is not None else "none, the file is shorter")
    if got != digest:
        raise CitationMoved(
            f"corpus/{path}:{line} does not hold the cited line "
            f"(sha256 {got}; cited {digest})")
    return text.strip()


def lines(n, tag, where=None, seed_value=None, min_files=MIN_FILES, *,
          language="eng"):
    """-> [sung line, ...]: `draw` without the file names."""
    if language != "eng":
        return [d["line"] for d in draw(n, tag, where, seed_value, min_files,
                                        language=language)]
    return [d["line"] for d in draw(n, tag, where, seed_value, min_files)]


def _floor(language, min_files):
    """-> the fewest files a pool of `language` may span: `min_files`, and
    for another language than English no more than the files it has."""
    return (min_files if language == "eng"
            else min(min_files, len(_collection_of(language))))


def _draw_of(language, n, tag, where, seed_value, min_files):
    """`draw` for another language than English.

    FILES IN ROUNDS, NO LINE TWICE. Each round takes every file that still
    has an undrawn line once, in a drawn order, and one undrawn line from
    it; a language with few files therefore gives several lines of a file,
    never the same line again. Raises `PoolTooSmall` when the pool spans
    fewer files than the floor (`_floor`) or holds fewer than n different
    lines."""
    if not tag:
        raise ValueError("a draw needs a tag naming its caller")
    s = seed() if seed_value is None else int(seed_value)
    lines_of = pool(where, language=language)
    files, floor = sorted(lines_of), _floor(language, min_files)
    total = len(_collection_of(language))
    if len(files) < floor:
        raise PoolTooSmall(
            f"{tag}: language {language}: the pool spans {len(files)} of "
            f"{total} files, fewer than {floor}; widen the filter, or pass a "
            f"lower min_files")
    rng = random.Random(f"{s}/{tag}/{language}")
    left, seen, out, order = {}, set(), [], []
    while len(out) < n:
        if not order:
            order = [f for f in rng.sample(files, len(files))
                     if left.get(f) != []]
            if not order:
                raise PoolTooSmall(
                    f"{tag}: language {language}: the pool holds "
                    f"{len(out)} different lines in {len(files)} of {total} "
                    f"files, fewer than the {n} asked for")
        name = order.pop()
        if name not in left:
            left[name] = sorted(set(lines_of[name]))
            rng.shuffle(left[name])
        while left[name]:
            line = left[name].pop()
            if line not in seen:
                seen.add(line)
                out.append({"line": line, "file": name, "language": language})
                break
    return out


@functools.lru_cache(maxsize=None)
def _song_rows(name):
    """-> ((title row, ((row, line, joined), ...)), ...): the sung lines of
    the file `name`, song by song, each with its row number as `cite`
    counts rows. `joined` is True when the line stands on the row right
    after the sung line before it: no stanza mark (`[`), note (`#`) or
    blank row lies between.

    A SONG ENDS AT ANY ROW THAT BEGINS `---`. Most are the header rows an
    item carries (`--- TITLE:`, `--- SOURCE:`, `--- SECTION:` and others);
    a few are a rule of dashes in the text. None is a sung line, and a run
    crosses none of them. The title row is the nearest `--- TITLE:` row
    above, 0 when there is none: a header row of another kind ends a run
    and is not named as a title. One entry for each sung line is kept, not
    one for each run, so reading every file costs the collection's size
    once."""
    out, title, held, last = [], 0, [], None
    for number, row in enumerate(_file_lines(f"song/{name}"), 1):
        text = row.strip()
        if text.startswith("---"):
            if held:
                out.append((title, tuple(held)))
            held, last = [], None
            if text.startswith("--- TITLE:"):
                title = number
        elif text and not text.startswith(("#", "[")):
            held.append((number, text, last == number - 1))
            last = number
    if held:
        out.append((title, tuple(held)))
    return tuple(out)


def _runs_of(name, n, across_stanzas):
    """-> ((first row, title row, (line, ...), last row), ...): every run
    of n neighbouring sung lines of one song in the file `name`, in file
    order (`_song_rows`). Unless `across_stanzas`, the n lines stand on n
    rows running."""
    out = []
    for title, rows in _song_rows(name):
        streak = 0
        for at, (number, _, joined) in enumerate(rows):
            streak = streak + 1 if joined and streak else 1
            if at + 1 >= n and (across_stanzas or streak >= n):
                first = rows[at + 1 - n]
                out.append((first[0], title,
                            tuple(r[1] for r in rows[at + 1 - n:at + 1]),
                            number))
    return tuple(out)


def runs(k, n, tag, where=None, seed_value=None, min_files=MIN_FILES, *,
         language="eng", across_stanzas=False):
    """-> [{"lines": [n sung lines], "file": ..., "row": ..., "title_row":
    ..., "language": ...}, ...]: k runs of n neighbouring sung lines, each
    run inside ONE song.

    A collection file holds many songs. A run crosses no row that begins
    `---` (a title or another header row; `_song_rows`). With
    `across_stanzas` false (the default) its lines are n rows running: no
    stanza mark, note or blank row lies among them. `row` is the first
    line's row number and `title_row` the song's `--- TITLE:` row (None
    when no such row stands above), both as `cite` counts rows, so a run
    can be cited.

    `where` is asked about the whole run, a list of n lines. A file is
    drawn first (without replacement while files last), then a run in it.
    NO TWO RUNS OF ONE CALL SHARE A LINE: a run that overlaps one already
    drawn from its file is passed over.

    THE FLOOR. English runs must span `min_files` files. For another
    language the floor is the smaller of `min_files` and the number of its
    files that hold a run of n lines at all, so a call with no filter is
    never refused for a file too short to hold one. Raises `PoolTooSmall`
    when the runs `where` keeps span fewer files than the floor, or when
    fewer than k runs that share no line can be had."""
    if not tag:
        raise ValueError("a draw needs a tag naming its caller")
    if n < 1 or k < 1:
        raise ValueError("a run has at least one line, and at least one run "
                         "is drawn")
    s = seed() if seed_value is None else int(seed_value)
    runs_of, holding = {}, 0
    for name, _ in _files_of(language):
        found = _runs_of(name, n, bool(across_stanzas))
        holding += bool(found)
        kept = [r for r in found if where is None or where(list(r[2]))]
        if kept:
            runs_of[name] = kept
    files = sorted(runs_of)
    if not holding:
        raise PoolTooSmall(
            f"{tag}: language {language}: no file holds a run of {n} lines"
            + ("" if across_stanzas else
               " on rows running; across_stanzas=True lets stanza marks, "
               "notes and blank rows lie among a run's lines"))
    floor = min_files if language == "eng" else min(min_files, holding)
    if len(files) < floor or not files:
        raise PoolTooSmall(
            f"{tag}: language {language}: the runs of {n} lines the filter "
            f"keeps span {len(files)} of the {holding} files that hold a "
            f"run that long, fewer than {max(floor, 1)}; widen the filter, "
            f"or pass a lower min_files")
    rng = random.Random(f"{s}/{tag}/runs/{n}/{language}")
    left, taken, out, order = {}, {}, [], []
    while len(out) < k:
        if not order:
            order = [f for f in rng.sample(files, len(files))
                     if left.get(f) != []]
            if not order:
                raise PoolTooSmall(
                    f"{tag}: language {language}: {len(out)} runs of {n} "
                    f"lines that share no line can be had from "
                    f"{len(files)} files, fewer than the {k} asked for")
        name = order.pop()
        if name not in left:
            left[name] = list(runs_of[name])
            rng.shuffle(left[name])
        while left[name]:
            row, title, text, last = left[name].pop()
            if all(last < a or row > b for a, b in taken.get(name, ())):
                taken.setdefault(name, []).append((row, last))
                out.append({"lines": list(text), "file": name, "row": row,
                            "title_row": title or None,
                            "language": language})
                break
    return out


def run(n, tag, where=None, seed_value=None, min_files=MIN_FILES, *,
        language="eng", across_stanzas=False):
    """-> one run of n neighbouring sung lines of one song (`runs`)."""
    return runs(1, n, tag, where, seed_value, min_files, language=language,
                across_stanzas=across_stanzas)[0]


def draw_keyed_pairs(n, tag, key, where=None, seed_value=None,
                     min_files=MIN_FILES, *, language="eng"):
    """-> [(line, line), ...]: n pairs of different sung lines from two
    different files to which `key` gives the same key (`key(line)`; None
    for a line it gives no key).

    THE CALLER'S KEY, for what the pronouncing dictionary cannot say: a
    language it does not read, or a property that is not an ending. The key
    must be the caller's own reading of the line, never the judge a test
    is testing.

    A KEY THAT CANNOT MAKE A PAIR MEAN ANYTHING IS REFUSED (ValueError):
    one that gives no line a key, one that gives every keyed line the same
    key (any two lines would pair), and one that gives each line a key of
    its own (no pair exists). A line that several files hold counts once. The first line of a pair is drawn like
    `draw` (a file first, then a line); its partner from a file drawn among
    the other files that hold a line with the same key. Raises
    `PoolTooSmall` when the lines that have a partner span fewer files
    than the floor (`_floor`)."""
    if not tag:
        raise ValueError("a draw needs a tag naming its caller")
    s = seed() if seed_value is None else int(seed_value)
    by_key = {}
    for name, kept in pool(where, language=language).items():
        for line in sorted(set(kept)):
            got = key(line)
            if got is not None:
                by_key.setdefault(got, {}).setdefault(name, []).append(line)
    texts = {k: {line for ls in files_of.values() for line in ls}
             for k, files_of in by_key.items()}
    keyed = sum(len(t) for t in texts.values())
    if not keyed:
        raise ValueError(f"{tag}: the key gives no line of the pool a key")
    if len(by_key) == 1 and keyed > 1:
        raise ValueError(
            f"{tag}: the key gives all {keyed} keyed lines the same key, so "
            f"any two lines would pair and a pair shows nothing")
    if len(by_key) == keyed:
        raise ValueError(
            f"{tag}: the key gives each of the {keyed} keyed lines a key of "
            f"its own, so no two lines pair")
    usable = {}
    for files_of in by_key.values():
        # A line is usable when another file holds a different line with
        # its key: of all (file, line) under the key, those left after
        # taking out its own file and its own text (the line itself is in
        # both, so it is added back).
        held = {(f, line) for f, ls in files_of.items() for line in ls}
        per_file = collections.Counter(f for f, _ in held)
        per_line = collections.Counter(line for _, line in held)
        for f, line in held:
            if len(held) - per_file[f] - per_line[line] + 1 > 0:
                usable.setdefault(f, []).append(line)
    usable = {f: sorted(ls) for f, ls in usable.items()}
    files, floor = sorted(usable), _floor(language, min_files)
    total = len(_files_of(language))
    if len(files) < floor or not files:
        raise PoolTooSmall(
            f"{tag}: language {language}: lines with a keyed partner span "
            f"{len(files)} of {total} files, fewer than {max(floor, 1)}")
    rng = random.Random(f"{s}/{tag}/keyed/{language}")
    out, order = [], []
    while len(out) < n:
        if not order:
            order = rng.sample(files, len(files))
        name = order.pop()
        line = rng.choice(usable[name])
        partners = {f: [l for l in ls if l != line]
                    for f, ls in by_key[key(line)].items() if f != name}
        partners = {f: ls for f, ls in partners.items() if ls}
        other = rng.choice(sorted(partners))
        out.append((line, rng.choice(partners[other])))
    return out


@functools.lru_cache(maxsize=1)
def cmudict():
    """-> {word: phones}: the first reading of every word in the staged
    `cmudict.dict`. Pairs are judged on this directly, never on the
    engine's own rhyme judge, so a test of the judge cannot pick its lines
    with the thing it tests."""
    out = {}
    with open(os.path.join(ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) < 2 or raw.startswith(";;;"):
                continue
            out.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                           tuple(parts[1:]))
    return out


def undecided_stress(readings):
    """True when a word's readings leave its last stress on no one
    syllable, as the engine decides it (`relations._anchor_pos` over the
    readings merged syllable by syllable): the candidates are the
    syllables stressed in some reading with no syllable stressed in every
    reading after them, plus the first syllable when no syllable is
    stressed in every reading. More than one candidate is undecided (two
    syllables read stressed-unstressed in one reading and
    unstressed-stressed in another); a word of one syllable never is.
    Readings of different lengths are not compared here. The engine's
    reader also derives readings from spelling that `cmudict.dict` does
    not list, so a word can still be undecided to the engine alone (1 of
    12,746 keyed end words when this was written; the audit pins that every
    such word is one of those)."""
    marks = [[p[-1] in "12" for p in ph if p[-1].isdigit()]
             for ph in readings]
    if len({len(m) for m in marks}) != 1:
        return False
    sure = [k for k in range(len(marks[0])) if all(m[k] for m in marks)]
    some = [k for k in range(len(marks[0])) if any(m[k] for m in marks)]
    if sure == some:
        return False
    picks = {k for k in some if not any(j > k for j in sure)}
    if not sure:
        picks.add(0)
    return len(picks) > 1


@functools.lru_cache(maxsize=1)
def stress_disputed():
    """-> the words whose readings leave the last stress undecided
    (`undecided_stress`). The engine finds no last-stressed syllable in
    such a line-final word, so it cannot judge an assonance on it; such
    words get no end key."""
    readings = {}
    with open(os.path.join(ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) < 2 or raw.startswith(";;;"):
                continue
            readings.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                                []).append(parts[1:])
    return frozenset(w for w, rs in readings.items()
                     if len(rs) > 1 and undecided_stress(rs))


#: A word: letters of any alphabet (a marked letter does not split it, as
#: the engine reads it) joined by apostrophes. A hyphen parts two words
#: here; a line whose LAST word touches one leaves the pairs (`_bracketed`).
_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*")

#: The hyphens `_bracketed` looks for at a line's last word.
_HYPHENS = "-\u2010\u2011"


_QUOTES = str.maketrans({"\u2019": "'", "\u2018": "'"})


def words_of(line):
    """-> the line's words, lower case, punctuation dropped. A curly
    apostrophe reads as a straight one. A marked letter is a letter of its
    word, as the engine reads it: the dictionary does not read such a word,
    so its line is not `readable`. Split at the mark, its last letters could
    be read as a word of their own, which the engine never reads."""
    return [w.lower() for w in _WORD.findall(line.translate(_QUOTES))]


@functools.lru_cache(maxsize=None)
def _last_word(line):
    return words_of(line)[-1]


def readable(line):
    """True when every word of the line has a reading in `cmudict`."""
    ws = words_of(line)
    return bool(ws) and all(w in cmudict() for w in ws)


def _stressed_at(phones):
    """-> the index of the last primary-stressed vowel (secondary only for a
    word with no primary stress), or None for a reading that stresses no
    vowel. Such a reading (the dictionary's first reading of a small word,
    whose other readings stress it) does not say which vowel a singer
    stresses, and its last vowel can be one the stressed reading does not
    have, so the word gets no key: a pair is lost, never a wrong one
    admitted."""
    vowels = [i for i, p in enumerate(phones) if p[-1].isdigit()]
    # Secondary first would rhyme a word ending ... L OW2 with one on OW1.
    stressed = ([i for i in vowels if phones[i][-1] == "1"]
                or [i for i in vowels if phones[i][-1] == "2"])
    return stressed[-1] if stressed else None


def end_key(line, relation):
    """-> the line's end key, or None: under "rhyme" the last word's phones
    from its last primary-stressed vowel to the end, under "assonance" the
    vowels alone over that same stretch, so AE1 N IY0 and AE1 N share a
    stressed vowel but not an assonance (stress marks dropped). Under
    assonance a vowel followed by R is its own vowel (EH R is not EH), as
    the engine hears it. A word with a stressed vowel AFTER that one (a
    secondary stress late in the word) has no key: it can be rhymed on
    either stress, and the engine may hear it on the other (OW2 against OW0
    is a light rhyme; two words alike from the late stress are an identical
    rhyme), so it is left out of pairs and word draws (6% of the distinct
    end words, 1.7% of their uses). NARROWER THAN THE ENGINE: an R that the
    engine's syllables put at the start of the next syllable (EH1 R IY0)
    marks the vowel here too, so a few assonances the engine accepts are
    left out; a pair is lost, never a wrong one admitted. A word whose
    readings leave its last stress undecided has no key either
    (`stress_disputed`), nor has a word whose reading stresses no vowel
    (`_stressed_at`)."""
    ws = words_of(line)
    phones = cmudict().get(ws[-1]) if ws else None
    if not phones or ws[-1] in stress_disputed():
        return None
    at = _stressed_at(phones)
    if at is None:
        return None
    if any(p[-1] in "12" for p in phones[at + 1:]):
        return None
    if relation == "rhyme":
        return tuple(re.sub(r"\d", "", p) for p in phones[at:])
    return tuple(p[:-1] + ("R" if i + 1 < len(phones) and phones[i + 1] == "R"
                           else "")
                 for i, p in enumerate(phones) if i >= at and p[-1].isdigit())


@functools.lru_cache(maxsize=None)
def onset(word):
    """-> the consonant just before the word's stressed vowel ("" when the
    vowel starts the word or follows a vowel), or None for a word with no
    reading. Two words that rhyme with the SAME onset are an identical
    rhyme (L AY1 T with D IH0 L AY1 T), which a perfect rhyme is not.

    STRICTER THAN THE ENGINE, ON PURPOSE. The engine's identity test
    (RIME_RICHE) compares the whole consonant cluster before the stressed
    vowel; this compares only its last phone. So a pair the engine calls a
    plain rhyme is dropped here when the clusters differ only before that
    phone (S T R EY1 with T R EY1): a pair is lost, never a wrong one
    admitted, since equal clusters end on equal phones. Do not
    loosen it toward the whole cluster without asking the engine."""
    phones = cmudict().get(word)
    if not phones:
        return None
    at = _stressed_at(phones)
    if at is None:
        return None
    before = phones[at - 1] if at > 0 else ""
    return "" if before[-1:].isdigit() else before


_VOWEL_LETTERS = "aeiouy"


def spelled_end(word):
    """-> the word's spelled rime: its letters from the start of the last
    vowel-letter group to the end, a final silent e looked past (C stands
    for consonant letters: CaC -> aC, CouCe -> ouCe, CaCe -> aCe, Cy -> y,
    and Ce -> e, where the e is the word's only vowel letter).
    Two rhyme words with the same spelled rime are a same-spelled ending,
    which the engine bans (HOMEOTELEUTON); this is the letters' own reading,
    not the engine's."""
    w = word.lower()
    i = len(w) - 1
    # The e is looked past only when a vowel letter stands before it: in
    # `be` or `she` the e is the word's one vowel, and its rime.
    if (i > 0 and w[i] == "e" and w[i - 1] not in _VOWEL_LETTERS
            and any(c in _VOWEL_LETTERS for c in w[:i - 1])):
        i -= 1
    while i >= 0 and w[i] not in _VOWEL_LETTERS:
        i -= 1
    if i < 0:
        return w
    while i > 0 and w[i - 1] in _VOWEL_LETTERS:
        i -= 1
    return w[i:]


def _like_spelled(a, b):
    """True when two different one-syllable words share their spelled rime:
    the same spelling from the stressed vowel on, which the engine bans in a
    rhyme (HOMEOTELEUTON). One syllable only, since in a longer word the last
    vowel group need not be the stressed one."""
    return (a != b and syllables(a) == 1 and syllables(b) == 1
            and spelled_end(a) == spelled_end(b))


def initial_onset(word):
    """-> the consonant phones before the word's first vowel, as a tuple
    (empty when it starts on a vowel), or None for a word with no reading."""
    phones = cmudict().get(word)
    if not phones:
        return None
    out = []
    for p in phones:
        if p[-1].isdigit():
            break
        out.append(p)
    return tuple(out)


def final_coda(word):
    """-> the consonant phones after the word's last vowel, as a tuple, or
    None for a word with no reading."""
    phones = cmudict().get(word)
    if not phones:
        return None
    out = []
    for p in reversed(phones):
        if p[-1].isdigit():
            break
        out.append(p)
    return tuple(reversed(out))


def _bracketed(line):
    """True when the line's end word is not plain, so it is left out of
    pairs and word draws: the line holds a parenthesis (the engine reads a
    line that ends on a parenthetical aside as ending on the word before
    it, while the text's last word is inside it), its last word touches a
    hyphen or a digit (the engine reads those as part of the word), or a
    numeral follows it (an edition's line number, which the engine reads as
    the line's end word)."""
    if "(" in line or ")" in line:
        return True
    last = None
    for last in _WORD.finditer(line.translate(_QUOTES)):
        pass
    if last is None:
        return False
    before = line[last.start() - 1] if last.start() else ""
    after = line[last.end()] if last.end() < len(line) else ""
    return ((before in _HYPHENS and before != "") or before.isdigit()
            or (after in _HYPHENS and after != "")
            or any(c.isdigit() for c in line[last.end():]))


def _by_key(relation, where=None):
    """-> {end key: {file name: [line, ...]}}: the readable sung lines
    `where` keeps (all when None), grouped by their end key under
    `relation`. The unfiltered index is built once per relation."""
    if where is None:
        return _index(relation)
    out = {}
    for k, files in _index(relation).items():
        for name, kept in files.items():
            kept = [l for l in kept if where(l)]
            if kept:
                out.setdefault(k, {})[name] = kept
    return out


@functools.lru_cache(maxsize=2)
def _index(relation):
    out = {}
    for name, kept in collection():
        for line in kept:
            if readable(line) and not _bracketed(line):
                k = end_key(line, relation)
                if k is not None:
                    out.setdefault(k, {}).setdefault(name, []).append(line)
    return out


def _pairable(relation, where=None):
    """-> (the index `_by_key` gives, {file name: sorted [line, ...]}): the
    second maps each file to its lines whose end key is held in at least
    two files. Sorted, so a draw depends only on which lines qualify, never
    on the order the index happened to group them in."""
    if where is None:
        return _pairable_all(relation)
    return _pairable_from(_by_key(relation, where), relation)


@functools.lru_cache(maxsize=2)
def _pairable_all(relation):
    return _pairable_from(_by_key(relation), relation)


def _ident(line, relation):
    """What a partner must NOT share with a line: under "rhyme" the last
    word's onset (an identical rhyme is not a rhyme), else the last word."""
    w = _last_word(line)
    return ("onset", onset(w)) if relation == "rhyme" else ("word", w)


def _pairable_from(by_key, relation):
    usable = {}
    for files in by_key.values():
        if len(files) < 2:
            continue
        # A line is usable when some (other file, other identity) holds the
        # same key: of all distinct (file, identity) under this key, those
        # left after taking out its own file and its own identity (counted
        # once in both, so added back).
        held = {(f, _ident(l, relation)) for f, ls in files.items() for l in ls}
        per_file = collections.Counter(f for f, _ in held)
        per_ident = collections.Counter(i for _, i in held)
        for f, ls in files.items():
            for l in ls:
                i = _ident(l, relation)
                if len(held) - per_file[f] - per_ident[i] + 1 > 0:
                    usable.setdefault(f, []).append(l)
    return by_key, {name: sorted(kept) for name, kept in usable.items()}


def draw_pairs(n, tag, relation="rhyme", where=None, seed_value=None,
               min_files=MIN_FILES, spread=False, unlike_spelling=False,
               like_spelling=False, *, language="eng"):
    """-> [(line, line), ...]: n pairs of readable sung lines from two
    different files whose last words differ and share an end key
    (`end_key`, "rhyme" or "assonance").

    The first line of a pair is drawn like `draw` (a file first, then a
    line); its partner from a file drawn among the other files holding a
    line with the same key, or, with `spread`, from a partner word drawn
    evenly among the distinct words that qualify (so common pairings are
    not favoured). With `unlike_spelling` the partner's last word differs
    in its `spelled_end` too; with `like_spelling` (rhyme only) both last
    words are one syllable and share it (`_like_spelled`), the pair the
    engine bans as a same-spelled ending. Raises `PoolTooSmall` when fewer
    than `min_files` files hold a line that has a partner. English only
    (`EnglishOnly`): another language's pairs are `draw_keyed_pairs`."""
    _english_only("draw_pairs", language)
    if relation not in ("rhyme", "assonance"):
        raise ValueError(f"no relation {relation!r}")
    if like_spelling and (unlike_spelling or relation != "rhyme"):
        raise ValueError("like_spelling is a rhyme pair's, without unlike_spelling")
    s = seed() if seed_value is None else int(seed_value)
    by_key, usable = _pairable(relation, where)
    files = sorted(usable)
    if not files or len(files) < min_files:
        raise PoolTooSmall(
            f"{tag}: lines with a {relation} partner span {len(files)} files, "
            f"fewer than {max(min_files, 1)}")
    rng = random.Random(f"{s}/{tag}/{relation}")
    out, order, tries = [], [], 0
    while len(out) < n:
        tries += 1
        if tries > 100 * n + 1000:
            raise PoolTooSmall(f"{tag}: too few {relation} partners")
        if not order:
            order = rng.sample(files, len(files))
        name = order.pop()
        line = rng.choice(usable[name])
        k, mine = end_key(line, relation), _ident(line, relation)
        mine_end = spelled_end(_last_word(line))
        partners = {f: [l for l in ls if _ident(l, relation) != mine and (
                        not unlike_spelling
                        or spelled_end(_last_word(l)) != mine_end) and (
                        not like_spelling
                        or _like_spelled(_last_word(line), _last_word(l)))]
                    for f, ls in by_key[k].items() if f != name}
        partners = {f: ls for f, ls in partners.items() if ls}
        if not partners:
            continue
        if spread:
            # The partner's last word first, evenly over the distinct words
            # that qualify, then a file holding it, then a line: a common
            # pairing is no likelier than a rare one. (Drawn file first, a
            # partner leans to the commonest words, which the engine's
            # MODAL_RHYME ban exists to refuse.)
            by_word = {}
            for f, ls in partners.items():
                for l in ls:
                    by_word.setdefault(_last_word(l), {}).setdefault(f, []).append(l)
            files_of = by_word[rng.choice(sorted(by_word))]
            other = rng.choice(sorted(files_of))
            out.append((line, rng.choice(files_of[other])))
            continue
        other = rng.choice(sorted(partners))
        out.append((line, rng.choice(partners[other])))
    return out


def syllables(text):
    """-> the syllables of `text` by the first dictionary reading of each
    word, or None when a word has no reading."""
    total = 0
    for w in words_of(text):
        phones = cmudict().get(w)
        if phones is None:
            return None
        total += sum(1 for p in phones if p[-1].isdigit())
    return total


@functools.lru_cache(maxsize=1)
def _end_words():
    """-> {file name: sorted [word, ...]}: the distinct last words of each
    file's sung lines that the dictionary reads with a vowel (so every word
    has an end key; a word with no vowel has none). Words for tests are drawn
    from here, so a test's rhyme word is a word songs end lines on."""
    out = {}
    for name, kept in collection():
        ws = sorted(w for w in {_last_word(l) for l in kept
                                if words_of(l) and not _bracketed(l)}
                    & cmudict().keys() if _word_key(w, "rhyme") is not None)
        if ws:
            out[name] = ws
    return out


def _word_pool(where):
    out = {}
    for name, ws in _end_words().items():
        kept = [w for w in ws if where is None or where(w)]
        if kept:
            out[name] = kept
    return out


def draw_words(n, tag, where=None, seed_value=None, min_files=MIN_FILES, *,
               language="eng"):
    """-> [{"word": ..., "file": ...}, ...]: n different words, each the last
    word of a sung line, drawn like `draw` (a file first, then a word in it,
    files without replacement while they last). Raises `PoolTooSmall` when
    the words `where` keeps span fewer than `min_files` files. English
    only (`EnglishOnly`)."""
    _english_only("draw_words", language)
    s = seed() if seed_value is None else int(seed_value)
    words_of_file = _word_pool(where)
    files = sorted(words_of_file)
    if len(files) < min_files:
        raise PoolTooSmall(
            f"{tag}: the words span {len(files)} files, fewer than "
            f"{min_files}; widen the filter")
    distinct = {w for ws in words_of_file.values() for w in ws}
    if len(distinct) < n:
        raise PoolTooSmall(
            f"{tag}: the pool holds {len(distinct)} different words, fewer "
            f"than the {n} asked for")
    rng = random.Random(f"{s}/{tag}/words")
    out, seen, order, tries = [], set(), [], 0
    while len(out) < n:
        tries += 1
        if tries > 100 * n + 1000:
            raise PoolTooSmall(f"{tag}: too few different words")
        if not order:
            order = rng.sample(files, len(files))
        name = order.pop()
        w = rng.choice(words_of_file[name])
        if w not in seen:
            seen.add(w)
            out.append({"word": w, "file": name})
    return out


def draw_word_pairs(n, tag, relation="rhyme", where=None, seed_value=None,
                    min_files=MIN_FILES, spread=False, unlike_spelling=False,
                    like_spelling=False, *, language="eng"):
    """-> [(word, word), ...]: n pairs of different words, each the last word
    of a sung line, from two different files. Under "rhyme" or "assonance"
    the two share that end key (`end_key`); under "none" they share neither
    their rhyme nor their stressed vowel; under "alliteration" they begin on
    the same consonant sound (`initial_onset`) and share neither their rhyme,
    their stressed vowel nor their last consonant sound (`final_coda`), so
    they alliterate and nothing else. `like_spelling`
    keeps rhyme pairs that share their spelled rime (`_like_spelled`). The
    first word is drawn file first; its partner from a file drawn among the
    other files that hold one. Judged on the dictionary, never on the
    engine's judge. English only (`EnglishOnly`)."""
    _english_only("draw_word_pairs", language)
    if relation not in ("rhyme", "assonance", "none", "alliteration"):
        raise ValueError(f"no relation {relation!r}")
    if like_spelling and (unlike_spelling or relation != "rhyme"):
        raise ValueError("like_spelling is a rhyme pair's, without unlike_spelling")
    s = seed() if seed_value is None else int(seed_value)
    words_of_file = _word_pool(where)
    files = sorted(words_of_file)
    if not files or len(files) < min_files:
        raise PoolTooSmall(
            f"{tag}: the words span {len(files)} files, fewer than "
            f"{max(min_files, 1)}; widen the filter")

    by_key = ({} if relation in ("none", "alliteration")
              else _word_index(relation)
              if where is None else _word_index_of(words_of_file, relation))
    rng = random.Random(f"{s}/{tag}/word-pairs/{relation}")
    out, order, tries = [], [], 0
    while len(out) < n:
        tries += 1
        if tries > 100 * n + 1000:
            raise PoolTooSmall(f"{tag}: too few {relation} partners")
        if not order:
            order = rng.sample(files, len(files))
        name = order.pop()
        w = rng.choice(words_of_file[name])
        if relation in ("none", "alliteration"):
            # A partner file first, then a word in it that shares neither
            # the rhyme nor the stressed vowel (and, to alliterate, begins on
            # the same consonant sound and ends on another).
            if relation == "alliteration" and not initial_onset(w):
                continue
            other = rng.choice([f for f in files if f != name])
            v, r = _word_key(w, "assonance")[:1], _word_key(w, "rhyme")
            ws = [x for x in words_of_file[other] if x != w
                  and _word_key(x, "assonance")[:1] != v
                  and _word_key(x, "rhyme") != r
                  and (relation == "none"
                       or (initial_onset(x) == initial_onset(w)
                           and final_coda(x) != final_coda(w)))]
            if ws:
                out.append((w, rng.choice(ws)))
            continue
        partners = {f: [x for x in ws if x != w and (
                        relation != "rhyme" or onset(x) != onset(w)) and (
                        not unlike_spelling or spelled_end(x) != spelled_end(w)) and (
                        not like_spelling or _like_spelled(w, x))]
                    for f, ws in by_key[_word_key(w, relation)].items()
                    if f != name}
        partners = {f: ws for f, ws in partners.items() if ws}
        if not partners:
            continue
        if spread:
            words = sorted({x for ws in partners.values() for x in ws})
            out.append((w, rng.choice(words)))
            continue
        other = rng.choice(sorted(partners))
        out.append((w, rng.choice(partners[other])))
    return out


@functools.lru_cache(maxsize=None)
def _word_key(word, relation):
    return end_key(word, relation)


def _word_index_of(words_of_file, relation):
    """-> {end key: {file name: [word, ...]}} over `words_of_file`."""
    out = {}
    for f, ws in words_of_file.items():
        for x in ws:
            out.setdefault(_word_key(x, relation), {}).setdefault(
                f, []).append(x)
    return out


@functools.lru_cache(maxsize=2)
def _word_index(relation):
    return _word_index_of(_end_words(), relation)


def nonword(tag, seed_value=None, length=5):
    """-> a string of letters that no dictionary reads, drawn by seed: the
    defect for a test that needs an unreadable word, so the defect is not
    typed either."""
    s = seed() if seed_value is None else int(seed_value)
    rng = random.Random(f"{s}/{tag}/nonword")
    while True:
        w = "".join(rng.choice("bcdfghjklmnpqrstvwxz") for _ in range(length))
        if w not in cmudict():
            return w


def _span(text):
    if not text:
        return None, None
    a, _, b = str(text).partition("-")
    return int(a), int(b or a)


def filter_from(words=None, max_chars=None, letters=False, is_readable=False,
                syllable_span=None, plain=False, keyed=False, *,
                language="eng"):
    """-> a `where` built from the command-line filters, or None.
    `syllable_span` ("MIN-MAX") counts syllables by `syllables`, so it also
    keeps only text the dictionary reads. `keyed` keeps a line whose last
    word has an end key and that a pair may use (`end_key`, `_bracketed`):
    a line a grade can hold to a rhyme without refusing it.

    For another `language` only `words` (a count of the line's
    space-separated words) and `max_chars` can be asked. `letters` and
    `plain` keep ASCII letters alone, and `is_readable`, `syllable_span`
    and `keyed` read the English pronouncing dictionary: each is refused by
    name (`EnglishOnly`), where it would otherwise empty the pool and give
    no reason. `words` is refused too (`UnspacedLanguage`) for a language
    most of whose lines hold no space at all, such as the Chinese files:
    every such line counts as one word, so a count would keep next to
    nothing and say nothing about the line's length."""
    if language != "eng":
        english = [name for name, asked in (
            ("letters", letters), ("plain", plain),
            ("is_readable", is_readable), ("syllable_span", syllable_span),
            ("keyed", keyed)) if asked]
        if english:
            raise EnglishOnly(
                f"filter_from({', '.join(english)}) is English only and "
                f"cannot filter language {language!r}: letters and plain "
                f"keep ASCII letters alone; is_readable, syllable_span and "
                f"keyed read the English pronouncing dictionary. words and "
                f"max_chars are the filters for another language")
        if words:
            one, total = _unspaced(language)
            if 2 * one > total:
                raise UnspacedLanguage(
                    f"filter_from(words) counts the words a line's spaces "
                    f"part, and language {language!r} is written without "
                    f"them: {one} of its {total} sung lines hold no space. "
                    f"Use max_chars for a line's length")
    lo, hi = _span(words)
    slo, shi = _span(syllable_span)
    if (lo is None and slo is None and max_chars is None and not letters
            and not is_readable and not plain and not keyed):
        return None

    def where(line):
        n = len(line.split())
        if slo is not None:
            k = syllables(line)
            if k is None or not slo <= k <= shi:
                return False
        return ((lo is None or lo <= n <= hi)
                and (max_chars is None or len(line) <= max_chars)
                and (not letters or _PLAIN.fullmatch(line) is not None)
                and (not plain or _STRICT.fullmatch(line) is not None)
                and (not is_readable or readable(line))
                and (not keyed or (not _bracketed(line)
                                   and end_key(line, "rhyme") is not None)))
    return where


def _parser():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--n", type=int, required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--words")
    ap.add_argument("--max-chars", type=int)
    ap.add_argument("--letters", action="store_true")
    ap.add_argument("--readable", action="store_true")
    ap.add_argument("--plain", action="store_true")
    ap.add_argument("--keyed", action="store_true")
    ap.add_argument("--syllables")
    ap.add_argument("--pairs", choices=("rhyme", "assonance"))
    ap.add_argument("--word-list", action="store_true")
    ap.add_argument("--word-pairs",
                    choices=("rhyme", "assonance", "none", "alliteration"))
    ap.add_argument("--spread", action="store_true")
    ap.add_argument("--unlike-spelling", action="store_true")
    ap.add_argument("--like-spelling", action="store_true")
    ap.add_argument("--nonwords", type=int, default=0)
    return ap


def drawn(argv):
    """-> the one JSON-ready draw the command-line flags `argv` ask for."""
    a = _parser().parse_args(argv)
    where = filter_from(a.words, a.max_chars, a.letters, a.readable,
                        a.syllables, a.plain, a.keyed)
    s = seed() if a.seed is None else a.seed
    out = {"seed": s, "tag": a.tag}
    if a.word_pairs:
        out["word_pairs"] = [list(p) for p in
                             draw_word_pairs(a.n, a.tag, a.word_pairs, where, s,
                                             spread=a.spread,
                                             unlike_spelling=a.unlike_spelling,
                                             like_spelling=a.like_spelling)]
    elif a.word_list:
        out["words"] = draw_words(a.n, a.tag, where, s)
    elif a.pairs:
        out["pairs"] = [list(p) for p in
                        draw_pairs(a.n, a.tag, a.pairs, where, s,
                                   spread=a.spread,
                                   unlike_spelling=a.unlike_spelling,
                                   like_spelling=a.like_spelling)]
    else:
        p = pool(where)
        out.update(pool_files=len(p), pool_lines=sum(map(len, p.values())),
                   lines=draw(a.n, a.tag, where, s))
    out["nonwords"] = [nonword(f"{a.tag}/{i}", s) for i in range(a.nonwords)]
    return out


def main(argv=None):
    """`--batch` reads a JSON list of flag lists on stdin and prints the list
    of their draws, so one start loads the collection and the dictionary once;
    anything else is one draw's flags."""
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--batch"]:
        out = [drawn(flags) for flags in json.load(sys.stdin)]
    else:
        out = drawn(argv)
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
