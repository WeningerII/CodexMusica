"""Production data admission, population conservation, and source reader regressions."""
import collections
import contextlib
import io
import hashlib
import json
import os
import pickle
from pathlib import Path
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

# NO LINE OF VERSE IS TYPED HERE (the owner's ruling of 1 Dec 2026). A real
# line or title a check reads is CITED: read from its corpus file by line
# number and held to the first ten hex digits of its sha256, so a corpus edit
# that moves it fails by name (`corpus_lines.cite`). Other lines and words
# are drawn by seed.
SONG = "song/"


def cited(name, line, digest):
    """-> line `line` of corpus/song/<name>, as the file holds it."""
    return CL.cite(SONG + name, line, digest)


def cited_title(name, line, digest):
    """-> the title a `--- TITLE:` row declares (also one staged as apparatus)."""
    return cited(name, line, digest).split("--- TITLE: ", 1)[1]


def cited_note(name, line, digest):
    """-> the text of a `# APPARATUS:` row."""
    return cited(name, line, digest).split("# APPARATUS: ", 1)[1]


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
import builtins, importlib, os, sys
from pathlib import Path
selected, first, missing, no_package, by_water, with_money = sys.argv[1:]
by_water, with_money = by_water.split(), with_money.split()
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
    assert senses.polysemy("bank") == 0
    assert senses.sense_of("bank", ["river", "bank"]) == "bank"
else:
    # Verify the relocated bytes through the actual stager before loading.
    # An explicit NLTK_DATA is a read override, not a second staging target.
    if "NLTK_DATA" not in os.environ:
        fetch_data.fetch_all()
    assert senses.available(), "staged WordNet/tagger were not found"
    assert nltk.data.path[0] == selected, nltk.data.path
    assert nltk.data.path.count(selected) == 1, nltk.data.path
    assert Path(str(senses._WN.root)) == Path(selected) / "corpora/wordnet"
    assert senses.polysemy("bank") > 1
    assert senses.sense_of("bank", by_water, "n") != senses.sense_of("bank", with_money, "n")
    assert senses._pos(with_money)[1] == "v"
