"""Production data admission, population conservation, and source reader regressions."""
import collections
import contextlib
import functools
import io
import hashlib
import json
import os
import pickle
from pathlib import Path
import random
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quality import provenance as p
from quality import corpus_manifest as cm
from quality import corpus_lines as CL

# NO LINE OF VERSE IS TYPED HERE, AND NO ROW IS CHOSEN BY HAND (the owner's
# rule of 1 Dec 2026; the cited rows went on 7 Dec 2026). A row a check reads
# is drawn by seed from a pool built by a rule over the staged English song
# files (`corpus/song/eng_*.txt`): every title row, every note row, every
# song, every entry a data table declares. Each expected answer is read off
# the drawn row's own form, the file around it and the data tables, never
# asked of the reader under test. Sung lines are drawn by `corpus_lines`.
# The seed is printed once; `LYRIC_DRAW_SEED` draws other rows.
SONG_DIR = ROOT / "corpus" / "song"
#: The row that opens a song, and the mark the staging passes put in front
#: of an editorial row (the row's own text kept after it).
TITLE, NOTE = "--- TITLE:", "# APPARATUS:"
EDITIONS = ROOT / "data" / "calibration_work_editions.json"
print(f"production data: rows drawn at {CL.SEED_ENV}={CL.seed()} "
      f"(set it to draw others)")


@functools.lru_cache(maxsize=1)
def _english_files():
    """-> the English song files, by name, sorted."""
    return tuple(sorted(name for name in os.listdir(SONG_DIR)
                        if name.startswith("eng_") and name.endswith(".txt")))


@functools.lru_cache(maxsize=None)
def _file_rows(name):
    """-> the rows of corpus/song/<name>; row n is item n - 1."""
    return tuple((SONG_DIR / name).read_text(encoding="utf-8").splitlines())


def _sung(text):
    """True for a sung row by the register's rule (`CL.sung_lines`): not
    blank, and not a note (`#`), header (`---`) or stanza mark (`[`)."""
    return bool(text) and not text.startswith(("#", "---", "["))


@functools.lru_cache(maxsize=1)
def _labelled_rows():
    """-> {(file name, row)}: every row `data/lyric_label_prefixes.json`
    declares a printed label in front of."""
    table = json.loads((ROOT / "data/lyric_label_prefixes.json").read_text())
    return frozenset((entry["file"], entry["line"])
                     for entry in table["prefixes"])


@functools.lru_cache(maxsize=None)
def _songs(name):
    """-> ((title row, title, ((row, text), ...), plain), ...): every song
    of the file. A song is a `--- TITLE:` row and the rows under it up to
    the next `--- TITLE:` row; its title is the row's text after the mark,
    and its body its sung rows (`_sung`), each stripped.

    PLAINLY MARKED (`plain`): every stanza mark in it is one whole `[...]`
    with one bracket of each kind, no sung row in it holds a bracket, and no
    sung row in it carries a label the prefix table declares. That is read
    off the rows' form and the table alone; in such a song the reader's
    bracket and label rules have nothing to change."""
    out, song = [], None
    for at, raw in enumerate(_file_rows(name), 1):
        text = raw.strip()
        if text.startswith(TITLE):
            song = [at, text[len(TITLE):].strip(), [], True]
            out.append(song)
        elif song is None or not text or text.startswith(("#", "---")):
            continue
        elif text.startswith("["):
            if not (text.endswith("]") and text.count("[") == 1
                    and text.count("]") == 1):
                song[3] = False
        else:
            if "[" in text or "]" in text or (name, at) in _labelled_rows():
                song[3] = False
            song[2].append((at, text))
    return tuple((at, title, tuple(body), plain)
                 for at, title, body, plain in out)


@functools.lru_cache(maxsize=1)
def _title_rows():
    """-> {file name: [title row, ...]}: every `--- TITLE:` row of every
    English song file."""
    return {name: [song[0] for song in _songs(name)]
            for name in _english_files() if _songs(name)}


def _song_at(name, at):
    """-> the song (`_songs`) whose title row is `at`."""
    return next(song for song in _songs(name) if song[0] == at)


@functools.lru_cache(maxsize=1)
def _plain_files():
    """-> the English files that hold a plainly marked song."""
    return frozenset(name for name in _english_files()
                     if any(song[3] for song in _songs(name)))


@functools.lru_cache(maxsize=1)
def _note_rows():
    """-> {file name: [row, ...]}: every note row (one that begins
    `# APPARATUS:`) of every English song file, a title staged as a note
    (`# APPARATUS: --- TITLE:`) left out."""
    out = {}
    for name in _english_files():
        rows = [at for at, raw in enumerate(_file_rows(name), 1)
                if raw.strip().startswith(NOTE)
                and not raw.strip()[len(NOTE):].strip().startswith(TITLE)]
        if rows:
            out[name] = rows
    return out


@functools.lru_cache(maxsize=1)
def _staged_titles():
    """-> {file name: [row, ...]}: every title row staged as a note (one
    that begins `# APPARATUS: --- TITLE:`)."""
    out = {}
    for name in _english_files():
        rows = [at for at, raw in enumerate(_file_rows(name), 1)
                if raw.strip()[len(NOTE):].strip().startswith(TITLE)
                and raw.strip().startswith(NOTE)]
        if rows:
            out[name] = rows
    return out


def _note_text(name, at):
    """-> the text a note row (`_note_rows`) keeps after its mark."""
    return _file_rows(name)[at - 1].strip()[len(NOTE):].strip()


def _staged_title(name, at):
    """-> the title a staged title row (`_staged_titles`) prints."""
    return _file_rows(name)[at - 1].strip().split(TITLE, 1)[1].strip()


@functools.lru_cache(maxsize=None)
def _beside_notes(step):
    """-> {file name: [row, ...]}: every sung row of a plainly marked song
    with a note row on the very next row toward `step`: right below it
    (`step` 1, the verse just above a note) or right above it (`step` -1,
    the verse just below a note)."""
    out = {}
    for name, notes in _note_rows().items():
        marked = set(notes)
        kept = [at for song in _songs(name) if song[3]
                for at, _text in song[2] if at + step in marked]
        if kept:
            out[name] = kept
    return out


def _draws(members, tag):
    """Yield (file name, member) drawn by seed, without end: the files of
    `members` ({file name: [member, ...]}) in a drawn order, round after
    round, and one member drawn in each. Keyed by (seed, tag), so the same
    seed draws the same rows."""
    rng = random.Random(f"{CL.seed()}/production-data/{tag}")
    files = sorted(name for name, kept in members.items() if kept)
    while True:
        for name in rng.sample(files, len(files)):
            yield name, rng.choice(sorted(members[name]))


def _take(members, k, tag, premise=None, what=None):
    """-> k (file name, member) pairs from `_draws`, passing over each that
    `premise(name, member)` refuses; prints how many were passed over."""
    taken, passed = [], 0
    for name, member in _draws(members, tag):
        if premise is None or premise(name, member):
            taken.append((name, member))
            if len(taken) == k:
                break
        else:
            passed += 1
            if passed > 200 * k:
                raise AssertionError(f"{tag}: the premise refused {passed} "
                                     f"draws in a row ({CL.SEED_ENV}="
                                     f"{CL.seed()})")
    print(f"  {what or tag}: {k} drawn, {passed} passed over by the premise")
    return taken


def _plain_songs(k, tag, members=None):
    """-> [(file name, (title row, title, body)), ...]: k songs drawn by
    their title rows (`_title_rows`, or `members`), a song that is not
    plainly marked passed over."""
    taken = _take(members or _title_rows(), k, tag,
                  lambda name, at: _song_at(name, at)[3],
                  f"{tag}: plainly marked songs")
    return [(name, _song_at(name, at)[:3]) for name, at in taken]


@functools.lru_cache(maxsize=1)
def _edition_table():
    """-> `data/calibration_work_editions.json`, as the file holds it."""
    return json.loads(EDITIONS.read_text(encoding="utf-8"))


@functools.lru_cache(maxsize=1)
def _no_vote():
    """-> {(corpus path, title row)}: every title row the edition table
    gives weight 0 (a printing of a work another printing votes for, or an
    item excluded from the population)."""
    table = _edition_table()
    return frozenset(
        [(work["file"], e["title_line"]) for work in table["works"]
         for e in work["editions"] if e["weight"] == 0]
        + [(e["file"], e["title_line"]) for e in table["excluded"]
           if e["weight"] == 0])


#: How many drawn lines the WordNet probe reads: each one's words are a
#: context, and its end word is a word the probe asks after.
SENSE_LINES = 24