print("WordNet staging contract holds")
'''
        # Two cited lines that end on `bank`, one a river's and one a savings
        # bank, each given as its words (`CL.words_of`); the second word of
        # the money line is a verb.
        by_water = CL.words_of(cited(
            "eng_pah_mrs_marion_manville_pope.txt", 27, "7d6387eaf2"))
        with_money = CL.words_of(cited(
            "eng_british_jean_ingelow.txt", 315, "3808886eec"))
        result = subprocess.run(
            [sys.executable, "-c", script, str(selected), first,
             str(missing), str(no_package), " ".join(by_water),
             " ".join(with_money)], cwd=ROOT, env=env,
            capture_output=True, text=True, timeout=60)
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
        edits_of = [{record["file"]: {int(at): edit for at, edit in record["replacements"].items()}
                     for record in receipt["files"]} for receipt, _ in receipts]
        for k, (receipt, counts) in enumerate(receipts):
            classified = titles = labels = 0
            for record in receipt["files"]:
                path = ROOT / "corpus/song" / record["file"]
                current = path.read_text().splitlines()
                applied = current.copy()  # the file as THIS pass left it
                for later in edits_of[k + 1:]:
                    for at, edit in later.get(record["file"], {}).items():
                        self.assertEqual(applied[at - 1], edit["after"], (path.name, at))
                        applied[at - 1] = edit["before"]
                original = applied.copy()
                edits = edits_of[k][record["file"]]
                kinds = {row.lineno: row.kind for row in normalized_rows(path)}
                for at, edit in edits.items():
                    self.assertEqual(edit["after"], "# APPARATUS: " + edit["before"])
                    self.assertEqual(current[at - 1], edit["after"], (path.name, at))
                    self.assertEqual(kinds[at], "apparatus", (path.name, at))
                    original[at - 1] = edit["before"]
                    labels += int(edit["before"].startswith("["))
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
        stevenson = dict((title, body) for title, _, body in lyric_items(
            ROOT / "corpus/song/eng_british_robert_louis_stevenson.txt"))
        name = "eng_british_robert_louis_stevenson.txt"
        self.assertEqual(len(stevenson[cited_title(name, 118, "bb4b83dc9e")]), 12)
        # A contents-list heading, staged as apparatus:
        self.assertNotIn(cited_title(name, 39, "f95ca0d72f"), stevenson)
        # The actual dedicatory verse:
        self.assertIn(cited_title(name, 16, "027bbb75e1"), stevenson)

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
                with self.subTest(file=record["file"], title_line=item["title_line"],
                                  title=item["title"]):
                    self.assertEqual(items[item["title_line"]], (item["title"], []))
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
        controls = (
            ("eng_british_richard_lovelace.txt", 3351,
             cited_title("eng_british_richard_lovelace.txt", 3351, "dd6ce90a58"),
             [(3353, cited("eng_british_richard_lovelace.txt", 3353, "c687f25d72")),
              (3354, cited("eng_british_richard_lovelace.txt", 3354, "229a8a0c6c"))]),
            ("eng_celtic_robert_burns.txt", 10520,
             cited_title("eng_celtic_robert_burns.txt", 10520, "780595df00"),
             [(10526, cited("eng_celtic_robert_burns.txt", 10526, "fbc399cc0b")),
              (10527, cited("eng_celtic_robert_burns.txt", 10527, "bc96fb7b9c"))]),
        )
        for name, at, title, lines in controls:
            items = {n: (t, [(r.lineno, r.text) for r in body])
                     for t, n, body in lyric_items(ROOT / "corpus/song" / name)}
            self.assertEqual(items[at], (title, lines))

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
        name, lines = sorted(declared.items())[0]
        line = sorted(lines)[0]
        for mutated in ({(name, line): "~" + lines[line]}, {(name, 1): "# "}):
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
        # 2026-10-04, the Otterbein / M-25 closing sitting's final rebuild:
        # 13836 / 248513 -> 13663 / 247781, literal `word` 407 -> 412
        # (+7 hymn line endings, -2 Watts lines the label and apparatus pass
        # marked).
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
        import lyric_harness as lh
        corpus = ROOT / "corpus" / "song"
        herrick = lh.load_lyric_lines(corpus / "eng_british_robert_herrick.txt")
        name = "eng_british_robert_herrick.txt"
        self.assertIn(cited(name, 607, "3cb86aae1d"), herrick)
        self.assertNotIn(cited_note(name, 609, "23a170c3d4"), herrick)
        hemans = lh.load_lyric_lines(corpus / "eng_british_felicia_hemans.txt")
        name = "eng_british_felicia_hemans.txt"
        self.assertIn(cited(name, 1694, "aa6674ebc7"), hemans)
        self.assertNotIn(cited_note(name, 1693, "4031eece98"), hemans)
        self.assertNotIn(cited_note(name, 1729, "b3c4e90cdb"), hemans)
        from quality.lyric_reader import calibration_items
        durfey = list(calibration_items(corpus / "eng_hall_thomas_durfey.txt"))
        # The composer the restored song's title names, read from that title.
        composer = cited_title("eng_hall_thomas_durfey.txt", 17357, "93978a4d80"
                               ).split("Set by Mr. ", 1)[1].split(".", 1)[0]
        second = [body for title, _at, body in durfey if composer in title]
        self.assertEqual(len(second), 1)
        self.assertEqual(len(second[0]), 16, "restored separate song survives deduplication")
        table = (ROOT / "data" / "song_endword_en.tsv").read_text()
        self.assertNotIn("emmett\teng_parlour_daniel_decatur_emmett\t", table)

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
        self.assertNotIn(ROOT / "battery.py", shipped)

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
            # of the unshipped battery, planted in the entry point itself.
            with open(tree / "lyric_harness.py", "a", encoding="utf-8") as entry:
                entry.write("\nimport battery  # planted by test_production_data\n")
            planted = import_all(tree)
            self.assertNotEqual(planted.returncode, 0, "a planted unshipped import went unnoticed")
            self.assertIn("No module named 'battery'", planted.stdout)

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
        deleted = "corpus/song/eng_hymn_watts.txt"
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
        deleted = "corpus/song/eng_hymn_watts.txt"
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
        for name in ["eng_parlour_daniel_decatur_emmett.txt", "eng_british_richard_lovelace.txt",
                     "eng_hymn_watts.txt", "eng_hall_thomas_durfey.txt"]:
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
        path = ROOT / "corpus/song/eng_british_william_blake.txt"
        raw = list(lyric_items(path))
        selected = list(calibration_items(path))
        name = "eng_british_william_blake.txt"
        twice = cited_title(name, 943, "8e33ceecde")
        self.assertEqual(twice, cited_title(name, 1364, "8e33ceecde"))
        once = cited_title(name, 1353, "40e962b82c")
        self.assertEqual(sum(t == twice for t, _, _ in raw), 2)
        self.assertEqual(sum(t == twice for t, _, _ in selected), 1)
        self.assertTrue(any(t == once and len(body) == 8 for t, _, body in selected))
        path = ROOT / "corpus/song/eng_hymn_montgomery.txt"
        selected = {at for _title, at, _body in calibration_items(path)}
        self.assertTrue({47, 821}.issubset(selected), "distinct psalm paraphrases share closing verses")
        with patch.dict(_edition_policy(), {(path.relative_to(ROOT).as_posix(), 47): {
                "title": "wrong title", "body_sha256": "0" * 64, "weight": 1}}):
            with self.assertRaisesRegex(ValueError, "edition drift"):
                list(calibration_items(path))


if __name__ == "__main__":
    unittest.main()