@functools.lru_cache(maxsize=1)
def _sense_lines():
    """-> [[word, ...], ...]: the words (`CL.words_of`) of `SENSE_LINES`
    drawn sung lines of two words or more, for the WordNet probe."""
    return [CL.words_of(line) for line in CL.lines(
        SENSE_LINES, "production-data/wordnet",
        lambda line: len(CL.words_of(line)) > 1)]


def _member(tag):
    """-> the corpus path of one English song file drawn by seed: the
    member a manifest check treats as removed."""
    rng = random.Random(f"{CL.seed()}/production-data/{tag}")
    return "corpus/song/" + rng.choice(_english_files())


def _items(found):
    """-> {title row: (title, [(row, text), ...])} of a reader's items."""
    return {at: (title, [(row.lineno, row.text) for row in body])
            for title, at, body in found}


class ProductionDataTests(unittest.TestCase):
    def _wordnet_probe(self, staged, selected, *, explicit=False,
                       first="senses", missing=False, no_package=False):
        """Cold process: neither NLTK's global loaders nor ambient data can help."""
        import subprocess
        env = {k: v for k, v in os.environ.items()
               if k not in ("LYRIC_STAGED_DATA", "NLTK_DATA")}
        if staged is not None:
            env["LYRIC_STAGED_DATA"] = str(staged)
        if explicit:
            env["NLTK_DATA"] = str(selected)
        script = '''
import builtins, importlib, json, os, sys
from pathlib import Path
selected, first, missing, no_package, drawn = sys.argv[1:]
drawn = json.loads(drawn)
if no_package == "True":
    original_import = builtins.__import__
    def without_nltk(name, *args, **kwargs):
        if name == "nltk" or name.startswith("nltk."):
            raise ImportError("nltk deliberately absent")
        return original_import(name, *args, **kwargs)
    builtins.__import__ = without_nltk
else:
    import nltk
    # Include duplicate lower-priority entries: the shared loader must put
    # the selected directory first exactly once, even if NLTK imported first.
    nltk.data.path[:] = [selected + "/absent", selected, selected]
importlib.import_module("quality." + first)
from quality import senses, features, fetch_data
if missing == "True":
    assert not senses.available()
    assert senses.sense_resource() is None
    for words in drawn:
        assert senses.polysemy(words[-1]) == 0, words
        assert senses.sense_of(words[-1], words) == words[-1], words
else:
    # Verify the relocated bytes through the actual stager before loading.
    # An explicit NLTK_DATA is a read override, not a second staging target.
    if "NLTK_DATA" not in os.environ:
        fetch_data.fetch_all()
    assert senses.available(), "staged WordNet/tagger were not found"
    assert nltk.data.path[0] == selected, nltk.data.path
    assert nltk.data.path.count(selected) == 1, nltk.data.path
    assert Path(str(senses._WN.root)) == Path(selected) / "corpora/wordnet"
    # The expected answers are nltk's own, read from the staged files the
    # lines above pinned, never `senses`: WordNet's synsets, the Penn tags
    # of nltk's tagger mapped to WordNet's parts of speech by their first
    # letter, and the synset nltk's `lesk` (gloss overlap with the context)
    # picks for a noun of two or more senses, named by its lexicographer
    # file (a word of fewer is its own sense).
    from nltk.corpus import wordnet as wn
    from nltk.wsd import lesk
    penn = {"N": "n", "V": "v", "J": "a", "R": "r"}
    def field(word, words):
        if len(wn.synsets(word, pos="n")) < 2:
            return word
        got = lesk(list(words), word, "n")
        return got.lexname() if got is not None else word
    # Targets: the drawn end words whose noun senses lie in two or more
    # lexicographer files, so a context can move the answer.
    targets = [words[-1] for words in drawn
               if len({s.lexname() for s in wn.synsets(words[-1], pos="n")}) > 1]
    assert targets, "CONTROL: no drawn end word is a noun of two fields"
    for words in drawn:
        assert senses.polysemy(words[-1]) == len(wn.synsets(words[-1])), words
        assert senses._pos(words) == [penn.get(tag[:1]) for _, tag in nltk.pos_tag(words)], words
        for target in targets[:3]:
            assert senses.sense_of(target, words, "n") == field(target, words), (target, words)
print("WordNet staging contract holds")
'''
        result = subprocess.run(
            [sys.executable, "-c", script, str(selected), first,
             str(missing), str(no_package), json.dumps(_sense_lines())],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_wordnet_uses_shared_staging_in_both_import_orders(self):
        from quality.features import NLTK_DIR
        source = Path(os.path.abspath(NLTK_DIR))
        self._wordnet_probe(None, source)
        with tempfile.TemporaryDirectory() as directory:
            staged = Path(directory) / "staged"
            selected = staged / "nltk"
            selected.mkdir(parents=True)
            for name in ("corpora", "taggers"):
                shutil.copytree(source / name, selected / name)
            for first in ("senses", "features", "fetch_data"):
                with self.subTest(first=first):
                    self._wordnet_probe(staged, selected, first=first)

    def test_wordnet_honors_explicit_nltk_directory_before_shared_default(self):
        from quality.features import NLTK_DIR
        with tempfile.TemporaryDirectory() as directory:
            staged = Path(directory) / "empty-staging"
            selected = Path(directory) / "explicit-nltk"
            shutil.copytree(NLTK_DIR, selected)
            self._wordnet_probe(staged, selected, explicit=True)

    def test_wordnet_missing_resources_keep_sense_capability_absent(self):
        from quality.features import NLTK_DIR
        source = Path(os.path.abspath(NLTK_DIR))
        for present in ("corpora", "taggers", None):
            with self.subTest(present=present), tempfile.TemporaryDirectory() as directory:
                staged = Path(directory)
                selected = staged / "nltk"
                selected.mkdir()
                if present:
                    shutil.copytree(source / present, selected / present)
                self._wordnet_probe(staged, selected, missing=True)
        self._wordnet_probe(None, source, missing=True, no_package=True)

    #: Every `# APPARATUS:` annotation pass, oldest first, with the
    #: (rows, titles, section labels) it classified. A later pass may annotate
    #: further rows of a file an earlier pass touched, so each receipt is read
    #: against its file with every LATER pass reverted — the text that pass
    #: was written about — and must account for its own rows exactly.
    #: A receipt stores places, not text (since 2026-12-10): each annotated
    #: line is read from its file at its line number, and the line before the
    #: annotation is that line without its `# APPARATUS: ` prefix. The body
    #: hash each receipt recorded before its pass checks every line so read.
    APPARATUS_RECEIPTS = (
        ("data/english_nonlyric_apparatus.json", (253, 9, 136)),
        ("data/english_apparatus_m25_2026-10-04.json", (1639, 0, 1642)),
        ("data/english_apparatus_labels_2026-10-04.json", (1344, 0, 323)),
        ("data/english_apparatus_residue_2026-10-15.json", (33, 0, 14)),
    )

    def test_nonlyric_annotations_preserve_source_text_and_all_other_lyrics(self):
        import lyric_harness as lh
        from quality.lyric_reader import lyric_items, normalized_rows, calibration_items
        receipts = [(json.loads((ROOT / name).read_text()), counts)
                    for name, counts in self.APPARATUS_RECEIPTS]
        mark = "# APPARATUS: "
        edits_of = [{record["file"]: {int(at) for at in record["replacements"]}
                     for record in receipt["files"]} for receipt, _ in receipts]
        for k, (receipt, counts) in enumerate(receipts):
            classified = titles = labels = 0
            for record in receipt["files"]:
                path = ROOT / "corpus/song" / record["file"]
                current = path.read_text().splitlines()
                applied = current.copy()  # the file as THIS pass left it
                for later in edits_of[k + 1:]:
                    for at in later.get(record["file"], set()):
                        self.assertTrue(applied[at - 1].startswith(mark), (path.name, at))
                        applied[at - 1] = applied[at - 1][len(mark):]
                original = applied.copy()
                edits = edits_of[k][record["file"]]
                kinds = {row.lineno: row.kind for row in normalized_rows(path)}
                for at in edits:
                    self.assertTrue(applied[at - 1].startswith(mark), (path.name, at))
                    self.assertEqual(kinds[at], "apparatus", (path.name, at))
                    original[at - 1] = applied[at - 1][len(mark):]
                    labels += int(original[at - 1].startswith("["))
                # The receipt also records whole-file application hashes. This
                # enduring check allows independent header-provenance corrections.
                start = record["source_start_line"] - 1
                self.assertEqual(hashlib.sha256(("\n".join(original[start:]) + "\n").encode()).hexdigest(),
                                 record["before_body_sha256"], path.name)
                with patch.object(lh, "read_lyric_text", return_value="\n".join(original) + "\n"):
                    before = list(lyric_items(path))
                expected = []
                for title, at, body in before:
                    kept = [row for row in body if row.lineno not in edits]
                    classified += len(body) - len(kept)
                    if at in edits:
                        self.assertEqual(kept, [], (path.name, title))
                        titles += 1
                    else:
                        expected.append((title, at, kept))
                with patch.object(lh, "read_lyric_text", return_value="\n".join(applied) + "\n"):
                    self.assertEqual(list(lyric_items(path)), expected, path.name)
                list(calibration_items(path))  # All explicit edition identities resolve.
            self.assertEqual((classified, titles, labels), counts, receipt["date"])
        # TITLE ROWS, DRAWN. The title row of a plainly marked song
        # (`_songs`) is one item, at that row, with the title the row prints
        # and the song's sung rows, and so its number of lines, as its body.
        # CONTROL: plainly marked songs stand in at least `CL.MIN_FILES`
        # files, so the premise never narrows the draw to a handful.
        self.assertGreaterEqual(len(_plain_files()), CL.MIN_FILES)
        for name, (at, title, body) in _plain_songs(6, "items"):
            items = _items(lyric_items(SONG_DIR / name))
            self.assertEqual(items.get(at), (title, list(body)), (name, at))
        # A title row staged as a note (`# APPARATUS: --- TITLE:`, a
        # contents-list heading) is no item and no item's title. Premise: the
        # title it prints is not also printed on a title row of its file; a
        # staged title that is, is passed over.
        for name, at in _take(
                _staged_titles(), 2, "staged-titles",
                lambda name, at: _staged_title(name, at)
                not in {song[1] for song in _songs(name)}):
            items = _items(lyric_items(SONG_DIR / name))
            kinds = {row.lineno: row.kind
                     for row in normalized_rows(SONG_DIR / name)}
            self.assertEqual(kinds[at], "apparatus", (name, at))
            self.assertNotIn(at, items, (name, at))
            self.assertNotIn(_staged_title(name, at),
                             {title for title, _ in items.values()},
                             (name, at))

    def test_m25_residue_is_exact_and_keeps_the_two_verse_controls(self):
        from quality.lyric_reader import lyric_items, normalized_rows
        receipt = json.loads((ROOT / "data/english_apparatus_residue_2026-10-15.json").read_text())
        item_count = line_count = mark_count = 0
        for record in receipt["files"]:
            path = ROOT / "corpus/song" / record["file"]
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), record["after_sha256"])
            items = {at: (title, body) for title, at, body in lyric_items(path)}
            rows = {row.lineno: row for row in normalized_rows(path)}
            checked = set()
            for item in record["items"]:
                # The title is read at its line; the whole-file hash above
                # pins it, so the receipt stores no copy of it.
                with self.subTest(file=record["file"], title_line=item["title_line"]):
                    title, body = items[item["title_line"]]
                    self.assertTrue(title)
                    self.assertEqual(body, [])
                    next_title = min((at for at in items if at > item["title_line"]),
                                     default=max(rows) + 1)
                    marks = [int(at) for at, edit in record["replacements"].items()
                             if item["title_line"] < int(at) < next_title
                             and edit["reason"] == "stanza-label-attached-only-to-apparatus"]
                    self.assertTrue(marks)
                    for at in item["lyric_lines"] + marks:
                        with self.subTest(line=at):
                            self.assertEqual(rows[at].kind, "apparatus")
                            self.assertNotIn(at, checked)
                            checked.add(at)
                    item_count += 1
                    line_count += len(item["lyric_lines"])
                    mark_count += len(marks)
            self.assertEqual(checked, {int(at) for at in record["replacements"]})
        self.assertEqual((item_count, line_count, mark_count), (13, 33, 14))
        # THE VERSE CONTROLS, every one the receipt names (no row is chosen
        # here): the review kept each as sung, so its title row is one item
        # whose title is the one that row prints and whose body is exactly
        # the rows the receipt lists, with the text the file holds there.
        controls = receipt["excluded_verse_controls"]
        self.assertEqual(len(controls), 2)
        for control in controls:
            name, at = control["file"], control["title_line"]
            head = _file_rows(name)[at - 1].strip()
            self.assertTrue(head.startswith(TITLE), (name, at))
            self.assertEqual(
                _items(lyric_items(SONG_DIR / name))[at],
                (head[len(TITLE):].strip(),
                 [(n, _file_rows(name)[n - 1].strip())
                  for n in control["lines"]]), (name, at))

    def test_label_prefixes_strip_exactly_and_refuse_drift(self):
        """A label in front of sung words is declared per line and stripped by
        the reader to exactly the words after it; a drifted line or a declared
        line that is no longer lyric refuses rather than reading wrong."""
        import lyric_harness as lh
        from quality import lyric_reader as LR
        table = json.loads((ROOT / "data/lyric_label_prefixes.json").read_text())
        declared = collections.defaultdict(dict)
        for entry in table["prefixes"]:
            declared[entry["file"]][entry["line"]] = entry["prefix"]
        self.assertEqual(sum(map(len, declared.values())), 348)
        for name, lines in sorted(declared.items()):
            path = ROOT / "corpus/song" / name
            raw = path.read_text().splitlines()
            rows = {row.lineno: row for row in LR.normalized_rows(path)}
            for line, prefix in lines.items():
                staged = lh.normalise_bracket_spans(raw[line - 1].strip(), str(path)).strip()
                self.assertTrue(staged.startswith(prefix), (name, line))
                self.assertEqual(rows[line].kind, "lyric", (name, line))
                self.assertEqual(rows[line].text, staged[len(prefix):].strip(), (name, line))
        # One declaration drawn by seed (its file first), and a row of that
        # file that no reader takes for sung (blank, a note or a header row):
        # a drifted label refuses, and so does a label declared on that row.
        rng = random.Random(f"{CL.seed()}/production-data/label-prefix")
        name = rng.choice(sorted(declared))
        line = rng.choice(sorted(declared[name]))
        unsung = rng.choice([at for at, raw in enumerate(_file_rows(name), 1)
                             if not raw.strip()
                             or raw.strip().startswith(("#", "---"))])
        prefix = declared[name][line]
        for mutated in ({(name, line): "~" + prefix}, {(name, unsung): prefix}):
            with patch.object(LR, "_label_prefixes", lambda m=mutated: m):
                with self.assertRaises(ValueError):
                    list(LR.normalized_rows(ROOT / "corpus/song" / name))
        draft = Path(tempfile.mkdtemp()) / name  # same name, outside the corpus
        draft.write_text((ROOT / "corpus/song" / name).read_text())
        self.assertEqual(next(r for r in LR.normalized_rows(draft) if r.lineno == line).text,
                         lh.normalise_bracket_spans(draft.read_text().splitlines()[line - 1].strip(), str(draft)).strip())

    def test_cold_archive_staging_downloads_verifies_and_installs(self):
        from quality import fetch_data as staging
        import zipfile
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "source.zip"
            payload = b'{"model": "fixture"}'
            with zipfile.ZipFile(archive, "w") as zipped:
                zipped.writestr("fixture/model.json", payload)
            asset = {"id": "fixture", "base": "staged", "runtime": True,
                     "url": archive.as_uri(), "archive_sha256": staging.sha256(archive),
                     "directory": "nltk/taggers/fixture", "files": [
                         {"path": "nltk/taggers/fixture/model.json", "bytes": len(payload),
                          "sha256": hashlib.sha256(payload).hexdigest()}]}
            staged = root / "staged"
            with patch.object(staging, "DATA", str(staged)), \
                 patch.object(staging, "_ASSETS", {"fixture": asset}), \
                 patch.object(staging, "nltk_data_dir"):
                staging.fetch_all()
                self.assertEqual((staged / asset["files"][0]["path"]).read_bytes(), payload)
                self.assertEqual(staging.file_errors(asset, staged), [])
                self.assertEqual(list(staged.rglob("*.part")), [])
                self.assertEqual(list(staged.rglob("lyric-stage-*")), [])
                archive.unlink()
                staging.fetch_all()  # Verified warm install needs no source archive.

    def test_default_staging_never_fetches_optional_research_or_legacy_models(self):
        from quality import fetch_data as staging
        assets = {key: {"id": key, "base": "staged", "runtime": key == "current",
                       "url": "https://example.invalid/" + key,
                       "files": [{"path": key, "sha256": "0" * 64}]}
                  for key in ("current", "concreteness", "tagger_legacy", "punkt_tab")}
        with patch.object(staging, "_ASSETS", assets), patch.object(staging, "_get") as get, \
             patch.object(staging, "nltk_data_dir"):
            staging.fetch_all()
            self.assertEqual([c.args[0].rsplit("/", 1)[1] for c in get.call_args_list], ["current"])
            get.reset_mock()
            staging.fetch_all(runtime=False)
            self.assertEqual([c.args[0].rsplit("/", 1)[1] for c in get.call_args_list],
                             ["current", "concreteness"])
            self.assertFalse(staging.HISTORICAL_ASSETS & {a["id"] for a in staging.manifest()["assets"]})

    def test_missing_research_norms_names_explicit_research_staging(self):
        from quality import features as f
        with tempfile.TemporaryDirectory() as directory, patch.object(f, "DATA", directory), \
             patch.object(f, "nltk_data_dir", return_value=directory), \
             patch.object(f, "_tagger", return_value=lambda words: []):
            f.staged_resources_or_refuse(require_concreteness=False)
            output = io.StringIO()
            with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as error:
                f.staged_resources_or_refuse(require_concreteness=True)
            self.assertEqual(error.exception.code, 2)
            self.assertIn("quality/fetch_data.py --research", output.getvalue())

    def test_song_frequency_literal_header_words_and_author_exclusion(self):
        from quality import frequency as frequency
        with tempfile.TemporaryDirectory() as directory, patch.object(frequency, "DATA", directory):
            root = Path(directory)
            (root / "song_endword_en.tsv").write_text(
                "# source fixture\nword\tauthor\tcount\n"
                "word\tU\t7\nword\tV\t11\nbird\tU\t2\n"
                "a\tU\t3\nca\tU\t4\nthe\tU\t5\na\tV\t2\nca\tV\t2\n")
            (root / "song_rhymepair_en.tsv").write_text(
                "a\tb\tauthor\tcount\na\tca\tU\t2\na\tthe\tU\t1\n"
                "a\tca\tV\t2\nbird\tword\tU\t5\n")
            layer = frequency.FrequencyLayer()
            layer.declare(frequency.LAYER._sources["eng-song"])
            ranks = layer.ranks("eng-song", scoring=frequency.UNSEEN)
            self.assertEqual(ranks["word"], 0)
            self.assertIn("a", ranks)
            self.assertEqual(dict(layer.conditional("eng-song", "a", scoring=frequency.UNSEEN)),
                             {"ca": 4, "the": 1})
            self.assertEqual(dict(layer.conditional("eng-song", "a", scoring="U")), {"ca": 2})
            self.assertEqual(dict(layer.conditional("eng-song", "word", scoring="V")), {"bird": 5})

    def test_song_frequency_refuses_bad_headers_counts_and_partial_cache(self):
        from quality import frequency as frequency
        good_end = "word\tauthor\tcount\na\tU\t2\nca\tU\t2\n"
        good_pair = "a\tb\tauthor\tcount\na\tca\tU\t1\n"
        bad_ends = ["", "word\tauthor\tcounts\n", "word\tU\t7\n",
                    good_end + "word\tauthor\tcount\n", good_end + "word\tU\n",
                    good_end + "a\tU\t1\n", good_end + "word\t\t1\n"]
        bad_ends += [good_end + "word\tU\t" + value + "\n"
                     for value in ("0", "-1", "nan", "1.5", "", " 1")]
        bad_pairs = ["", good_pair + "a\tb\tauthor\tcount\n",
                     good_pair + "a\tca\tU\t1\n",
                     "a\tb\tauthor\tcount\nca\ta\tU\t1\n",
                     "a\tb\tauthor\tcount\na\tmissing\tU\t1\n",
                     "a\tb\tauthor\tcount\na\tca\tOTHER\t1\n"]
        with tempfile.TemporaryDirectory() as directory, patch.object(frequency, "DATA", directory):
            root = Path(directory)
            for end, pair in [(bad, good_pair) for bad in bad_ends] + [(good_end, bad) for bad in bad_pairs]:
                with self.subTest(end=end, pair=pair):
                    (root / "song_endword_en.tsv").write_text(end)
                    (root / "song_rhymepair_en.tsv").write_text(pair)
                    layer = frequency.FrequencyLayer()
                    layer.declare(frequency.LAYER._sources["eng-song"])
                    with self.assertRaises(ValueError):
                        layer.ranks("eng-song", scoring=frequency.UNSEEN)
                    self.assertEqual(layer._song, {})
                    (root / "song_endword_en.tsv").write_text(good_end)
                    (root / "song_rhymepair_en.tsv").write_text(good_pair)
                    self.assertEqual(dict(layer.conditional("eng-song", "a", scoring=frequency.UNSEEN)),
                                     {"ca": 1})

    def test_song_frequency_live_population_includes_literal_word(self):
        from quality import frequency as frequency
        layer = frequency.FrequencyLayer()
        source = frequency.LAYER._sources["eng-song"]
        layer.declare(source)
        end, pair, _ = layer._song_tables(source)
        # 2026-10-04, the M-25 closing sitting's final rebuild:
        # 13836 / 248513 -> 13663 / 247781, literal `word` 407 -> 412
        # (+7 hymn line endings, -2 lines of one hymn file the label and
        # apparatus pass marked).
        # 2026-10-15, the M-25 editorial residue (#564/#572): 13663 / 247781
        # -> 13660 / 247762, literal `word` unchanged at 412.
        self.assertEqual((len(end), sum(sum(per.values()) for per in end.values())), (13660, 247762))
        self.assertEqual(sum(end["word"].values()), 412)
        self.assertEqual(set(pair["a"]), {"ca", "the"})

    def test_optional_norms_do_not_disable_or_change_any_requested_floor_feature(self):
        from quality import features as f
        from quality import corpus_lines as CL
        floor_features = ("mattr", "function_word_ratio")
        full = f.QualityFeatures()
        # Any two lines serve: they are drawn by seed from the song
        # collection (no line is typed; the owner's rule, 1 Dec 2026).
        lines = CL.lines(2, "production-data/floor-features")
        expected = full.extract(lines, features=floor_features)
        with tempfile.TemporaryDirectory() as directory, patch.object(f, "DATA", directory):
            limited = f.QualityFeatures(lex=full.lex, features=floor_features)
            self.assertEqual(limited.extract(lines), expected)
            self.assertEqual(set(limited.extract(lines)), set(floor_features))
            with self.assertRaisesRegex(ValueError, "unavailable"):
                limited.extract(lines, features=("concreteness_mean",))
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as error:
                f.QualityFeatures(lex=full.lex)
            self.assertEqual(error.exception.code, 2, "all-feature research request still refuses missing norms")

        with patch.object(full, "_predictability", side_effect=AssertionError("unused expensive scorer")), \
             patch.object(full, "_inversions", side_effect=AssertionError("unused inversion scorer")):
            self.assertEqual(full.extract(lines, features=floor_features), expected)
            self.assertEqual(set(full.extract([], features=floor_features)), set(floor_features))

    def test_the_tagger_prepends_its_directory_once_and_keeps_it_first(self):
        """Two properties, and the second is why the obvious fix is wrong.

        `_tagger` used to `insert(0, where)` unconditionally, appending a
        duplicate on every call -- measured at 8 path entries becoming 11 over
        three `row_provenance` calls. Bounded rather than hot, so it changed no
        answer; M-259 adding a fourth call site is what made it worth fixing.

        The tempting guard is `if where not in nltk.data.path`. It keeps the
        list short and quietly loses the contract: a copy already sitting
        further down STAYS there, and some earlier entry decides which model
        loads. So this asserts BOTH that the list stops growing and that the
        staged directory is still index 0 -- the second is the half a bare
        membership guard fails.
        """
        import nltk
        from quality.features import _tagger, nltk_data_dir

        staged = nltk_data_dir()
        _tagger()
        settled = list(nltk.data.path)
        for _ in range(5):
            _tagger()
        self.assertEqual(nltk.data.path, settled, 'the search path grew')
        self.assertEqual(nltk.data.path.count(staged), 1)
        self.assertEqual(nltk.data.path[0], staged)

        # And it must reclaim first place from wherever it has drifted to,
        # which is exactly what a membership guard would decline to do.
        nltk.data.path.remove(staged)
        nltk.data.path.insert(len(nltk.data.path), staged)
        _tagger()
        self.assertEqual(nltk.data.path[0], staged)
        self.assertEqual(nltk.data.path.count(staged), 1)

    def test_structure_parts_bind_source_and_comparator(self):
        from quality import structure_census as census
        with tempfile.TemporaryDirectory() as directory:
            # Two drawn lines (two songs): the file's one sung line, then
            # another in its place.
            before, after = CL.lines(2, "production-data/structure-parts")
            path = Path(directory) / "eng_fixture.txt"
            path.write_text(f"--- TITLE: song\n{before}\n")
            first = census.part_fingerprint(path, "judge-a")
            self.assertNotEqual(first, census.part_fingerprint(path, "judge-b"))
            path.write_text(f"--- TITLE: song\n{after}\n")
            self.assertNotEqual(first, census.part_fingerprint(path, "judge-a"))

    def test_release_manifest_refuses_ambiguous_decisions_and_file_shapes(self):
        from quality import release_assets as assets
        import copy
        original = assets.manifest()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            for key, bad in (("runtime", "false"), ("files", [])):
                value = copy.deepcopy(original)
                value["assets"][0][key] = bad
                path.write_text(json.dumps(value))
                with self.assertRaises(ValueError):
                    assets.manifest(path)
            for key, bad in (("path", "../outside"), ("bytes", True), ("sha256", "x" * 64)):
                value = copy.deepcopy(original)
                value["assets"][0]["files"][0][key] = bad
                path.write_text(json.dumps(value))
                with self.assertRaises(ValueError):
                    assets.manifest(path)

    def test_sqlite_field_cache_eviction_preserves_exact_values_and_namespaces(self):
        import sqlite3
        from quality.field_store import SQLiteFields, BoundedCache
        database = sqlite3.connect(":memory:")
        database.execute("CREATE TABLE fields (fingerprint TEXT, word TEXT, value BLOB, PRIMARY KEY(fingerprint,word))")
        cache = SQLiteFields(database, "judge-a", 1)
        # Four different drawn words: two keys and the two words they hold.
        key_a, key_b, held_a, held_b = (d["word"] for d in CL.draw_words(
            4, "production-data/field-cache"))
        first, second = [(held_a, 1, .99)], [(held_b, 2, .91)]
        cache[key_a], cache[key_b] = first, second
        self.assertEqual(len(cache.decoded), 1)
        self.assertEqual(cache[key_a], first)
        self.assertEqual(cache[key_b], second)
        self.assertEqual(set(cache), {key_a, key_b})
        other = SQLiteFields(database, "judge-b", 1)
        self.assertNotIn(key_a, other)
        with self.assertRaises(KeyError):
            other[key_a]
        projection = BoundedCache(1)
        projection[key_a], projection[key_b] = [held_a], [held_b]
        self.assertEqual(list(projection), [key_b])
        database.close()

    def test_field_checkpoint_rejects_executable_pickle_globals(self):
        from quality.field_store import decode_field
        value = [(CL.draw_words(1, "production-data/pickled")[0]["word"], 4, .8)]
        self.assertEqual(decode_field(pickle.dumps(value)), value)
        with self.assertRaisesRegex(ValueError, "primitive values only"):
            decode_field(pickle.dumps(os.system))

    def test_editorial_staging_removes_prose_and_preserves_adjacent_verse(self):
        # Drawn rows: a note row is no sung line, a sung row beside a note
        # row is one, and a plainly marked song stays whole in the
        # calibration population unless the edition table gives its title
        # row no vote.
        import lyric_harness as lh
        from quality.lyric_reader import normalized_rows, calibration_items
        # NOTE ROWS. A drawn note row is read as apparatus, and its text is
        # none of the file's sung lines. Premise: that text is not also a
        # sung row of the file (`_sung`); a note that is, is passed over.
        for name, at in _take(
                _note_rows(), 4, "notes",
                lambda name, at: _note_text(name, at) not in {
                    raw.strip() for raw in _file_rows(name)
                    if _sung(raw.strip())}):
            kinds = {row.lineno: row.kind
                     for row in normalized_rows(SONG_DIR / name)}
            self.assertEqual(kinds[at], "apparatus", (name, at))
            self.assertNotIn(_note_text(name, at),
                             lh.load_lyric_lines(SONG_DIR / name), (name, at))
        # THE VERSE BESIDE A NOTE. A drawn sung row of a plainly marked song
        # standing right above a note row, and one standing right below one
        # (`_beside_notes`), are read as sung, with the text the file holds.
        for step, tag in ((1, "above-notes"), (-1, "below-notes")):
            for name, at in _take(_beside_notes(step), 3, tag):
                text = _file_rows(name)[at - 1].strip()
                rows = {row.lineno: row
                        for row in normalized_rows(SONG_DIR / name)}
                self.assertEqual((rows[at].kind, rows[at].text),
                                 ("lyric", text), (name, at))
                self.assertIn(text, lh.load_lyric_lines(SONG_DIR / name),
                              (name, at))
        # THE CALIBRATION POPULATION. A drawn plainly marked song is kept
        # whole, title and every sung row, unless the edition table gives
        # its title row weight 0 (`_no_vote`, read from the table itself).
        for name, (at, title, body) in _plain_songs(4, "calibration"):
            selected = _items(calibration_items(SONG_DIR / name))
            unvoted = ("corpus/song/" + name, at) in _no_vote()
            self.assertEqual(selected.get(at),
                             None if unvoted else (title, list(body)),
                             (name, at))
        # THE END-WORD TABLE COUNTS NO NAME FROM A FILE'S OWN HEADER. Every
        # word of every English file's own name (the words after its region)
        # that ends none of the file's sung lines (`CL.collection`) has no row
        # under that file in `data/song_endword_en.tsv`; no file is chosen.
        counted = set()
        for row in (ROOT / "data" / "song_endword_en.tsv").read_text(
                encoding="utf-8").splitlines():
            if row and not row.startswith(("#", "word\t")):
                word, author, _count = row.split("\t")
                counted.add((word, author))
        for name, lines in CL.collection():
            author = name[:-len(".txt")]
            ends = {CL.words_of(line)[-1] for line in lines
                    if CL.words_of(line)}
            for word in set(author.split("_")[2:]) - ends:
                self.assertNotIn((word, author), counted)

    def test_release_gate_binds_decision_and_exact_bytes(self):
        from quality import release_assets as r
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / "data"
            data.mkdir()
            payload = data / "fixture.txt"
            payload.write_text("approved bytes")
            record = {"id": "fixture", "base": "root", "runtime": True, "decision": "approved",
                      "files": [{"path": "data/fixture.txt", "bytes": payload.stat().st_size,
                                 "sha256": hashlib.sha256(payload.read_bytes()).hexdigest()}]}
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"version": 1, "assets": [record]}))
            self.assertTrue(r.inventory(root=root, staged=data, manifest_path=manifest)["ok"])
            record["decision"] = "unresolved"
            manifest.write_text(json.dumps({"version": 1, "assets": [record]}))
            self.assertFalse(r.inventory(root=root, staged=data, manifest_path=manifest)["ok"])
            record["decision"] = "approved"
            manifest.write_text(json.dumps({"version": 1, "assets": [record]}))
            payload.write_text("corrupted bytes")
            self.assertFalse(r.inventory(root=root, staged=data, manifest_path=manifest)["ok"])

    def test_release_gate_loads_the_installed_tagger_and_refuses_probe_errors(self):
        import subprocess
        from quality import release_assets as r

        staged_source = Path(os.environ.get("LYRIC_STAGED_DATA") or ROOT / "data")
        asset = next(item for item in r.manifest()["assets"] if item["id"] == "tagger_eng")
        injected = """
import builtins, os, runpy, sys
from pathlib import Path
fault, approved, *sys.argv = sys.argv[1:]
sys.path.insert(0, str(Path(sys.argv[0]).parent))
original_env = os.environ.get("NLTK_DATA")
if fault == "ModuleNotFoundError":
    original_import = builtins.__import__
    def unavailable(name, *args, **kwargs):
        if name == "nltk":
            raise ModuleNotFoundError("deliberately missing package")
        return original_import(name, *args, **kwargs)
    builtins.__import__ = unavailable
else:
    import nltk
    from nltk.tag.perceptron import PerceptronTagger
    original_search = nltk.data.path[:]
    def unavailable(*args, **kwargs):
        assert nltk.data.path == [approved]
        if fault == "LookupError":
            raise LookupError("injected model load failure")
        raise RuntimeError("injected model load failure")
    PerceptronTagger.load_from_json = unavailable
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    assert os.environ.get("NLTK_DATA") == original_env
    if fault != "ModuleNotFoundError":
        assert nltk.data.path == original_search
"""
        with tempfile.TemporaryDirectory() as directory:
            env = {name: value for name, value in os.environ.items()
                   if name not in ("NLTK_DATA", "LYRIC_STAGED_DATA")}
            source = Path(directory) / "source"
            source_data = source / "data"
            source_data.mkdir(parents=True)
            (source / "lyric_harness.py").write_text("# runtime fixture\n")
            (source_data / "runtime_assets.json").write_text(
                json.dumps({"version": 1, "assets": [asset]}))
            installed = Path(directory) / "installed"
            assembly = subprocess.run(
                [sys.executable, r.__file__, "--root", str(source),
                 "--staged-data", str(staged_source), "--assemble", str(installed)],
                env=env, capture_output=True, text=True, check=False)
            self.assertEqual(assembly.returncode, 0, assembly.stdout + assembly.stderr)
            self.assertTrue(json.loads(assembly.stdout)["ok"])

            data = installed / "data"
            approved = data / "nltk"
            args = [r.__file__, "--root", str(installed), "--staged-data", str(data)]
            def check(*options, interpreter=(), child_env=env):
                result = subprocess.run([sys.executable, *interpreter, *args, *options],
                                        env=child_env, capture_output=True, text=True, check=False)
                return result

            result = check("--check")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            ready = json.loads(result.stdout)
            self.assertTrue(ready["ok"])

            # A different byte-valid install cannot satisfy this check.
            alternate = dict(env, NLTK_DATA=str(staged_source / "nltk"))
            result = check("--check", child_env=alternate)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("production NLTK_DATA must name", json.loads(result.stdout)["errors"][0])

            for fault, message in (("LookupError", "POS tag probe failed"),
                                   ("RuntimeError", "POS tag probe failed"),
                                   ("ModuleNotFoundError", "NLTK package import failed")):
                with self.subTest(fault=fault):
                    interpreter = ["-c", injected, fault, str(approved)]
                    result = check("--check", interpreter=interpreter)
                    self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                    refused = json.loads(result.stdout)
                    self.assertFalse(refused["ok"])
                    self.assertEqual(refused["errors"], [f"tagger_eng: {message} ({fault})"])
                    self.assertEqual(refused["assets"], ready["assets"])
                    self.assertEqual(refused["manifest_sha256"], ready["manifest_sha256"])
                    result = check("--integrity", interpreter=interpreter)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(json.loads(result.stdout), ready)

    def test_staging_refuses_nonempty_corruption_and_empty_package_dirs(self):
        from quality import fetch_data as staging
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bad = root / "norms.txt"
            bad.write_text("not the declared norms")
            with patch.object(staging, "download_to", side_effect=AssertionError("network must not run")):
                with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                    staging._get("https://example.invalid/fixture", bad, "0" * 64)
            package = root / "nltk" / "taggers" / "fixture"
            package.mkdir(parents=True)
            asset = {"id": "fixture", "base": "staged", "runtime": True,
                     "directory": "nltk/taggers/fixture", "files": [
                         {"path": "nltk/taggers/fixture/model.json", "bytes": 1, "sha256": "0" * 64}]}
            with patch.object(staging, "DATA", str(root)), patch.object(staging, "_ASSETS", {"fixture": asset}):
                with self.assertRaisesRegex(ValueError, "missing"):
                    staging.fetch_all(runtime=True)

    def test_release_root_selects_its_own_manifest_for_assembly_and_cli(self):
        from quality import release_assets as r
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "source"
            data = root / "data"
            data.mkdir(parents=True)
            (root / "quality").mkdir()
            (root / "lyric_harness.py").write_text("# runtime fixture\n")
            payload = data / "fixture.txt"
            payload.write_text("root-specific approved bytes")
            record = {"id": "fixture", "base": "root", "runtime": True, "decision": "approved",
                      "files": [{"path": "data/fixture.txt", "bytes": payload.stat().st_size,
                                 "sha256": hashlib.sha256(payload.read_bytes()).hexdigest()}]}
            source_manifest = data / "runtime_assets.json"
            source_manifest.write_text(json.dumps({"version": 1, "assets": [record]}))
            self.assertEqual(r.verify_asset("fixture", root=root, staged=data), record)
            target = Path(directory) / "assembled"
            self.assertTrue(r.assemble(target, root=root, staged=data)["ok"])
            installed_manifest = target / "data" / "runtime_assets.json"
            self.assertEqual(source_manifest.read_bytes(), installed_manifest.read_bytes())
            args = [sys.executable, r.__file__, "--root", str(target),
                    "--staged-data", str(target / "data"), "--check"]
            before = subprocess.run(args, capture_output=True, text=True, check=False)
            self.assertEqual(before.returncode, 0, before.stdout + before.stderr)
            record["decision"] = "unresolved"
            installed_manifest.write_text(json.dumps({"version": 1, "assets": [record]}))
            after = subprocess.run(args, capture_output=True, text=True, check=False)
            self.assertEqual(after.returncode, 2, after.stdout + after.stderr)
            result = json.loads(after.stdout)
            self.assertFalse(result["ok"])
            self.assertIn("unresolved", " ".join(result["errors"]))
            self.assertEqual(result["manifest_sha256"], r.sha256(installed_manifest))

    def test_every_module_the_runtime_reaches_imports_inside_the_shipped_tree(self):
        """The image ships `release_assets.runtime_modules` and no other code.

        Production qualification run 36223006454 (main be562b45) failed every
        capacity cell on `grade`: `quality/chance_rate.py` had gained a
        module-level `import battery`, `battery.py` is not shipped, and the
        source tree -- where every other suite runs -- has it. So this builds
        the runtime tree from the same list `assemble` copies (code only: on
        2026-09-26 every reached module imports without data) and imports, in
        a clean process rooted there, every module reachable by import from
        the image's two Python entry points: `lyric_harness.py` (CLI and warm
        worker) and `quality/verify_capacity.py` (the build-time proof).
        Imports inside functions count as reachable, because the runtime
        calls them; importing each reached module runs exactly the code the
        image runs at import. Then it plants that defect's shape in the tree
        and requires the check to go red, so a check that cannot fail does
        not pass here.
        """
        import ast
        import subprocess
        from quality import release_assets as r
        shipped = r.runtime_modules(ROOT)
        self.assertIn(ROOT / "quality" / "chance_rate.py", shipped)
        # ~~`battery.py`~~ was the unshipped example until it was deleted
        # (2026-12-08); a test module is never shipped.
        self.assertNotIn(ROOT / "quality" / "test_production_data.py", shipped)

        def resolve(name):
            parts = name.split(".")
            for base in (ROOT, ROOT / "quality"):
                for path in (base.joinpath(*parts).with_suffix(".py"),
                             base.joinpath(*parts, "__init__.py")):
                    if path.is_file():
                        return path
            return None

        def module_name(path):
            parts = list(path.relative_to(ROOT).with_suffix("").parts)
            return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)

        entries = [ROOT / "lyric_harness.py", ROOT / "quality" / "verify_capacity.py"]
        reached, pending = set(), list(entries)
        while pending:
            path = pending.pop()
            if path in reached:
                continue
            reached.add(path)
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
                for name in names:
                    target = resolve(name)
                    # Only shipped modules are walked: an unshipped one
                    # reached at import time fails the import below, and one
                    # reached only inside a research CLI's function is that
                    # CLI's business, not the image's.
                    if target is not None and target in shipped:
                        pending.append(target)
        self.assertGreater(len(reached), 40, "the reachability walk found too little to mean anything")
        names = sorted(module_name(path) for path in reached)

        script = (
            "import importlib, sys, traceback\n"
            "tree = sys.argv[1]\n"
            "sys.path[:] = [tree] + [p for p in sys.path if p not in ('', '.')]\n"
            "failed = []\n"
            "for name in sys.argv[2:]:\n"
            "    try:\n"
            "        module = importlib.import_module(name)\n"
            "    except BaseException:\n"
            "        failed.append(name + ': ' + traceback.format_exc().strip().splitlines()[-1])\n"
            "        continue\n"
            "    if not module.__file__.startswith(tree):\n"
            "        failed.append(name + ': imported from outside the shipped tree: ' + module.__file__)\n"
            "print('\\n'.join(failed))\n"
            "sys.exit(1 if failed else 0)\n")
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}

        def import_all(tree):
            return subprocess.run([sys.executable, "-c", script, str(tree), *names],
                                  cwd=tree, env=env, capture_output=True, text=True, timeout=300)

        with tempfile.TemporaryDirectory() as directory:
            tree = Path(directory) / "lyric-harness"
            for source in shipped:
                destination = tree / source.relative_to(ROOT)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
            result = import_all(tree)
            self.assertEqual(result.returncode, 0,
                             f"of {len(names)} modules the runtime reaches, these do not import in "
                             f"the shipped tree (ship what they need through quality/release_assets.py, "
                             f"or stop the runtime importing it):\n{result.stdout}{result.stderr}")
            # THE MUTATION: the defect as it shipped, one module-level import
            # of an unshipped module, planted in the entry point itself. (It
            # shipped as `import battery`; `battery.py` was deleted 2026-12-08,
            # so the planted module is this test file, which the source tree
            # has and the image does not.)
            with open(tree / "lyric_harness.py", "a", encoding="utf-8") as entry:
                entry.write("\nfrom quality import test_production_data  # planted by test_production_data\n")
            planted = import_all(tree)
            self.assertNotEqual(planted.returncode, 0, "a planted unshipped import went unnoticed")
            self.assertIn("test_production_data", planted.stdout)

    def test_missing_item_source_cannot_bypass_terms_by_date(self):
        gate = p.ProvenanceGate(sources={}, authority={
            "old": p.AuthorRecord("old", 1700, verification_source="printed_authority:fixture")})
        for item in [p.Item("a", "eng", "missing", author_key="old"),
                     p.Item("b", "eng", "missing", pub_year=1800)]:
            self.assertEqual(gate.admit(item)[0], p.REJECT_UNDECLARED_SOURCE)

    def test_anonymous_publication_needs_matching_evidence(self):
        source = p.Source("declared", publication_year=1800)
        gate = p.ProvenanceGate(sources={"declared": source}, authority={})
        item = p.Item("a", "eng", "declared", pub_year=1700)
        self.assertEqual(gate.admit(item)[0], p.REJECT_UNVERIFIED_PUBLICATION)
        source.publication_evidence = "Fixture title page gives 1800"
        self.assertEqual(gate.admit(item)[0], p.REJECT_UNVERIFIED_PUBLICATION)
        item.pub_year = 1800
        self.assertEqual(gate.admit(item)[0], p.ADMIT_PUBLICATION_VERIFIED)
        item.pub_year = 1700
        item.publication_evidence = "Fixture separate first publication gives 1700"
        self.assertEqual(gate.admit(item)[0], p.ADMIT_PUBLICATION_VERIFIED)

    def test_corpus_hash_gate_checks_snapshot_and_local_declaration_independently(self):
        from quality import audit_corpus as audit
        from types import SimpleNamespace
        rel = "corpus/song/eng_fixture.txt"
        source = SimpleNamespace(route=lambda _file, _rel: (audit.ROUTE_HEADER, "upstream"), blobs={})
        file = SimpleNamespace(md5="a" * 32, sha256="b" * 64)
        snapshot = {rel: (file.md5, 2, "2026-09-08")}
        self.assertEqual(audit.check_hash([(rel, file)], source, snapshot=snapshot), [])
        missing = audit.check_hash([(rel, file)], source, snapshot={})
        self.assertTrue(any(f.severity == audit.WARN for f in missing))
        drifted = {rel: ("c" * 32, 2, "2026-09-08")}
        self.assertTrue(any(f.severity == audit.FAIL for f in
                            audit.check_hash([(rel, file)], source, snapshot=drifted)))
        source.route = lambda _file, _rel: (audit.ROUTE_LOCAL, "local:" + rel)
        source.blobs["local:" + rel] = "md5 " + "c" * 32
        self.assertTrue(any(f.severity == audit.FAIL for f in
                            audit.check_hash([(rel, file)], source, snapshot=snapshot)))
        source.blobs["local:" + rel] = "md5 " + file.md5
        self.assertEqual(audit.check_hash([(rel, file)], source, snapshot=snapshot), [])
        self.assertTrue(any(f.severity == audit.FAIL for f in
                            audit.check_hash([(rel, file)], source, snapshot=drifted)))

    def test_enclitic_audit_counts_disjoint_spellings_without_false_dominance(self):
        from quality import audit_corpus as audit
        from types import SimpleNamespace
        # THE FIVE TEXTS ARE DRAWN LINES, chosen by the two patterns the
        # audit itself counts with (`LH._SPACED_ENCLITIC`, and a word
        # character and then one of `LH.ENCLITICS`), never by its findings.
        # A SPACED line holds one spaced enclitic and none attached, as some
        # editions print them; an ATTACHED line the reverse; a NEITHER line
        # holds an apostrophe and no enclitic of either kind.
        import re
        import lyric_harness as LH
        attached_re = re.compile(r"\w(" + "|".join(
            re.escape(e) for e in LH.ENCLITICS) + r")\b", re.I)

        def counts(line):
            text = LH.fold_apostrophes(line)
            return (len(LH._SPACED_ENCLITIC.findall(text)),
                    len(attached_re.findall(text)))

        def marked(line):
            return "'" in LH.fold_apostrophes(line)

        spaced = CL.lines(5, "production-data/enclitic-spaced",
                          lambda l: marked(l) and counts(l) == (1, 0))
        attached = CL.lines(6, "production-data/enclitic-attached",
                            lambda l: marked(l) and counts(l) == (0, 1))
        neither = CL.lines(1, "production-data/enclitic-neither",
                           lambda l: marked(l) and counts(l) == (0, 0))
        texts = {
            "spaced": "\n".join(spaced[:3]),
            "attached": "\n".join(attached[:3]),
            "tie": "\n".join([attached[3], spaced[3]]),
            "mostly_attached": "\n".join(attached[4:6] + [spaced[4]]),
            "neither": neither[0],
        }
        # is_license mirrors CorpusFile's own rule -- `basename.endswith(
        # ".LICENSE.txt")` -- and every path here is ordinary verse, so it is
        # False. The stand-in must carry it because declared_language() reads
        # it before anything else; without it this suite dies on an
        # AttributeError rather than measuring the enclitic census.
        files = [("corpus/song/eng_" + name + ".txt",
                  SimpleNamespace(text=value, header_fields=lambda: {}, is_license=False))
                 for name, value in texts.items()]
        findings = audit.check_enclitic_convention(files, None)
        self.assertEqual(len(findings), 2)
        self.assertIn("attached-only 1, spaced-only 1, both 2", findings[0].what)
        self.assertEqual(findings[1].path, "corpus/song/eng_spaced.txt")
        self.assertIn("3 spaced against 0 attached", findings[1].what)

    def test_audit_main_honors_explicit_argv_shape_gate(self):
        from quality import audit_corpus as audit
        with patch.object(audit, "audit", return_value=([], [])), \
                patch.object(audit, "_verify_shape", return_value=7) as verify, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(audit.main(["--verify-shape"]), 7)
        verify.assert_called_once_with([], [])

    def test_corpus_snapshot_refuses_duplicate_weak_and_unbound_rows(self):
        from quality import corpus_manifest as manifest
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.tsv"
            header = "file\tmd5\tlines\tsnapshot\n"
            row = "corpus/song/eng_fixture.txt\t" + "a" * 32 + "\t2\t2026-09-08\n"
            with patch.object(manifest, "MANIFEST", str(path)):
                path.write_text(header + row)
                self.assertEqual(len(manifest.read_manifest()), 1)
                for bad in (header, header + row + row, header + row.replace("a" * 32, "abcd"),
                            header + row.replace("corpus/song/", "../"),
                            header + row.replace("\t2\t", "\t-2\t"),
                            header + row.replace("2026-09-08", "2026-99-08")):
                    path.write_text(bad)
                    with self.assertRaises(ValueError):
                        manifest.read_manifest()

    def test_snapshot_actual_cli_publishes_a_bound_pair_and_preserves_it_on_owner_failure(self):
        import subprocess
        import shutil
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "harness"
            quality = root / "quality"
            quality.mkdir(parents=True)
            (root / "data").mkdir()
            (root / "corpus" / "song").mkdir(parents=True)
            (root / "corpus" / "song" / "eng_fixture.txt").write_text("--- TITLE: fixture\nA line\n")
            (quality / "__init__.py").write_text("")
            (quality / "lyric_reader.py").write_text("def population_fingerprint(): return 'fixture-reader'\n")
            script = quality / "corpus_manifest.py"
            shutil.copyfile(cm.__file__, script)
            for _label, module in cm.CALIBRATED:
                (quality / (module.split('.')[-1] + '.py')).write_text(
                    "from pathlib import Path\ndef corpus_files():\n"
                    " return [str(Path(__file__).resolve().parents[1] / 'corpus/song/eng_fixture.txt')]\n")
            def run(*args):
                return subprocess.run([sys.executable, str(script), *args], cwd=directory,
                                      capture_output=True, text=True, check=False)
            published = run("--write", "2026-09-08")
            self.assertEqual(published.returncode, 0, published.stdout + published.stderr)
            manifest = root / "data" / "calibration_manifest.tsv"
            population = root / "data" / "calibration_populations.json"
            original = manifest.read_bytes(), population.read_bytes()
            self.assertEqual(run("--check").returncode, 0)
            manifest.write_text(manifest.read_text().replace("2026-09-08", "2026-09-09"))
            split = run("--check")
            self.assertEqual(split.returncode, 2, split.stdout + split.stderr)
            self.assertIn("different publications", split.stdout)
            manifest.write_bytes(original[0])
            (quality / "capacity.py").write_text("def corpus_files(): raise ValueError('planted owner failure')\n")
            failed = run("--write", "2026-09-10")
            self.assertEqual(failed.returncode, 2, failed.stdout + failed.stderr)
            self.assertEqual((manifest.read_bytes(), population.read_bytes()), original)

    def test_removed_english_member_still_owes_every_previous_adoption(self):
        deleted = _member("removed-member")
        self.assertEqual({module for _label, module in cm.CALIBRATED}, {
            "quality.meter_bands", "quality.build_song_frequency",
            "quality.structure_census", "quality.capacity"})
        historical = {module: [deleted] for _label, module in cm.CALIBRATED}
        with patch.object(cm, "_population", return_value=set()):
            hits, unaskable = cm.readoption_owed([deleted], historical)
        self.assertFalse(unaskable)
        self.assertEqual(len(hits), len(cm.CALIBRATED))
        self.assertTrue(all(inside == [deleted] for _label, inside in hits))
        with patch.object(cm, "_population", return_value=set()):
            self.assertEqual(cm.readoption_owed(["corpus/song/non_unrelated.txt"], historical), ([], []))

    def test_check_carries_deleted_members_into_readoption(self):
        deleted = _member("deleted-member")
        captured = []
        def owed(drifted):
            captured.extend(drifted)
            return [("meter bands", [deleted])], []
        with patch.object(cm, "read_manifest", return_value={deleted: ("old", 1, "old")}), \
             patch.object(cm, "scan", return_value=[]), patch.object(cm, "readoption_owed", owed), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cm.check(), 3)
        self.assertEqual(captured, [deleted])
        self.assertIn("RE-ADOPTION IS OWED", out.getvalue())
        self.assertNotIn("NO RE-ADOPTION", out.getvalue())

    def test_current_calibration_readers_match_runtime_source_rows(self):
        import lyric_harness as lh
        from quality import meter_bands as mb, structure_census as sc
        from quality.lyric_reader import normalized_rows, calibration_items
        # Every English song file, so no file is chosen: the readers agree
        # on all of them.
        for name in _english_files():
            path = ROOT / "corpus" / "song" / name
            expected = lh.load_lyric_lines(path)
            self.assertEqual([r.text for r in normalized_rows(path) if r.kind == "lyric"], expected)
            expected = [row.text for _title, _at, body in calibration_items(path) for row in body]
            self.assertEqual([text for _number, text in mb.lyric_lines(path)], expected)
            self.assertEqual([text for body in sc.items_of(path) for text in body], expected)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plain.txt"
            one, other = CL.lines(2, "production-data/indented",
                                  CL.filter_from("3-6", plain=True))
            path.write_text(f"[VERSE]\n  {one}\n\n[CHORUS]\n    {other}\n")
            self.assertEqual(lh.load_lyric_lines(path, with_indent=True), [(2, one), (4, other)])

    def test_explicit_work_votes_preserve_sources_and_distinct_shared_titles(self):
        from quality.lyric_reader import lyric_items, calibration_items, _edition_policy
        # Every entry is drawn by seed from `data/calibration_work_editions.json`
        # (read here, never through the reader) or from the title rows, and
        # each answer is read off the table and the files.
        table = _edition_table()
        rng = random.Random(f"{CL.seed()}/production-data/editions")

        def read(rel):
            path = ROOT / rel
            return list(lyric_items(path)), list(calibration_items(path))

        def printed(rel, title):
            """-> the title rows of `rel` that print `title`."""
            return [song[0] for song in _songs(Path(rel).name)
                    if song[1] == title]

        # A WORK OF SEVERAL PRINTINGS. Every printing is a source item at the
        # row the table names, with its title; the calibration population
        # keeps the printing with the vote and no other.
        for work in rng.sample(table["works"], 2):
            raw, selected = read(work["file"])
            raw_at = {at: title for title, at, _ in raw}
            kept = {at for _, at, _ in selected}
            for edition in work["editions"]:
                self.assertEqual(raw_at.get(edition["title_line"]),
                                 edition["title"], work["work_id"])
                self.assertEqual(edition["title_line"] in kept,
                                 edition["weight"] == 1, work["work_id"])
        # ONE TITLE PRINTED TWICE OR MORE, its printings one work: the source
        # reader keeps each printing and the population drops the ones the
        # table gives no vote.
        work = rng.choice([w for w in table["works"]
                           if len({e["title"] for e in w["editions"]}) == 1])
        title = work["editions"][0]["title"]
        rows = printed(work["file"], title)
        self.assertGreater(len(rows), 1, work["work_id"])
        raw, selected = read(work["file"])
        self.assertEqual(sum(t == title for t, _, _ in raw), len(rows))
        self.assertEqual(sum(t == title for t, _, _ in selected), len(rows)
                         - sum((work["file"], at) in _no_vote() for at in rows))
        # A TITLE PRINTED TWICE OR MORE THAT THE TABLE NAMES NOWHERE: a shared
        # title alone never merges items, so each printing stays in both.
        named = ({(w["file"], e["title_line"]) for w in table["works"]
                  for e in w["editions"]}
                 | {(e["file"], e["title_line"]) for e in table["excluded"]}
                 | {(d["file"], at) for d in table["distinct_reviewed"]
                    for at in d["title_lines"]})
        shared = collections.defaultdict(list)
        for name in _english_files():
            rel = "corpus/song/" + name
            by_title = collections.defaultdict(list)
            for song in _songs(name):
                by_title[song[1]].append(song[0])
            shared[name] = sorted(
                title for title, ats in by_title.items() if len(ats) > 1
                and not any((rel, at) in named for at in ats))
        (name, title), = _take(shared, 1, "unnamed-twice",
                               what="titles printed twice, named nowhere")
        rel = "corpus/song/" + name
        raw, selected = read(rel)
        for found in (raw, selected):
            self.assertEqual(sum(t == title for t, _, _ in found),
                             len(printed(rel, title)), name)
        # A SONG OF A FILE THE TABLE NAMES, ITS OWN TITLE ROW NAMED NOWHERE:
        # a plainly marked one is kept whole.
        files = {Path(rel).name for rel, _ in named}
        for name, (at, title, body) in _plain_songs(
                1, "unnamed-song",
                {name: [at for at in ats
                        if ("corpus/song/" + name, at) not in named]
                 for name, ats in _title_rows().items() if name in files}):
            self.assertEqual(
                _items(calibration_items(SONG_DIR / name)).get(at),
                (title, list(body)), (name, at))
        # PRINTINGS THE TABLE REVIEWED AS DISTINCT WORKS are all kept.
        for entry in rng.sample(table["distinct_reviewed"], 2):
            kept = {at for _, at, _ in read(entry["file"])[1]}
            self.assertTrue(set(entry["title_lines"]).issubset(kept), entry)
        # DRIFT. A drawn title row of a plainly marked song refuses when it
        # is declared with its own title and a body digest that is not its
        # body's, or with its body's digest and the title of another drawn
        # song. Premise: that other title is not its own; a song whose title
        # is, is passed over.
        (name, (at, title, body)), = _plain_songs(1, "drift")
        (elsewhere, at_other), = _take(
            _title_rows(), 1, "drift-title",
            lambda n, a: _song_at(n, a)[1] != title, "another title")
        other = _song_at(elsewhere, at_other)[1]
        path = SONG_DIR / name
        rel = path.relative_to(ROOT).as_posix()
        digest = hashlib.sha256("\n".join(text for _, text in body)
                                .encode()).hexdigest()
        for drifted in ({"title": title, "body_sha256": "0" * 64, "weight": 1},
                        {"title": other, "body_sha256": digest, "weight": 1}):
            with patch.dict(_edition_policy(), {(rel, at): drifted}):
                with self.assertRaisesRegex(ValueError, "edition drift"):
                    list(calibration_items(path))


if __name__ == "__main__":
    unittest.main()
