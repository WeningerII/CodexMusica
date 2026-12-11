"""Reader adapter parity, source mapping and restart acceptance tests.

NO TYPED SONG TEXT (the owner's rule, 1 Dec 2026). Every lyric line, word and
rhyme pair these tests read is drawn by seed from the song collection through
`quality/corpus_lines.py`, one tag per test (`self.tag`), and `self.note`
prints the seed so a failure replays. Lines a test needs exactly, because
they are real source text in another language (known-answer phonology), are
CITED: read by file and line number at test time, so this file holds none.
Fixture words that must be unreadable, or read by the fixture lexicon, are
drawn non-words (`corpus_lines.nonword`); their readings are phone data."""
import copy
import functools
import itertools
import json
import os
import random
import re
import unittest
from unittest.mock import patch

from library.analysis import AnalysisSession, runtime_identity, resolve_detail_records
from library.contracts import canonical_json, json_safe, method_id
from library.registry import build_registry
from quality import corpus_lines as CL
from quality import relations as RL
from quality.phonology import get

_FIXTURE_RUNTIME = runtime_identity()


def source(text, language="eng"):
    return {"reading_unit_id": "caller-owned-fixture:" + language,
            "reading_revision": "fixture-v1", "language": language, "text": text}


# ---------------------------------------------------------------- drawing
_SIMPLE = re.compile(r"[A-Za-z][A-Za-z ,.;:!?]*")
_CORPUS = os.path.join(os.path.dirname(CL.SONG_DIR))


@functools.lru_cache(maxsize=1)
def _entries():
    """The engine's lexicon entries ({word: [phones, ...]}), read as data: the
    dictionary's own readings, never the engine's judgement."""
    from quality.phonology.eng import English
    return English()._lexicon().entries


def _nsyl(reading):
    return sum(1 for p in reading if p[-1].isdigit())


def _rime(phones):
    """The phones from the last primary-stressed vowel (else secondary, else
    last vowel) to the end, stress marks dropped: the dictionary's rhyme key."""
    vowels = [i for i, p in enumerate(phones) if p[-1].isdigit()]
    stressed = ([i for i in vowels if phones[i][-1] == "1"]
                or [i for i in vowels if phones[i][-1] == "2"])
    at = (stressed or vowels)[-1]
    return tuple(re.sub(r"\d", "", p) for p in phones[at:])


def _tail(phones):
    """The last vowel's phones to the end, stress marks dropped."""
    at = max(i for i, p in enumerate(phones) if p[-1].isdigit())
    return tuple(re.sub(r"\d", "", x) for x in phones[at:])


def _is_disputed(word):
    """A word whose readings differ in syllable count (262 song-ending words)."""
    return word in _entries() and len({_nsyl(r) for r in _entries()[word]}) > 1


def _lone(word):
    """A word with exactly one reading: no merged set, no dispute."""
    return word in _entries() and len(_entries()[word]) == 1


def _simple(line):
    return _SIMPLE.fullmatch(line) is not None and CL.readable(line)


def _calm(line):
    """A simple line none of whose words the dictionary reads in two syllable
    counts."""
    return _simple(line) and not any(_is_disputed(w) for w in CL.words_of(line))


def _short(line, low=3, high=6):
    return low <= len(line.split()) <= high


def _ends_in(word):
    """[(file, line), ...]: the sung lines of the collection that end in
    `word` (a scan, not a cache: the index would stay resident)."""
    return [(name, line) for name, lines in CL.collection() for line in lines
            if line.rstrip(" ,.;:!?\"'-").lower().endswith(word)
            and CL.words_of(line)[-1:] == [word]]


def _end_words_files():
    """{last word: {file}} over the pool `CL.draw_words` draws from
    (`CL._end_words`: line-final words the dictionary reads, bracketed lines
    left out), so a cell counted here as spanning `CL.MIN_FILES` files is one
    the draw can fill. Until 2026-12-11 this counted every sung line's last
    word: one cell (UH D Z) then spanned 50 files here and 48 in the draw's
    pool, and the figure-edge test raised PoolTooSmall whenever the shuffled
    grids reached that cell first (the grids' order followed set iteration,
    so it moved from run to run)."""
    out = {}
    for name, words in CL._end_words().items():
        for w in words:
            out.setdefault(w, set()).add(name)
    return out


def _cited(name, *numbers):
    """The sung lines at these line numbers (1-based) of a corpus file: a
    citation, read at test time. `name` is under corpus/song/ or corpus/."""
    path = os.path.join(CL.SONG_DIR, name)
    if not os.path.exists(path):
        path = os.path.join(_CORPUS, name)
    with open(path, encoding="utf-8") as f:
        physical = f.read().splitlines()
    out = []
    for n in numbers:
        got = CL.sung_lines(physical[n - 1])
        assert got, f"{name}:{n} is not a sung line"
        out.append(got[0])
    return out


def _cited_word(name, number, index):
    return _cited(name, number)[0].split()[index]


def _som_shapes(tag, n):
    """n generated Somali-shaped lines (consonant, vowel or doubled vowel,
    optional closing consonant), a fuzz of the module's own inventory: not
    writing, nothing recorded."""
    rng = random.Random(f"{CL.seed()}/{tag}/som-shapes")
    onsets, vowels, codas = "btjxdrsgfqklmnwy", "aeiou", "bdgklmnrst"

    def word():
        v = rng.choice(vowels)
        return (rng.choice(onsets) + v * rng.choice((1, 2))
                + (rng.choice(codas) if rng.random() < 0.5 else ""))
    return [" ".join(word() for _ in range(2)) for _ in range(n)]


def _release_draw_indexes():
    import gc
    for name in ("_index", "_pairable_all", "_end_words", "_word_index", "_word_key"):
        fn = getattr(CL, name, None)
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()
    gc.collect()


class Drew:
    """Mixin: `self.tag` names the test; every draw of the test is keyed by it
    and `self.note` carries the seed into a failure message."""

    def setUp(self):
        super().setUp()
        self.tag = f"test_analysis/{type(self).__name__}/{self._testMethodName}"
        self.note = f"[replay: LYRIC_DRAW_SEED={CL.seed()} tag={self.tag}]"
        # The draws' indexes are large and the reader's resident-capacity
        # guard counts the whole process: let go of them after each test.
        self.addCleanup(_release_draw_indexes)

    def words(self, n, where=None):
        return [d["word"] for d in CL.draw_words(n, self.tag, where=where)]

    def word_pairs(self, n, relation="rhyme", where=None):
        return CL.draw_word_pairs(n, self.tag, relation, where=where)

    def lines(self, n, where=None):
        return CL.lines(n, self.tag, where=where)

    def line_pairs(self, n, relation="rhyme", where=None):
        return CL.draw_pairs(n, self.tag, relation, where=where)

    def nonwords(self, k, length=5):
        """k different drawn non-words (no dictionary reads them)."""
        out = [CL.nonword(self.tag, seed_value=CL.seed() * 100 + i, length=length + i % 3)
               for i in range(k)]
        assert len(set(out)) == k
        return out

    def rhyme_group(self, n, where=None):
        """n different words that rhyme with one another by the dictionary,
        each the last word of a line in a different file."""
        keep = lambda w: w.isalpha() and _lone(w) and (where is None or where(w))
        seen = set()
        for d in CL.draw_words(80, self.tag, where=keep):
            key = CL.end_key(d["word"], "rhyme")
            if key in seen:
                continue
            seen.add(key)
            try:
                got = CL.draw_words(n, self.tag, where=lambda w: keep(w)
                                    and CL.end_key(w, "rhyme") == key)
            except CL.PoolTooSmall:
                continue
            return [g["word"] for g in got]
        raise AssertionError("no rhyme group of %d words " % n + self.note)

    def line_ending(self, word, where=None):
        """A sung line of the collection that ends in `word`: a file first,
        then a line in it, keyed by (seed, tag, word)."""
        by_file = {}
        for name, line in _ends_in(word):
            if where is None or where(line):
                by_file.setdefault(name, []).append(line)
        if not by_file:
            raise LookupError(f"no line ends in {word!r} " + self.note)
        rng = random.Random(f"{CL.seed()}/{self.tag}/ends/{word}")
        name = rng.choice(sorted(by_file))
        return rng.choice(sorted(by_file[name]))

    def disputed_with_partner(self, partner_ok=None, count=60, which="alt"):
        """Candidates (x, alt, y): x a disputed word, alt a reading of it of a
        different syllable count whose rhyme key differs from its first
        reading's, and y a one-reading word whose rhyme key is alt's (with
        which="first": alt is x's first reading, so y rhymes with x as the
        dictionary lists it; which="tail": y shares x's first reading's last
        syllable, however the words begin). Judged on the dictionary; the caller keeps the
        first the engine accepts."""
        E = _entries()
        ok = lambda w: _is_disputed(w) and w.isalpha() and (which != "alt" or any(
            _nsyl(r) != _nsyl(E[w][0]) and _rime(r) != _rime(E[w][0]) for r in E[w][1:]))
        for d in CL.draw_words(count, self.tag, where=ok):
            x = d["word"]
            for alt in (E[x][1:] if which == "alt" else E[x][:1]):
                if which == "alt" and (_nsyl(alt) == _nsyl(E[x][0])
                                       or _rime(alt) == _rime(E[x][0])):
                    continue
                key = _tail(alt) if which == "tail" else _rime(alt)
                keyed = _tail if which == "tail" else _rime
                try:
                    ys = CL.draw_words(1, self.tag, where=lambda w: w.isalpha() and _lone(w)
                                       and w != x and keyed(E[w][0]) == key
                                       and (partner_ok is None or partner_ok(w)))
                except CL.PoolTooSmall:
                    continue
                yield x, alt, ys[0]["word"]


def complete(reading, declarations=None, schemas=None, batch=256, restart=False, layers=None):
    committed, checkpoint, last = [], None, None
    requested = {"layers": layers or ["sound"], "schemas": schemas}
    session = None
    for _ in range(20000):
        if session is None or restart:
            # Deployed jobs execute an immutable release. Concurrent edits in
            # this working tree are not a simulated change to that release.
            with patch("library.analysis.runtime_identity", return_value=_FIXTURE_RUNTIME):
                session = AnalysisSession(reading, declarations, requested, checkpoint,
                    load_records=lambda mid: (r for r in committed if r.get("method_id") == mid))
        last = session.step(batch)
        committed.extend(last["records"])
        checkpoint = last["checkpoint"]
        if last["done"]:
            return session, committed, last
    raise AssertionError("reader traversal did not exhaust")


def _n_disputed(line):
    return sum(_is_disputed(w) for w in CL.words_of(line))


def _head_calm(line):
    """A simple line of three to seven words, none but the last disputed."""
    return (_simple(line) and _short(line, 3, 7)
            and not any(_is_disputed(w) for w in CL.words_of(line)[:-1]))


def _probe(text):
    return AnalysisSession(source(text), None, {"layers": ["sound"]}, None,
                           load_records=lambda mid: iter(()))


def _fire_like(word):
    """A disputed word whose readings differ by a closing ER0 against R."""
    r = _entries().get(word, [])
    return (word.isalpha() and _is_disputed(word)
            and any(a[:-1] == b[:-1] and a[-1] == "ER0" and b[-1] == "R" for a in r for b in r))


def _word_at(line, index=-1):
    return CL.words_of(line)[index]


class ReaderAcceptance(Drew, unittest.TestCase):
    def test_engine_registry_not_a_second_taxonomy(self):
        registry = build_registry()
        # REPINNED 2026-11-22 (owner's ruling: the declared trite pairs come
        # out, and `trite rhyme` with them): schemas ~~80~~ 79 and pair_local
        # ~~67~~ 66, that one pattern.
        self.assertEqual(registry["counts"], {"schemas": 79, "types": 76, "type_cells": 49,
            "classes": 5, "functions": 22, "shared_sound": 4, "pair_local": 66, "whole_figures": 13})
        schemas = [m for m in registry["methods"] if m["namespace"] == "schema"]
        self.assertEqual({m["name"] for m in schemas}, set(RL.REGISTRY))
        for row in schemas:
            self.assertEqual(row["required_capabilities"], list(RL.REGISTRY[row["name"]].capabilities()))
        # 23: mosaic rhyme declares `quotient:reduced_vowel` (#657).
        # REPINNED 2026-11-22: ~~23~~ 22, `quotient:trite` left with
        # `trite rhyme`.
        self.assertEqual(len(registry["capabilities"]), 22)
        self.assertEqual(len({m["id"] for m in registry["methods"]}), len(registry["methods"]))

    def test_nine_profiles_exhaust_all_78_questions(self):
        # One two-line reading per language. English is a drawn rhyming pair;
        # the other eight are CITED from the collection (known-answer
        # phonology lines), Somali from generated shapes (no Somali text is
        # held: data/sources.tsv).
        (a, b), = self.word_pairs(1)
        som = _som_shapes(self.tag, 2)
        fixtures = {"eng": f"{a}\n{b}",
                    "fas": "\n".join(_cited("fas_hafez_ganjoor.txt", 690, 694)),
                    "fin": "\n".join(_cited("fin_kanteletar.txt", 95, 96)),
                    "cym": "\n".join(_cited("cym_song_alun.txt", 49, 50)),
                    "non": "\n".join(_cited("non_egils_saga_lausavisur.txt", 40, 41)),
                    "ltc": "\n".join(_cited("ltc_huajianji.txt", 60, 61)),
                    "msa": "\n".join(_cited("msa_skeat_pantun.txt", 84, 85)),
                    "san": "\n".join(_cited("san_bilhana_caurapancasika.txt", 46, 58)),
                    "som": "\n".join(som)}
        for language, text in fixtures.items():
            with self.subTest(language=language):
                _, records, result = complete(source(text, language))
                census = result["summary"]["coverage"]
                self.assertTrue(result["checkpoint"]["done"], self.note)
                self.assertFalse(census["partial"], self.note)
                self.assertEqual(census["pending_methods"], 0, self.note)
                self.assertEqual(census["requested_methods"], census["answered_methods"] + census["refused_methods"])
                rows = [r for r in records if r["kind"] == "method_result" and r["namespace"] == "schema"]
                self.assertEqual({r["schema_name"] for r in rows}, set(RL.REGISTRY))
                self.assertEqual(result["provider_calls"], 0)

    def test_method_results_are_unique_with_and_without_stanza_breaks(self):
        stanza = "\n".join(self.rhyme_group(4))
        for separator in ("\n", "\n\n"):
            reading = source(stanza + separator + stanza)
            with self.subTest(separator=separator):
                _, records, _ = complete(reading)
                results = [r for r in records if r["kind"] == "method_result"]
                self.assertEqual(len(results), len({r["id"] for r in results}))
                self.assertEqual(len(results), len(RL.REGISTRY))
                if separator == "\n":
                    for name in ("monorhyme / leash", "dvitiyakshara-prasa", "monai"):
                        result = next(r for r in results if r["schema_name"] == name)
                        self.assertEqual(result["availability"], "needs_declaration")
                        self.assertEqual(result["verdict"], "undecided")
                        self.assertEqual(result["coverage"], "refused")
                        self.assertIn("stanza", result["refusal"]["missing"])
                        self.assertNotIn("supply", result)

    def test_refused_whole_figures_restart_without_duplicate_results(self):
        (a, b), = self.word_pairs(1)
        reading = source(f"{a}\n{b}")
        schemas = ["monorhyme / leash", "dvitiyakshara-prasa", "monai"]
        _, records, full = complete(reading, schemas=schemas)
        _, resumed, restarted = complete(reading, schemas=schemas, batch=1, restart=True)
        self.assertEqual(canonical_json(resumed), canonical_json(records))
        self.assertEqual(len(resumed), len({r["id"] for r in resumed}))
        self.assertEqual(restarted["summary"]["coverage"], full["summary"]["coverage"])
        self.assertEqual(restarted["summary"]["counters"], full["summary"]["counters"])

    def test_whole_figure_terminal_record_restart_preserves_refusal_phase(self):
        # Expired leases stop immediately after each record, including after
        # the terminal result but before its task advances. A candidate batch
        # alone does not exercise that emission cursor.
        g, unread = self.rhyme_group(4), self.nonwords(1)[0]
        fixtures = ((f"{g[0]}\n{g[1]}", "needs_declaration", "schema"),
                    (f"{g[0]} {unread}\n{g[1]}\n\n{g[2]}\n{g[3]}", "unknown_members", "assembly"),
                    (f"{g[0]}\n{g[1]}\n\n{g[2]}\n{g[3]}", "available", "assembly"),
                    (f"{g[0]}\n{g[1]}\n\n{g[2]}\n{g[3]}", "unsupported", "assembly"))
        name = "monorhyme / leash"
        for text, availability, terminal_phase in fixtures:
            with self.subTest(availability=availability), patch.object(RL, "assemble", wraps=RL.assemble) as assemble:
                if availability == "unsupported":
                    assemble.return_value = RL.Refusal(name, "stanza", "Assembly declined the supplied frame.")
                reading = source(text)
                _, records, full = complete(reading, schemas=[name])
                committed, checkpoint, terminal_checkpoints = [], None, []
                for _ in range(100):
                    with patch("library.analysis.runtime_identity", return_value=_FIXTURE_RUNTIME):
                        session = AnalysisSession(reading, None,
                            {"layers": ["sound"], "schemas": [name]}, checkpoint,
                            load_records=lambda mid: (r for r in committed if r.get("method_id") == mid))
                    result = session.step(256, deadline=0)
                    committed.extend(result["records"])
                    checkpoint = json.loads(json.dumps(result["checkpoint"]))
                    for row in result["records"]:
                        if row["kind"] == "method_result":
                            self.assertEqual(row["availability"], availability, self.note)
                            terminal_checkpoints.append((checkpoint["phase"], checkpoint["emission"]))
                    if result["done"]:
                        break
                else:
                    self.fail("reader did not finish single-record restart traversal")
                self.assertEqual(terminal_checkpoints, [(terminal_phase, 1)])
                self.assertEqual(canonical_json(committed), canonical_json(records))
                self.assertEqual(len(committed), len({r["id"] for r in committed}))
                self.assertEqual(result["summary"], full["summary"])

    def test_pair_judges_and_full_figures_match_installed_engine(self):
        # Five rhyming words, arranged as one line of four that a second line
        # echoes with one word changed, then a second stanza of three.
        a, b, c, d, e = self.rhyme_group(5)
        reading = source(f"{a} {b} {c} {d}\n{a} {e} {c} {d}\n\n{a}\n{c}\n{b}")
        session, records, _ = complete(reading)
        for name, schema in RL.REGISTRY.items():
            with self.subTest(schema=name):
                expected = RL.realise(schema, session.stream, keep="all")
                results = [r for r in records if r.get("schema_name") == name and r["kind"] == "method_result"]
                self.assertEqual(len(results), 1)
                if isinstance(expected, RL.Refusal):
                    self.assertEqual(results[0]["coverage"], "refused")
                    self.assertEqual(results[0]["refusal"]["missing"], list(expected.missing))
                elif RL.pair_scope_representable(schema):
                    self.assertEqual({k: results[0]["counts"][k] for k in ("true", "false", "undecided")},
                        {"true": sum(e.verdict is True for e in expected),
                         "false": sum(e.verdict is False for e in expected),
                         "undecided": sum(e.verdict is None for e in expected)})
                else:
                    figures = RL.assemble(schema, expected, session.stream)
                    actual = [r for r in records if r.get("schema_name") == name and r["kind"] == "relation_figure"]
                    if isinstance(figures, RL.Refusal):
                        self.assertEqual(results[0]["coverage"], "refused")
                    else:
                        self.assertEqual([r["verdict"] for r in actual],
                                         ["true" if v is True else "false" if v is False else "undecided" for _, _, v in figures])

    def test_restart_is_identical_to_uninterrupted_whole_work(self):
        a, b, c, d, e = self.rhyme_group(5)
        reading = source(f"{a} {b} {c} {d}\n{a} {e} {c} {d}\n\n{a}\n{c}\n{b}\n{d}")
        _, all_rows, full = complete(reading, schemas=["perfect rhyme", "paroemion", "monorhyme / leash", "symploce"], batch=256)
        _, resumed, restarted = complete(reading, schemas=["perfect rhyme", "paroemion", "monorhyme / leash", "symploce"], batch=1, restart=True)
        self.assertEqual(canonical_json(resumed), canonical_json(all_rows))
        self.assertEqual(restarted["summary"]["counters"], full["summary"]["counters"])
        self.assertEqual(restarted["summary"]["coverage"], full["summary"]["coverage"])
        self.assertEqual(len({r["id"] for r in resumed}), len(resumed))

    def test_syllable_disputed_words_hold_under_any_reading(self):
        # Owner ruling 2026-10-23: a disputed word (two readings of different
        # syllable counts: `us` and `fine` were the first two) is read by the
        # Library, and a check holds when ANY reading holds it. Four drawn
        # lines: the first ends in a disputed word that rhymes with the
        # second only under a reading other than its first, the third in one
        # that rhymes with the fourth under its first. Keep the first draw
        # whose lines carry no other disputed word (the engine's own
        # `_disputed` says so).
        for (x, alt, y), (z, _, w) in zip(self.disputed_with_partner(),
                                          self.disputed_with_partner(which="first")):
            if len({x, y, z, w}) < 4:
                continue
            try:
                lines = [self.line_ending(e, _head_calm) for e in (x, y, z, w)]
            except LookupError:
                continue
            kx, kz = (len(CL.words_of(lines[i])) - 1 for i in (0, 2))
            reading = source("\n".join(lines))
            if sorted(_probe("\n".join(lines))._disputed) == [(0, kx), (2, kz)]:
                break
        else:
            self.fail("no draw met the preconditions " + self.note)
        session, rows, last = complete(reading, schemas=["perfect rhyme"])
        self.assertEqual(sorted(session._disputed), [(0, kx), (2, kz)], self.note)
        for li, ti in ((0, kx), (2, kz)):
            tok = _token(rows, li, ti)
            self.assertTrue(tok["readable"], self.note)
            self.assertEqual(tok["reading_status"], "disputed", self.note)
        edges = {(r["a"]["origin"], r["b"]["origin"]): r for r in rows if r["kind"] == "relation_instance"}
        self.assertEqual(edges[("L2.final", "L3.final")]["verdict"], "true", self.note)
        self.assertNotIn("reading", edges[("L2.final", "L3.final")])
        held = edges[("L0.final", "L1.final")]
        self.assertEqual(held["verdict"], "true", self.note)
        self.assertEqual(held["reading"]["rule"], "any_reading", self.note)
        [witness] = held["reading"]["witness"]
        word, _, phones = witness.partition(" = ")
        self.assertEqual(word, x, self.note)
        self.assertIn(phones.split(), _entries()[x], self.note)
        self.assertEqual(_rime(phones.split()), _rime(_entries()[y][0]), self.note)
        # Judged under another reading, the record still names the work's
        # own syllables of the word, never the pinned stream's numbering.
        self.assertEqual(held["a"]["unit_ids"], [f"syllable:{i}" for i in session.stream.tokens[(0, kx)]])
        result = next(r for r in rows if r["kind"] == "method_result")
        self.assertEqual(result["coverage"], "answered")
        self.assertNotIn("unreadable_tokens", result["counts"])
        _, resumed, _ = complete(reading, schemas=["perfect rhyme"], batch=1, restart=True)
        self.assertEqual(canonical_json(resumed), canonical_json(rows))

    def test_joint_alternate_readings_are_discovered_or_refused(self):
        # 3PO's case on #590: each word's first reading, and either single
        # switch, leave the end words in different rhyme buckets; only BOTH
        # alternates rhyme (IY1 T). Discovery must reach that pair through
        # the public path, and a bounded search must say it is incomplete.
        # The two end words are drawn non-words read by the fixture lexicon.
        import lyric_harness as LH
        original = LH.Lexicon.__init__
        n1, n2 = self.nonwords(2)
        h1, h2 = self.lines(2, _calm)

        def with_fixture_words(self, *args, **kwargs):
            original(self, *args, **kwargs)
            self.entries[n1] = [["B", "AH1", "T"], ["AH0", "B", "IY1", "T"]]
            self.entries[n2] = [["D", "EH1", "T"], ["AH0", "D", "IY1", "T"]]

        k1, k2 = len(h1.split()), len(h2.split())
        reading = source(f"{h1} {n1}\n{h2} {n2}")
        with patch.object(LH.Lexicon, "__init__", with_fixture_words):
            session, rows, _ = complete(reading, schemas=["perfect rhyme"])
            self.assertEqual(sorted(session._disputed), [(0, k1), (1, k2)], self.note)
            edge = next(r for r in rows if r["kind"] == "relation_instance")
            self.assertEqual(edge["verdict"], "true")
            self.assertEqual(edge["reading"]["witness"], [f"{n1} = AH0 B IY1 T", f"{n2} = AH0 D IY1 T"])
            result = next(r for r in rows if r["kind"] == "method_result")
            self.assertEqual(result["coverage"], "answered")
            with patch.object(AnalysisSession, "MINI_CAP", 0):
                _, capped, _ = complete(reading, schemas=["perfect rhyme"])
            result = next(r for r in capped if r["kind"] == "method_result")
            self.assertEqual(result["coverage"], "refused")
            self.assertEqual(result["refusal"]["kind"], "reading_combinations")

    def test_each_reading_combination_cap_refuses_the_method(self):
        # BB8 and Jony on #590: a cap that never fires is untested. With the
        # second word first read B AH1 T, the first readings rhyme identically
        # (not a perfect rhyme), so the pair is a candidate on the work's own
        # stream and is searched there: four combinations, past a cap of two.
        # With D EH1 T the pair is reachable only through each line's
        # discovery: two combinations a line, past a cap of one. Either way
        # the method is refused and the pair is never answered true.
        import lyric_harness as LH
        original = LH.Lexicon.__init__
        n1, n2 = self.nonwords(2)
        h1, h2 = self.lines(2, _calm)
        reading = source(f"{h1} {n1}\n{h2} {n2}")
        for zoddet, cap, scope in ((["B", "AH1", "T"], 2, "a pair's words"),
                                   (["D", "EH1", "T"], 1, "a line's words")):
            def with_fixture_words(self, *args, **kwargs):
                original(self, *args, **kwargs)
                self.entries[n1] = [["B", "AH1", "T"], ["AH0", "B", "IY1", "T"]]
                self.entries[n2] = [zoddet, ["AH0", "D", "IY1", "T"]]

            with self.subTest(scope=scope), patch.object(LH.Lexicon, "__init__", with_fixture_words):
                _, rows, _ = complete(reading, schemas=["perfect rhyme"])
                self.assertEqual([r["verdict"] for r in rows if r["kind"] == "relation_instance"], ["true"])
                with patch.object(AnalysisSession, "EDGE_COMBOS", cap):
                    _, capped, _ = complete(reading, schemas=["perfect rhyme"])
                result = next(r for r in capped if r["kind"] == "method_result")
                self.assertEqual(result["coverage"], "refused")
                self.assertEqual(result["refusal"]["kind"], "reading_combinations")
                self.assertIn(scope, result["refusal"]["detail"])
                self.assertNotIn("true", [r["verdict"] for r in capped if r["kind"] == "relation_instance"])

    def test_only_pairs_over_disputed_words_are_kept_for_discovery(self):
        # #590's memory regression: every candidate pair of the work was kept
        # to deduplicate alternate-reading discovery, +295 MiB on a 325-word
        # text. Discovery only ever asks about pairs with a member over a
        # disputed word, so only those are kept, whatever the words. Three
        # rhyming line pairs, each line with one disputed word; the pairs'
        # property holds on every draw, and the first draw that finds a
        # disputed word, a kept pair and a true rhyme is the one asserted.
        where = lambda l: _simple(l) and _short(l, 4, 8) and _n_disputed(l) == 1
        pairs = self.line_pairs(9, "rhyme", where)
        original = AnalysisSession._alternate_edges
        found = False
        for i in range(0, 9, 3):
            captured = []

            def capture(self, name, schema, seen):
                captured.append((self, seen))
                return original(self, name, schema, seen)

            reading = source("\n".join(l for p in pairs[i:i + 3] for l in p))
            with patch.object(AnalysisSession, "_alternate_edges", capture):
                session, rows, _ = complete(reading, schemas=["perfect rhyme", "multisyllabic rhyme"])
            for owner, seen in captured:
                for pair in seen:
                    # A kept pair has a member over a word whose spans vary
                    # with its reading: a disputed word (cell = its token), or
                    # a merged word whose readings restress it (cell = its
                    # token and syllable).
                    self.assertTrue(any(cell[:2] in owner._varying for key in pair for cell in key[2]),
                                    (pair, self.note))
            found = (session._disputed and any(seen for _, seen in captured)
                     and any(r["kind"] == "relation_instance" and r["verdict"] == "true" for r in rows))
            if found:
                break
        self.assertTrue(found, self.note)

    def test_figure_edge_schema_names_resolve_for_tradition_scope(self):
        # #595: analysed rhyme names its four edges "assonance (crossed)" and
        # "consonance (crossed)", schemas the registry does not hold, and the
        # reader looked each edge's schema up by name for its tradition scope
        # -- a KeyError that aborted the whole run. Every name a figure puts on
        # an edge must resolve to a schema of that name, true or undecided.
        # The figure is a grid: two vowels by two codas, one word to a cell.
        # The four end words are drawn from cells the dictionary fills, and
        # the first draw the engine reads as a true grid is the one used.
        import quality.relations as RL
        E = _entries()

        def cell(word):
            r = E[word][0] if _lone(word) else None
            if r is None or _nsyl(r) != 1:
                return None
            at = next(i for i, p in enumerate(r) if p[-1].isdigit())
            return (re.sub(r"\d", "", r[at]), tuple(r[at + 1:])) if r[at][-1] == "1" else None

        files = {}
        for word, places in _end_words_files().items():
            c = cell(word) if word.isalpha() and word in E else None
            if c:
                files.setdefault(c, set()).update(places)
        rich = sorted(c for c, f in files.items() if len(f) >= CL.MIN_FILES)
        rng = random.Random(f"{CL.seed()}/{self.tag}/grids")
        # Sorted, so the shuffle starts from one order on every run (a set's
        # order follows the process's string hashing).
        vowels, codas = sorted({c[0] for c in rich}), sorted({c[1] for c in rich})
        grids = [(v1, v2, c1, c2) for v1 in vowels for v2 in vowels
                 for c1 in codas for c2 in codas
                 if v1 < v2 and c1 < c2 and all(x in rich for x in
                    ((v1, c1), (v2, c1), (v2, c2), (v1, c2)))]
        rng.shuffle(grids)
        self.assertTrue(grids, self.note)
        tail, = self.lines(1, _calm)
        for v1, v2, c1, c2 in grids[:6]:
            ends = [self.words(1, lambda w, c=c: w.isalpha() and cell(w) == c)[0]
                    for c in ((v1, c1), (v2, c1), (v2, c2), (v1, c2))]
            try:
                body = [self.line_ending(e, _head_calm) for e in ends]
            except LookupError:
                continue
            stanza = "\n".join(body) + "\n\n" + tail
            _, rows, _ = complete(source(stanza), schemas=["analysed rhyme"])
            figures = [r for r in resolve_detail_records(rows) if r["kind"] == "relation_figure"]
            if [f["verdict"] for f in figures] == ["true"]:
                break
        else:
            self.fail("no drawn grid read as a true figure " + self.note)
        unread = self.nonwords(1)[0]
        # An unread end word leaves the same grid recorded undecided.
        for end, expected in ((None, "true"), (unread, "undecided")):
            with self.subTest(end=expected):
                text = stanza if end is None else "\n".join(body[:3] + [body[3].rsplit(None, 1)[0] + " " + end]) + "\n\n" + tail
                _, rows, _ = complete(source(text), schemas=["analysed rhyme"])
                # A figure's edges are a field like any other: past the detail
                # threshold they travel as detail parts, read back as a reader
                # reads them.
                figures = [r for r in resolve_detail_records(rows) if r["kind"] == "relation_figure"]
                self.assertEqual([f["verdict"] for f in figures], [expected], self.note)
                names = set()
                for edge in figures[0]["edges"]:
                    named = RL.schema_named(edge["schema_name"])
                    self.assertEqual(named.name, edge["schema_name"])
                    self.assertEqual(edge["scope"], RL.tradition_scope(named, "eng"))
                    names.add(edge["schema_name"])
                self.assertEqual(names, {"assonance (crossed)", "consonance (crossed)"})
        # The crossing is the definition, and an unknown name still refuses.
        self.assertIs(RL.schema_named("assonance (crossed)"), RL.crossed_edge("assonance"))
        self.assertIn(RL.ChannelRule("coda", RL.DIFFER, "anchor"), RL.crossed_edge("assonance").channels)
        self.assertIn(RL.ChannelRule("nucleus", RL.DIFFER, "anchor"), RL.crossed_edge("consonance").channels)
        with self.assertRaises(KeyError):
            RL.schema_named("assonance (inverted)")

    def test_alternate_reading_records_keep_the_partner_word_exact(self):
        # Jony's probe on #590: under a disputed word's other reading, a
        # partner that rhymes on its LAST syllable only must be recorded as
        # that syllable -- not widened to the whole word. The partner is a
        # many-syllable word stressed on its last syllable.
        E = _entries()
        ends_stressed = lambda w: _nsyl(E[w][0]) >= 2 and E[w][0][[i for i, p in enumerate(E[w][0]) if p[-1].isdigit()][-1]][-1] == "1"
        for x, alt, y in self.disputed_with_partner(ends_stressed):
            try:
                lines = [self.line_ending(x, _head_calm), self.line_ending(y, _head_calm)]
            except LookupError:
                continue
            session, rows, _ = complete(source("\n".join(lines)), schemas=["perfect rhyme"])
            edges = [r for r in rows if r["kind"] == "relation_instance"]
            if edges and edges[0]["verdict"] == "true":
                break
        else:
            self.fail("no draw held " + self.note)
        edge = edges[0]
        ky = len(CL.words_of(lines[1])) - 1
        self.assertEqual(edge["b"]["unit_ids"], [f"syllable:{session.stream.tokens[(1, ky)][-1]}"], self.note)

    def test_first_reading_only_verdicts_are_counted(self):
        # A searched rule enumerates sub-spans inside a word, which another
        # syllable count leaves without counterparts: such a schema keeps the
        # first-listed reading, and says how many verdicts rest on it alone.
        # Two two-word lines: a disputed word before a drawn word, and a word
        # that rhymes with it before a drawn rhyme of the first line's word.
        (p, q), = self.word_pairs(1, "rhyme", _mono)
        for x, _, y in self.disputed_with_partner(which="tail"):
            if len({x, y, p, q}) < 4 or any(_is_disputed(w) for w in (y, p, q)):
                continue
            text = f"{x} {p}\n{y} {q}"
            session, rows, _ = complete(source(text), schemas=["multisyllabic rhyme"])
            result = next(r for r in rows if r["kind"] == "method_result")
            if sorted(session._disputed) == [(0, 0)] and result["counts"].get("first_reading_only", 0) > 0:
                break
        else:
            self.fail("no draw counted a first-reading-only verdict " + self.note)
        self.assertEqual(result["coverage"], "answered")
        self.assertGreater(result["counts"]["first_reading_only"], 0)
        self.assertTrue(all("reading" not in r for r in rows if r["kind"] == "relation_instance"))

    def test_rebuilt_lines_judge_every_pair_as_the_whole_work_does(self):
        # The any-reading search judges a pair on its own one or two lines,
        # rebuilt. That is only sound if, under the work's own readings, the
        # rebuilt lines give every pair exactly the verdict the whole work
        # gives -- for every schema the search covers, on every candidate.
        # Six drawn lines, each with at least two disputed words; the
        # equality is asserted on every draw, and the first draw with more
        # than 2000 candidates is the one counted.
        where = lambda l: _simple(l) and _short(l, 5, 9) and _n_disputed(l) >= 2
        drawn = self.lines(24, where)
        checked = 0
        for i in range(0, 24, 6):
            reading = source("\n".join(drawn[i:i + 6]))
            session = AnalysisSession(reading, None, {"layers": ["sound"]}, None, load_records=lambda mid: iter(()))
            checked = 0
            for name in session.schema_names:
                schema = RL.REGISTRY[name]
                if not session._varies(schema):
                    continue
                try:
                    candidates = list(session._candidates(name))
                except Exception:
                    continue
                for kind, value in candidates:
                    if kind != "edge":
                        continue
                    a, b = value
                    whole = RL.evaluate(schema, a, b, session.stream)
                    lines = sorted({session.stream.units[i].line for span in (a, b) for i in span.idx})
                    mini = session._line_stream(lines, {})
                    xs = session._spans_by_key(mini, schema.spans[0]).get(session._span_key(a, session.stream), ())
                    ys = session._spans_by_key(mini, schema.spans[1]).get(session._span_key(b, session.stream), ())
                    got = [RL.evaluate(schema, x, y, mini) for x in xs for y in ys]
                    self.assertEqual(len(got), 1, (name, a.origin, b.origin, self.note))
                    self.assertEqual(None if whole is None else whole.verdict,
                                     None if got[0] is None else got[0].verdict, (name, a.origin, b.origin, self.note))
                    checked += 1
            if checked > 2000:
                break
        self.assertGreater(checked, 2000, self.note)

    def test_a_rebuild_reads_only_the_lines_it_has_not_read(self):
        # The #590 slowdown (Don, 6379114576): a rebuilt line stream is the
        # work's length with every other line blank, and each rebuild asked
        # every line's phonology again and re-read the syllables of a line its
        # readings leave as they were. A rebuild asks a line TEXT once, and
        # reads a line's words once per readings pinned on that line, across
        # the session. Counted, so a regression is a failure, not a slowdown.
        from quality.phonology.eng import English
        many = lambda l: _simple(l) and _short(l, 5, 9) and _n_disputed(l) >= 2
        first, = self.lines(1, many)
        second, third, fourth = self.lines(3, _calm)
        text = f"{first}\n{second}\n\n{third}\n{fourth}"
        session = AnalysisSession(source(text), None, {"layers": ["sound"]}, None, load_records=lambda mid: iter(()))
        combos, _ = RL.reading_combos(session.stream, {t for t in session._disputed if t[0] == 0}, 64)
        line0, line3 = (list(session.stream.lexical_tokens[li]) for li in (0, 3))
        texts = text.split("\n")
        asked, read = [], []
        for_line, merged = English.for_line, English._merged
        with patch.object(English, "for_line", lambda self, t: asked.append(t) or for_line(self, t)), \
             patch.object(English, "_merged", lambda self, w: read.append(w) or merged(self, w)):
            for lines, combo, texts_asked, words in (
                    ([0], combos[1], {texts[0], ""}, line0),             # one blank text, not four blank lines
                    ([0, 3], combos[1], {texts[0], texts[3], ""}, line3),  # line 0 under these readings is read
                    ([0, 3], combos[2], {texts[0], texts[3], ""}, line0),  # line 3's readings did not move
                    ([0], combos[1], set(), [])):                       # the same rebuild is the cached one
                asked.clear()
                read.clear()
                session._line_stream(lines, combo)
                with self.subTest(lines=lines, combo=session._combo_key(combo)):
                    self.assertEqual(sorted(asked), sorted(texts_asked), self.note)
                    self.assertEqual(read, words, self.note)

    def _disputed_line(self, k):
        """A line of k drawn disputed words."""
        return " ".join(self.words(k, lambda w: w.isalpha() and _is_disputed(w)))

    def test_an_evicted_rebuild_leaves_no_span_index(self):
        # Line 0 has four disputed words, so enough readings to fill a cache.
        second, = self.lines(1, _calm)
        session = AnalysisSession(source(f"{self._disputed_line(4)}\n{second}"),
                                  None, {"layers": ["sound"]}, None, load_records=lambda mid: iter(()))
        rule = RL.REGISTRY["perfect rhyme"].spans[0]
        combos, _ = RL.reading_combos(session.stream, {t for t in session._disputed if t[0] == 0}, 64)
        with patch.object(AnalysisSession, "MINI_CACHE", 2):
            for combo in combos[1:6]:
                session._spans_by_key(session._line_stream([0], combo), rule)
            live = {id(st) for st in session._mini.values()}
            self.assertEqual(len(live), 2, self.note)
            self.assertEqual(set(session._span_index), live)

    def test_a_rebuild_is_guarded_when_its_lines_are_already_read(self):
        # 3PO on #598: a warm line-read table means a rebuild syllabifies
        # nothing, so the guard inside syllabification never runs. The
        # rebuild itself is guarded, whatever it reads.
        import os
        from quality.phonology.eng import English
        second, = self.lines(1, _calm)
        session = AnalysisSession(source(f"{self._disputed_line(3)}\n{second}"),
                                  None, {"layers": ["sound"]}, None, load_records=lambda mid: iter(()))
        combos, _ = RL.reading_combos(session.stream, {t for t in session._disputed if t[0] == 0}, 64)
        session._line_stream([0], combos[1])
        session._mini.clear()
        session._span_index.clear()
        read = []
        merged = English._merged
        with patch.object(English, "_merged", lambda self, w: read.append(w) or merged(self, w)), \
             patch.dict(os.environ, {"LIBRARY_READER_MAX_RSS_MIB": "1"}):
            with self.assertRaisesRegex(ValueError, "RESOURCE_LIMIT: any-reading rebuild"):
                session._line_stream([0], combos[1])
        self.assertEqual(read, [])

    def test_the_line_read_table_is_bounded(self):
        # 3PO on #598: a measured peak is not a bound. Each combination of
        # line 0's readings is a new entry, so the table grows with them --
        # and stops at LINE_READS_CACHE + 3.
        second, = self.lines(1, _calm)
        text = f"{self._disputed_line(4)}\n{second}"

        def sizes(cap):
            session = AnalysisSession(source(text),
                                      None, {"layers": ["sound"]}, None, load_records=lambda mid: iter(()))
            combos, _ = RL.reading_combos(session.stream, {t for t in session._disputed if t[0] == 0}, 64)
            with patch.object(AnalysisSession, "LINE_READS_CACHE", cap):
                out = []
                for combo in combos[1:12]:
                    session._line_stream([0, 1], combo)
                    out.append(len(session._line_reads))
                return out
        self.assertGreater(max(sizes(1024)), 4 + 3, self.note)
        self.assertLessEqual(max(sizes(4)), 4 + 3, self.note)

    def test_every_rebuild_cache_leaves_the_record_stream_unchanged(self):
        # The caches decide what is read again, never what is recorded: the
        # whole record stream, not only verdicts, is the same with every
        # rebuild cache held to its smallest size. Four drawn lines, each
        # with a disputed word.
        where = lambda l: _simple(l) and _short(l, 5, 8) and 1 <= _n_disputed(l) <= 2
        reading = source("\n".join(self.lines(4, where)))
        _, rows, _ = complete(reading)
        with patch.object(AnalysisSession, "MINI_CACHE", 1), patch.object(AnalysisSession, "LINE_READS_CACHE", 1):
            _, squeezed, _ = complete(reading)
        self.assertEqual(canonical_json(squeezed), canonical_json(rows), self.note)

    def test_a_member_with_no_referent_under_another_reading_is_absent(self):
        # BB8's texts on #590: with `fire` / `hour` read as one syllable, the
        # line-final penult has no referent anywhere (cynghanedd lusg,
        # syllabic rhyme). The default run over every schema must finish.
        # Two drawn lines that end in such a word (readings differing by a
        # closing ER0 against R), each followed by a drawn line.
        ends = lambda l: _simple(l) and _short(l, 4, 8) and _fire_like(CL.words_of(l)[-1])
        firsts = self.lines(2, ends)
        seconds = self.lines(2, _calm)
        for first, second in zip(firsts, seconds):
            _, rows, last = complete(source(f"{first}\n{second}"))
            self.assertTrue(last["done"], self.note)
            self.assertTrue(any(r["kind"] == "method_result" for r in rows), self.note)

    def test_relation_instance_ids_are_unique_under_any_reading(self):
        where = lambda l: _simple(l) and _short(l, 5, 9) and _n_disputed(l) >= 2
        _, rows, _ = complete(source("\n".join(self.lines(4, where))), layers=["sound"])
        ids = [r["id"] for r in rows if r["kind"] == "relation_instance"]
        self.assertEqual(len(ids), len(set(ids)), self.note)

    def test_every_syllable_disputed_word_is_read_by_the_library_only(self):
        # The whole dictionary, not a chosen word: every CMUdict entry whose
        # readings differ in syllable count (1,698 at the pinned cmudict) is
        # read by the Library under exactly its first-listed reading, and
        # refused by the graders exactly as before.
        import lyric_harness as LH
        from quality.phonology import UNALIGNABLE, merge_readings
        from quality.phonology.eng import English
        grader, library = English(), English(syllable_disputes="first")
        lex = grader._lexicon()
        disputed = [w for w, prons in lex.entries.items()
                    if len(prons) > 1 and merge_readings(grader.parses(w))[1] == UNALIGNABLE]
        self.assertGreater(len(disputed), 1000)
        for word in disputed:
            first = next(p for p in lex.pronunciation_variants(word) if p)
            self.assertEqual(grader.syllabify(word), [], word)
            self.assertEqual(grader.reading_status(word)[0], "unalignable", word)
            self.assertEqual([(s.onset, s.nucleus, s.coda) for s in library.syllabify(word)],
                             [(tuple(s["onset"]), s["nucleus"], tuple(s["coda"])) for s in LH.syllabify(first)], word)
            self.assertEqual(library.reading_status(word)[0], "disputed", word)
        self.assertNotIn("syllable_disputes", grader.declaration())
        self.assertEqual(library.declaration()["syllable_disputes"], "first")
        with self.assertRaises(ValueError):
            English(syllable_disputes="any")

    def test_whole_dictionary_witness_and_occurrence_override(self):
        # A word the dictionary reads two ways of one syllable count (a noun
        # and a verb, say): its first reading rhymes with a drawn partner,
        # the declared other reading does not. Keep the first draw the
        # engine reads as true on the first reading.
        E = _entries()
        two = lambda w: (w.isalpha() and len(E[w]) >= 2 and len({_nsyl(r) for r in E[w]}) == 1
                         and _rime(E[w][0]) != _rime(E[w][1]))
        for x in self.words(30, two):
            try:
                y, = self.words(1, lambda w: w.isalpha() and _lone(w) and w != x
                                and _rime(E[w][0]) == _rime(E[x][0]))
            except CL.PoolTooSmall:
                continue
            reading = source(f"{x}\n{y}")
            _, rows, _ = complete(reading, schemas=["perfect rhyme"])
            pair = next(r for r in rows if r["kind"] == "native_pair")
            if pair["whole_reading"]["verdict"] == "true":
                break
        else:
            self.fail("no draw rhymed under its first reading " + self.note)
        self.assertIn(f"{x} = {' '.join(E[x][0])}", pair["whole_reading"]["witness"], self.note)
        declaration = {"pronunciations": [{"line": x, "token": 1, "word": x,
            "phones": E[x][1], "basis": "dictionary", "source": "caller-owned alternate reading"}]}
        _, changed, _ = complete(reading, declaration, ["perfect rhyme"])
        self.assertEqual(next(r for r in changed if r["kind"] == "native_pair")["class_verdicts"]["RHYME"], "false", self.note)
        declaration["pronunciations"][0]["line"] = x + " changed"
        with self.assertRaisesRegex(ValueError, "STALE_READING"):
            AnalysisSession(reading, declaration)
        declaration["pronunciations"][0]["line"] = x
        declaration["pronunciations"][0]["source"] = " "
        with self.assertRaisesRegex(ValueError, "pronunciation source"):
            AnalysisSession(reading, declaration)

    def test_reading_choices_name_their_numbering(self):
        # Evidence says which cut and voices setting counted `token`: the
        # Library reads every line with its asides sung, under v2.
        (a, b), = self.word_pairs(1)
        _, rows, _ = complete(source(f"{a}\n{b}"), schemas=[])
        choices = [r["reading_choices"] for r in rows
                   if r["kind"] == "token" and "reading_choices" in r]
        self.assertTrue(choices)
        self.assertEqual({c["numbering"] for c in choices}, {"v2+voices"})

    def _numbered(self):
        """Two drawn lines built to tell the two numbering cuts apart: the
        first carries a hyphen run and a repeated word (so token 2 is
        a different occurrence under v1 and v2), the second a hyphen run
        before its last word. -> (first, second, repeated word, last word,
        the first line's printed offsets under v1 and v2)."""
        w, t, a, b, c = self.words(5, lambda x: x.isalpha() and len(x) > 1)
        n = len(w)
        first = f"{w.capitalize()}--{w}, {w} {t}"
        second = f"{a.capitalize()}--{b}, {c.capitalize()}"
        return (first, second, w, c.capitalize(),
                ((2 * n + 4, 3 * n + 4), (n + 2, 2 * n + 2)))

    def test_library_pronunciations_follow_the_numbering_rule(self):
        # B1: the session's lexicon is guarded. An unmarked row that names
        # its word on different characters under the two cuts is refused
        # naming both; a marked row binds the identical raw occurrence; an
        # unmarked row that matches only under the earlier cut is rebound.
        oh, lawdy, w, last, (v1_at, v2_at) = self._numbered()
        reading = source(oh + "\n" + lawdy)
        requested = {"layers": ["sound"], "schemas": []}

        def row(line, token, word, **extra):
            return {"line": line, "token": token, "word": word, "phones": ["OW1"],
                    "basis": "declared", "source": "the singer", **extra}

        with self.assertRaisesRegex(ValueError, r"^INVALID_DECLARATION: ambiguous token 2 "
                                    rf".*v1\+voices binds \('{w}', \(\({v1_at[0]}, {v1_at[1]}\),\)\); "
                                    rf"v2\+voices binds \('{w}', \(\({v2_at[0]}, {v2_at[1]}\),\)\)"):
            AnalysisSession(reading, {"pronunciations": [row(oh, 2, w)]}, requested)
        for numbering, token in (("v1+voices", 2), ("v2+voices", 3), ("v1", 2), ("v2", 3)):
            with self.subTest(numbering=numbering):
                session = AnalysisSession(
                    reading, {"pronunciations": [row(oh, token, w, numbering=numbering)]},
                    requested)
                bound = session.phon.lexicon.pronunciations
                self.assertEqual([(b["token"], b["numbering"]) for b in bound], [(3, "v2+voices")], self.note)
        session = AnalysisSession(reading, {"pronunciations": [row(lawdy, 2, last)]}, requested)
        self.assertEqual([b["token"] for b in session.phon.lexicon.pronunciations], [3], self.note)
        self.assertEqual(session.declarations["pronunciations"][0]["token"], 3)
        with self.assertRaisesRegex(ValueError, "^INVALID_DECLARATION: numbering must be"):
            AnalysisSession(reading, {"pronunciations": [row(lawdy, 3, last, numbering="v3")]},
                            requested)
        # An unmarked row whose number names the same characters under both
        # cuts keeps the six fields it was sent with.
        (p, q), = self.word_pairs(1, "rhyme", _mono)
        plain = AnalysisSession(source(f"{p}\n{q}"), {"pronunciations": [
            row(p, 1, p)]}, requested)
        self.assertNotIn("numbering", plain.phon.lexicon.pronunciations[0])

    @staticmethod
    def _pinned_rows():
        """The pinned Gutenberg set's rows for a line whose two numbering
        cuts differ: the first payload of the asset where rebinding from v1
        to v2 moves a token."""
        from pathlib import Path
        import lyric_harness as LH
        from quality.pronunciation import rebind_occurrences
        asset = Path(LH.__file__).resolve().parent / "imports/gutenberg-next-ten/pronunciations/69378.json"
        payloads = json.loads(asset.read_text(encoding="utf-8"))
        for p in payloads.values():
            rows = p["pronunciations"]
            once = rebind_occurrences(rows, "v1", "v2", strip_parens=False)
            if any(a["token"] != b["token"] for a, b in zip(rows, once)):
                return rows, once
        raise AssertionError("no pinned payload moves under rebinding")

    def test_pinned_gutenberg_set_is_migrated_once(self):
        # The scheduler injects a pinned v1-bound set; it is rebound by raw
        # span once and then binds exactly there under the guard.
        from quality.pronunciation import rebind_occurrences
        rows, once = self._pinned_rows()
        lines = list(dict.fromkeys(r["line"] for r in rows))
        self.assertTrue(any(a["token"] != b["token"] for a, b in zip(rows, once)))
        session = AnalysisSession(source("\n".join(lines)), {"pronunciations": rows},
                                  {"layers": ["sound"], "schemas": []})
        bound = session.phon.lexicon.pronunciations
        self.assertEqual([(b["line"], b["token"], b["word"]) for b in bound],
                         [(b["line"], b["token"], b["word"]) for b in once])
        self.assertEqual({b["numbering"] for b in bound}, {"v2+voices"})
        self.assertEqual(session.phon.lexicon._numbering_notices, [])

    def test_bound_pronunciations_reach_form_and_language(self):
        # The form and language layers re-read the public declaration rows
        # with their own lexicons: a marked, a rebound and a pinned row reach
        # them in six fields, bound where the sound layer bound them.
        oh, lawdy, w, last, _ = self._numbered()

        def row(line, token, word, **extra):
            return {"line": line, "token": token, "word": word, "phones": ["OW1"],
                    "basis": "declared", "source": "the singer", **extra}

        pinned, _ = self._pinned_rows()
        cases = {
            "marked": (oh + "\n" + lawdy, [row(oh, 3, w, numbering="v2+voices")]),
            "rebound": (oh + "\n" + lawdy, [row(lawdy, 2, last)]),
            "pinned": ("\n".join(dict.fromkeys(r["line"] for r in pinned)), pinned),
        }
        for name, (text, rows) in cases.items():
            for layers in (["form"], ["language"]):
                with self.subTest(case=name, layers=layers):
                    session, records, last_step = complete(source(text), {"pronunciations": rows},
                                                           schemas=[], layers=layers)
                    self.assertTrue(last_step["done"])
                    self.assertTrue(records)
                    public = session.declarations["pronunciations"]
                    self.assertTrue(all("numbering" not in r for r in public))
                    self.assertEqual([(r["line"], r["token"]) for r in public],
                                     [(r["line"], r["token"]) for r in session.phon.lexicon.pronunciations])

    def test_unknown_endpoint_is_not_previous_readable_word(self):
        (a, b), = self.word_pairs(1)
        unread = self.nonwords(1)[0]
        _, rows, result = complete(source(f"{a} {unread}\n{b} {unread}"), schemas=["perfect rhyme"])
        pair = next(r for r in rows if r["kind"] == "native_pair")
        self.assertEqual(pair["whole_reading"]["verdict"], "undecided")
        self.assertEqual(result["summary"]["denominators"]["unread_tokens"], 2)
        row = next(r for r in rows if r["kind"] == "method_result")
        self.assertEqual(row["coverage"], "refused")
        self.assertEqual(row["refusal"]["kind"], "unknown_members")

    def test_native_structured_unknowns_are_refused_in_census(self):
        # Two cited Persian lines whose last words the module cannot decide
        # (rhymes None) and does not alliterate; a cited Welsh line no
        # cynghanedd position is tried on.
        mid = method_id("native", "fas.relations")
        session = AnalysisSession(source("\n".join(_cited("fas_hafez_ganjoor.txt", 690, 694)), "fas"),
                                  requested=["sound"], requested_methods=[mid])
        records=[]
        while True:
            result=session.step()
            records.extend(result["records"])
            if result["done"]: break
        pair = next(r for r in records if r["kind"] == "native_pair")
        self.assertEqual(pair["predicates"], {"rhymes": "undecided", "alliterates": "false"})
        self.assertEqual(pair["coverage"], "refused")
        self.assertFalse(result["summary"]["coverage"]["certified"])
        self.assertEqual(result["summary"]["coverage"]["refused_obligations"], [mid])
        session, records, result = complete(source(_cited("cym_song_alun.txt", 52)[0], "cym"), schemas=[])
        row = next(r for r in records if r["kind"] == "native_measure")
        self.assertEqual(row["result"][0]["positions_tried"], 0)
        self.assertEqual(row["coverage"], "refused")
        self.assertFalse(result["summary"]["coverage"]["certified"])

    def test_radif_absence_and_insufficient_population_are_distinct(self):
        four = _cited("fas_hafez_ganjoor.txt", 690, 694, 773, 775)
        _, rows, _ = complete(source("\n".join(four), "fas"), schemas=[])
        radif = next(r for r in rows if r["kind"] == "native_measure" and r["method_id"] == method_id("native", "fas.radif"))
        self.assertIsNone(radif["result"]["radif"])
        self.assertEqual(radif["coverage"], "answered")
        _, rows, _ = complete(source("\n".join(four[:2]), "fas"), schemas=[])
        radif = next(r for r in rows if r["kind"] == "native_measure" and r["method_id"] == method_id("native", "fas.radif"))
        self.assertEqual(radif["coverage"], "refused")

    def test_absent_and_explicitly_empty_caesura_are_distinct(self):
        a, b, c, d = self.words(4, str.isalpha)
        reading = source(f"{a} {b}\n{c} {d}")
        default, _, _ = complete(reading, schemas=["cynghanedd groes"])
        declared, rows, _ = complete(reading, {"sound": {"caesura": {"source": "caller-owned empty map", "positions": {}}}}, ["cynghanedd groes"])
        self.assertEqual(default.stream.supply("caesura").state, "absent")
        self.assertEqual(declared.stream.supply("caesura").state, "empty")
        self.assertEqual(next(r for r in rows if r["kind"] == "method_result")["refusal"]["kind"], "vacuous_frame")

    def test_source_ranges_include_utf16_and_preserve_coarse_mapping(self):
        # A cited Persian line behind an emoji: its first word is located by
        # code points and by UTF-16 units, and a row-level mapping that names
        # the same word stays coarse.
        first, second = _cited("fas_hafez_ganjoor.txt", 690, 694)
        word = first.split()[0]
        reading = source(f"😀 {first}\n{second}", "fas")
        _, rows, _ = complete(reading, schemas=[])
        token = next(r for r in rows if r["kind"] == "token" and r["text"] == word)
        self.assertEqual(token["source_ranges"][0]["codepoint_range"], [2, 2 + len(word)])
        self.assertEqual(token["source_ranges"][0]["utf16_range"], [3, 3 + len(word)])
        reading["normalized_text"] = word
        stretched = word[0] + "ـ" + word[1:]
        reading["lines"] = [{"id": "source-row", "text": stretched, "kind": "lyric",
                             "normalized_cp_range": [0, len(word)],
                             "source_ranges": [{"codepoint_range": [50, 50 + len(stretched)],
                                                "utf16_range": [50, 50 + len(stretched)], "precision": "row"}]}]
        _, rows, _ = complete(reading, schemas=[])
        self.assertEqual(next(r for r in rows if r["kind"] == "token")["source_ranges"][0]["precision"], "row")

    def test_english_coordinates_follow_joined_enclitics_and_dash_runs(self):
        # Reader scheme v2: a run of hyphens is punctuation, so a hyphened
        # pair is two tokens, each located on its own raw span. Five drawn
        # words, shaped by hand: a spaced enclitic, a dash run, a plain word.
        a, b, c, d, e = self.words(5, lambda w: w.isalpha() and len(w) > 2)
        text = f"😀 {a} ’s {b}\n{c}--{d} {e}"
        la, lb, lc, ld, le = map(len, (a, b, c, d, e))
        at_b = 6 + la
        at_c = at_b + lb + 1
        at_d = at_c + lc + 2
        at_e = at_d + ld + 1
        session, records, _ = complete(source(text), schemas=[])
        tokens = [r for r in records if r["kind"] == "token"]
        self.assertEqual([r["text"] for r in tokens], [f"{a}'s", b, c, d, e], self.note)
        joined, high, well, known, cat = tokens
        self.assertEqual(joined["normalized_range"]["codepoint_range"], [2, 5 + la], self.note)
        self.assertEqual(joined["normalized_range"]["precision"], "span")
        self.assertEqual([r["codepoint_range"] for r in joined["normalized_range"]["parts"]], [[2, 2 + la], [3 + la, 5 + la]])
        self.assertEqual([r["codepoint_range"] for r in joined["source_ranges"]], [[2, 2 + la], [3 + la, 5 + la]])
        self.assertEqual([r["utf16_range"] for r in joined["source_ranges"]], [[3, 3 + la], [4 + la, 6 + la]])
        self.assertEqual(high["normalized_range"]["codepoint_range"], [at_b, at_b + lb])
        self.assertEqual(well["normalized_range"]["codepoint_range"], [at_c, at_c + lc])
        self.assertEqual(known["normalized_range"]["codepoint_range"], [at_d, at_d + ld])
        self.assertEqual(cat["normalized_range"]["codepoint_range"], [at_e, at_e + le])
        self.assertEqual(session.stream.lexical_tokens, ((f"{a}'s", b), (c, d, e)), self.note)

    def test_english_token_ranges_rebuild_the_token_on_generated_lines(self):
        # Reader scheme v2's raw pieces, projected through the reading's own
        # ranges: on generated English lines (spaced enclitics, U+00AD, NFD,
        # dash runs, numerals, asides) every token record's codepoint and
        # UTF-16 ranges slice back to the token it names.
        import sys
        import unicodedata
        from pathlib import Path
        import lyric_harness as LH
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "quality"))
        import reader_cases as RC
        lines = [t for t in RC.generated_lines(400, seed=5)
                 if not any(c in t for c in "\x85\x1c\x1d\x1e  \x0b\x0c\r")
                 and unicodedata.is_normalized("NFC", unicodedata.normalize("NFC", t))
                 and LH.reader_line(t, False).tokens][:60]
        text = "\n".join(lines)
        session, records, _ = complete(source(text), schemas=[])
        tokens = [r for r in records if r["kind"] == "token"]
        self.assertEqual(len(tokens), sum(len(w) for w in session.stream.lexical_tokens))
        checked = 0
        for r in tokens:
            nr = r["normalized_range"]
            if nr is None:
                continue
            parts = [p["codepoint_range"] for p in nr.get("parts", [])] or [nr["codepoint_range"]]
            raw = "".join(text[a:b] for a, b in parts)
            line = text[:parts[0][0]].count("\n")
            if not unicodedata.is_normalized("NFC", lines[line]):
                continue          # a recomposed segment maps whole (RawSpans)
            self.assertEqual(LH.normalise_word(raw), r["text"], (lines[line], r))
            exact = [x for x in r["source_ranges"] if x.get("precision") == "exact"]
            if len(exact) == len(parts):
                units = text.encode("utf-16-le")
                for x, (a, b) in zip(exact, parts):
                    self.assertEqual(x["codepoint_range"], [a, b])
                    ua, ub = x["utf16_range"]
                    self.assertEqual(units[2 * ua:2 * ub].decode("utf-16-le"), text[a:b])
            checked += 1
        self.assertGreater(checked, 100)

    def test_english_coordinates_follow_joined_enclitics_and_repeated_hyphens(self):
        # Reader scheme v1 (legacy replay): a hyphen run joins its words into
        # ONE token and the pre-batch projection locates it.
        import lyric_harness as LH
        a, b, c, d, e = self.words(5, lambda w: w.isalpha() and len(w) > 2)
        text = f"😀 {a} ’s {b}\n{c}--{d} {e}"
        la, lb, lc, ld, le = map(len, (a, b, c, d, e))
        at_b = 6 + la
        at_c = at_b + lb + 1
        at_e = at_c + lc + 2 + ld + 1
        with LH.reader_scheme_scope("v1"):
            session, records, _ = complete(source(text), schemas=[])
        tokens = [r for r in records if r["kind"] == "token"]
        self.assertEqual([r["text"] for r in tokens], [f"{a}'s", b, f"{c}--{d}", e], self.note)
        joined, high, hyphenated, cat = tokens
        self.assertEqual(joined["normalized_range"]["codepoint_range"], [2, 5 + la], self.note)
        self.assertEqual(joined["normalized_range"]["precision"], "span")
        self.assertEqual([r["codepoint_range"] for r in joined["normalized_range"]["parts"]], [[2, 2 + la], [3 + la, 5 + la]])
        self.assertEqual([r["codepoint_range"] for r in joined["source_ranges"]], [[2, 2 + la], [3 + la, 5 + la]])
        self.assertEqual([r["utf16_range"] for r in joined["source_ranges"]], [[3, 3 + la], [4 + la, 6 + la]])
        self.assertEqual(high["normalized_range"]["codepoint_range"], [at_b, at_b + lb])
        self.assertEqual(hyphenated["normalized_range"]["codepoint_range"], [at_c, at_c + lc + 2 + ld])
        self.assertEqual(cat["normalized_range"]["codepoint_range"], [at_e, at_e + le])
        self.assertEqual(session.stream.lexical_tokens, ((f"{a}'s", b), (f"{c}--{d}", e)), self.note)

    def test_native_refused_punctuation_token_keeps_its_complete_range(self):
        # Two cited Sanskrit words, the first closed by a comma: the comma
        # stays on the token and the token's range covers it.
        line = _cited("san_bilhana_caurapancasika.txt", 49)[0].split()
        first, second = line[1], line[2]
        _, records, _ = complete(source(f"{first}, {second}", "san"), schemas=[])
        tokens = [r for r in records if r["kind"] == "token"]
        self.assertEqual([r["text"] for r in tokens], [first + ",", second])
        self.assertEqual(tokens[0]["normalized_range"]["codepoint_range"], [0, len(first) + 1])
        self.assertEqual(tokens[1]["normalized_range"]["codepoint_range"],
                         [len(first) + 2, len(first) + 2 + len(second)])

    def test_native_definitions_and_knowledge_sets_survive_json(self):
        # Cited last words: a Persian pair the module rhymes, one it does
        # not, one it cannot decide; a Sanskrit pair that rhymes to depth 1
        # and not to depth 2.
        last = lambda name, n: _cited(name, n)[0].split()[-1]
        fas = get("fas")
        f = "fas_hafez_ganjoor.txt"
        self.assertIs(fas.rhymes(last(f, 84), last(f, 88)), True)
        self.assertIs(fas.rhymes(last(f, 83), last(f, 84)), False)
        self.assertIsNone(fas.rhymes(last(f, 59), last(f, 61)))
        san = get("san")
        s = "san_bilhana_caurapancasika.txt"
        self.assertTrue(san.rhymes(last(s, 46), last(s, 58), depth=1))
        self.assertFalse(san.rhymes(last(s, 46), last(s, 58), depth=2))
        self.assertEqual(json_safe(("N", "D")), ["N", "D"])
        self.assertEqual(json_safe(frozenset(("IH", "AY"))), {"kind": "readings", "values": ["AY", "IH"]})

    def test_stale_resume_and_unknown_method_fail_explicitly(self):
        a, b, c = self.words(3, str.isalpha)
        reading = source(f"{a}\n{b}")
        session = AnalysisSession(reading, requested={"layers": ["sound"], "schemas": []})
        checkpoint = session.step(1)["checkpoint"]
        with self.assertRaisesRegex(ValueError, "STALE_READING"):
            AnalysisSession(source(f"{a}\n{c}"), requested={"layers": ["sound"], "schemas": []}, checkpoint=checkpoint)
        with self.assertRaisesRegex(ValueError, "UNSUPPORTED_METHOD"):
            AnalysisSession(reading, requested_methods=["schema:not-real"])
        with self.assertRaisesRegex(ValueError, "INVALID_DECLARATION"):
            AnalysisSession(reading, {"narrativ": {"source": "typo"}})
        with self.assertRaisesRegex(ValueError, "INVALID_DECLARATION"):
            AnalysisSession(reading, {"hooks": [{"text": a, "source": 23}]})
        with self.assertRaisesRegex(ValueError, "INVALID_DECLARATION"):
            AnalysisSession(reading, [])
        persian = _cited("fas_hafez_ganjoor.txt", 690)[0]
        with self.assertRaisesRegex(ValueError, "UNSUPPORTED_METHOD"):
            AnalysisSession(source(persian, "fas"), {"pronunciations": [{"word": persian.split()[0]}]})
        with self.assertRaisesRegex(ValueError, "UNSUPPORTED_METHOD"):
            AnalysisSession(reading, requested_methods=[method_id("native", "fas.qafiya")])

    def test_crlf_ranges_and_private_declaration_prose(self):
        a, b = self.words(2, str.isalpha)
        _, rows, _ = complete(source(f"😀 {a}\r\n{b}"), schemas=[])
        second = next(r for r in rows if r["kind"] == "token" and r["text"] == b)
        self.assertEqual(second["source_ranges"][0]["codepoint_range"], [4 + len(a), 4 + len(a) + len(b)])
        self.assertEqual(second["source_ranges"][0]["utf16_range"], [5 + len(a), 5 + len(a) + len(b)])
        one = {"sound": {"caesura": {"positions": {}, "source": "private user A prose"}}}
        two = {"sound": {"caesura": {"positions": {}, "source": "private user B prose"}}}
        reading = source(f"{a}\n{b}")
        x, rows, _ = complete(reading, one, ["cynghanedd groes"])
        y, _, _ = complete(reading, two, ["cynghanedd groes"])
        self.assertEqual(x.identity["hash"], y.identity["hash"])
        self.assertNotIn("private user", canonical_json(rows))

    def test_private_redaction_does_not_validate_whitespace_only_sources(self):
        a, b = self.words(2, str.isalpha)
        reading = source(f"{a}\n{b}")
        invalid = [
            {"sound": {"caesura": {"positions": {}, "source": " \t\n"}}},
            {"hooks": [{"text": a, "source": " \t\n"}]},
        ]
        for declaration in invalid:
            with self.subTest(declaration=declaration):
                with self.assertRaisesRegex(ValueError, "INVALID_DECLARATION|nonempty source"):
                    complete(reading, declaration, schemas=[], layers=["sound", "form"])

    def test_resource_envelope_is_an_explicit_pause_not_a_population_cutoff(self):
        a, b = self.words(2, str.isalpha)
        with patch.dict("os.environ", {"LIBRARY_READER_MAX_RSS_MIB": "1"}):
            with patch("library.analysis._reader_rss_bytes", return_value=2 * 1024 * 1024):
                with self.assertRaisesRegex(ValueError, "RESOURCE_LIMIT.*No source or comparison was dropped"):
                    AnalysisSession(source(f"{a}\n{b}"))

    def test_partial_beatgrid_does_not_make_unplaced_units_off_beat(self):
        # Four one-syllable words: a unit is a syllable, and the beat frame
        # names syllable numbers.
        a, b, c, d = self.words(4, _mono)
        first, second = f"{a} {b}", f"{c} {d}"
        reading = source(f"{first}\n{second}")
        reading["lines"] = [{"id": "a", "kind": "lyric", "text": first, "normalized_cp_range": [0, len(first)], "analysis_line": 1},
                            {"id": "b", "kind": "lyric", "text": second,
                             "normalized_cp_range": [len(first) + 1, len(first) + 1 + len(second)], "analysis_line": 2}]
        declaration = {"beatgrid": {"meter": {"beats": 4, "unit": 4, "groups": [2, 2]},
            "positions": [{"line_id": "a", "unit": 1, "pulse": 0}], "derived_from": "asserted", "source": "caller-owned test"}}
        session, rows, _ = complete(reading, declaration, ["offbeat internal rhyme"])
        row = next(r for r in rows if r["kind"] == "method_result")
        self.assertEqual(row["coverage"], "refused")
        self.assertIn("beatgrid_complete", row["refusal"]["missing"])
        declaration["beatgrid"]["positions"] = [{"line_id": lid, "unit": unit, "pulse": unit - 1}
            for lid in ("a", "b") for unit in (1, 2)]
        session, _, _ = complete(reading, declaration, ["offbeat internal rhyme"])
        self.assertEqual(session.stream.frames.beat, {0: (0,), 1: (2,)})

    def test_oversized_form_and_figure_details_roundtrip_across_restart(self):
        a, b = self.words(2, str.isalpha)
        reading = source(f"{a}\n{b}")
        committed, checkpoint = [], None
        # Size fillers: an emoji and Arabic-script letters, repeated.
        huge = {"text": "\U0001F600ببب" * 100000, "members": [list(range(40))] * 12000}
        self.assertGreater(len(canonical_json(huge).encode("utf-8")), 2 * 1024 * 1024)
        session, raw = None, None
        for step in range(1000):
            if session is None or step % 14 == 0:
                with patch("library.analysis.runtime_identity", return_value=_FIXTURE_RUNTIME):
                    session = AnalysisSession(reading, requested={"layers": ["form"]}, checkpoint=checkpoint)
                session.tasks = [("form", "form")]
                if raw is None:
                    raw = [session._record("form_result", "form", "large-form", path=[], result=huge, coverage="answered"),
                           session._record("relation_figure", "form", "large-figure", edges=huge, verdict="true")]
                session._task_generator = lambda phase, name: iter(raw)
            result = session.step(1, max_bytes=65536)
            self.assertLess(len(canonical_json(result).encode("utf-8")), 2 * 1024 * 1024)
            self.assertTrue(all(len(canonical_json(r).encode("utf-8")) < 32768 for r in result["records"]))
            committed.extend(result["records"])
            checkpoint = result["checkpoint"]
            if result["done"]:
                break
        else:
            self.fail("detail emission did not exhaust")
        restored = list(resolve_detail_records(committed))
        self.assertEqual(restored, raw)
        self.assertEqual(len({r["id"] for r in committed}), len(committed))
        damaged = copy.deepcopy(committed)
        next(r for r in damaged if r["kind"] == "detail_part")["json_fragment"] += "x"
        with self.assertRaisesRegex(ValueError, "RESULT_EXPIRED"):
            list(resolve_detail_records(damaged))


class ResumeKeepsRefusals(Drew, unittest.TestCase):
    def _text(self):
        """Two lines of five drawn disputed words each, then one drawn word:
        a whole-line pair that holds more disputed words than EDGE_COMBOS
        allows combinations for."""
        w = self.words(10, lambda x: x.isalpha() and _is_disputed(x))
        return f"{' '.join(w[:5])}\n{' '.join(w[5:])}\n{self.words(1, str.isalpha)[0]}"

    def test_an_unsearched_reading_combination_survives_a_restart(self):
        # One whole-line pair holds more disputed words than combinations
        # `EDGE_COMBOS` allows. `_any_reading` recorded that per candidate,
        # outside the generator a resume fast-forwards, so a restarted
        # traversal reported the method answered.
        reading = source(self._text())
        schemas = ["parechesis / general consonance"]
        _, whole, _ = complete(reading, schemas=schemas)
        result = next(r for r in whole if r["kind"] == "method_result")
        self.assertEqual(result["coverage"], "refused", self.note)
        self.assertEqual(result["refusal"]["kind"], "reading_combinations", self.note)
        for batch in (1, 7):
            _, resumed, _ = complete(reading, schemas=schemas, batch=batch, restart=True)
            self.assertEqual(canonical_json(resumed), canonical_json(whole), self.note)

    def test_every_checkpoint_key_is_declared(self):
        # `incomplete` was written to the checkpoint without a place in
        # `ReaderCheckpoint`, the documented shape of a checkpoint.
        import typing
        from library.contracts import ReaderCheckpoint
        reading = source(self._text())
        _, _, last = complete(reading, schemas=["parechesis / general consonance"])
        self.assertIn("incomplete", last["checkpoint"], self.note)
        # contracts.py defers annotations, so `__optional_keys__` is empty;
        # resolving the hints is what sees NotRequired.
        hints = typing.get_type_hints(ReaderCheckpoint, include_extras=True)
        self.assertLessEqual(set(last["checkpoint"]), set(hints))
        self.assertIs(typing.get_origin(hints["incomplete"]), typing.NotRequired)


def _with_words(words):
    """Patch the lexicon with fixture words: {word: [phones, ...]}."""
    import lyric_harness as LH
    original = LH.Lexicon.__init__

    def init(self, *args, **kwargs):
        original(self, *args, **kwargs)
        for word, readings in words.items():
            self.entries[word] = [list(r) for r in readings]
    return patch.object(LH.Lexicon, "__init__", init)


def _edge(rows, a, b):
    """The relation_instance between token coordinates `a` and `b`, or None."""
    want = {f"line:{a[0]}:token:{a[1]}", f"line:{b[0]}:token:{b[1]}"}
    return next((r for r in rows if r["kind"] == "relation_instance"
                 and {r["a"]["token_ids"][0], r["b"]["token_ids"][0]} == want), None)


def _domain_cells(domain):
    toks = domain["tokens"]
    return {(toks[int(i)], toks[j]) for i, runs in domain["pairs"].items()
            for first, last in runs for j in range(first, last + 1)}


def _clean_line(line):
    """A short simple line whose every word has exactly one reading."""
    return _simple(line) and _short(line, 2, 4) and all(_lone(w) for w in CL.words_of(line))


class Fixtured(Drew):
    """Fixture words are drawn non-words the fixture lexicon reads; partners and
    surrounding lines are drawn."""

    def partner(self, tail, absent_onset="Z"):
        """A drawn one-syllable, one-reading word whose reading ends `tail`
        (a stressed vowel, then perhaps a coda) after one onset consonant."""
        E = _entries()
        return self.words(1, lambda w: w.isalpha() and _lone(w) and _nsyl(E[w][0]) == 1
                          and E[w][0][1:] == tail and len(E[w][0]) == len(tail) + 1
                          and E[w][0][0] != absent_onset)[0]

    def text(self, z, p):
        """f'{z} ...' then '... {p}': the fixture word opens line 0, the
        partner closes line 1. -> (text, partner's coordinate)."""
        first, second = self.lines(2, _clean_line)
        return f"{z} {first}\n{second} {p}", (1, len(second.split()))



class ConnectionEvidence(Fixtured, unittest.TestCase):
    """The evidence the connection views read (design contract, 2026-10-30):
    merged readings searched, per-edge search and quantifier, a reason on
    every undecided edge, the syllables compared, and each method's domain.

    The fixture words are drawn non-words (`self.nonwords`) the fixture
    lexicon reads: a MERGED word has two readings of one syllable, folded into
    knowledge sets; the partner is a drawn one-reading word of the stated
    sound, and the lines around them are drawn clean lines."""

    def test_an_open_merged_set_is_settled_under_whole_readings(self):
        z, = self.nonwords(1)
        p = self.partner(["IY1"])
        text, at = self.text(z, p)
        reading = source(text)
        with _with_words({z: [["Z", "IY1"], ["Z", "AH0"]]}):
            session, rows, _ = complete(reading, schemas=["internal rhyme"])
            self.assertIn((0, 0), session._merged)
            edge = _edge(rows, (0, 0), at)
            self.assertEqual(edge["verdict"], "true", self.note)
            self.assertEqual(edge["reading"], {"rule": "any_reading", "witness": [f"{z} = Z IY1"]})
            # Both readings were AVAILABLE (inside the cap) but the search
            # stopped at its first witness: one of two judged, so partial.
            self.assertEqual(edge["reading_search"], {"state": "partial", "combinations_examined": 1,
                                                      "combination_limit": 64, "termination_reason": "witness_found"})
            self.assertEqual(edge["quantifier"], "exists_compatible_reading")
            # What was compared is the witness reading's syllable, not the set.
            self.assertEqual(edge["compared"]["a"][0]["nucleus"], "IY")
            # Unsearched, the same pair stays open on the set: the check above
            # is what the merged search changed.
            with patch.object(AnalysisSession, "_merged_touched", lambda self, st, *spans: set()):
                _, before, _ = complete(reading, schemas=["internal rhyme"])
            self.assertEqual(_edge(before, (0, 0), at)["verdict"], "undecided")
            self.assertEqual(_edge(before, (0, 0), at)["undecided_reason"], "channel_unknown")

    def test_an_open_merged_set_every_reading_fails_is_false(self):
        # The word's readings disagree on nucleus AND coda, so the sets leave
        # it open against the partner while each whole reading fails one
        # channel.
        z, = self.nonwords(1)
        p = self.partner(["IY1", "T"])
        text, at = self.text(z, p)
        reading = source(text)
        with _with_words({z: [["Z", "IY1", "D"], ["Z", "UW1", "T"]]}):
            _, rows, _ = complete(reading, schemas=["internal rhyme"])
            # False is counted, never recorded.
            self.assertIsNone(_edge(rows, (0, 0), at), self.note)
            self.assertFalse([r for r in rows if r["kind"] == "relation_instance" and r["verdict"] == "undecided"])
            with patch.object(AnalysisSession, "_merged_touched", lambda self, st, *spans: set()):
                _, before, _ = complete(reading, schemas=["internal rhyme"])
            self.assertEqual(_edge(before, (0, 0), at)["verdict"], "undecided")

    def test_a_capped_merged_search_is_partial_on_the_edge_only(self):
        # A merged word forms no bucket key, so a cap on its readings can
        # leave an edge undecided but never hide a pair: the edge says
        # `partial` and the method stays answered. A disputed word's cap,
        # which can hide a pair, still refuses the method (the tests above).
        z, = self.nonwords(1)
        text, at = self.text(z, self.partner(["IY1", "T"]))
        with _with_words({z: [["Z", "IY1", "D"], ["Z", "UW1", "T"]]}), patch.object(AnalysisSession, "EDGE_COMBOS", 1):
            _, rows, _ = complete(source(text), schemas=["internal rhyme"])
            edge = _edge(rows, (0, 0), at)
            self.assertEqual(edge["verdict"], "undecided", self.note)
            self.assertEqual(edge["undecided_reason"], "combination_cap")
            self.assertEqual(edge["reading_search"], {"state": "partial", "combinations_examined": 1,
                                                      "combination_limit": 1, "reason": "combination_cap",
                                                      "termination_reason": "combination_cap"})
            result = next(r for r in rows if r["kind"] == "method_result")
            self.assertEqual(result["coverage"], "answered")

    def test_a_search_stopped_at_its_witness_is_exhaustive_only_if_nothing_was_left(self):
        # Available-combination completeness is not evaluated completeness
        # (3PO, #641): the first word's witness is its FIRST reading (one of
        # two judged, partial); the second's is its LAST (both judged,
        # exhaustive).
        first, last = self.nonwords(2)
        p = self.partner(["IY1"])
        words = {first: [["Z", "IY1"], ["Z", "AH0"]], last: [["Z", "AH0"], ["Z", "IY1"]]}
        with _with_words(words):
            for word, state, examined in ((first, "partial", 1), (last, "exhaustive", 2)):
                with self.subTest(state=state):
                    text, at = self.text(word, p)
                    _, rows, _ = complete(source(text), schemas=["internal rhyme"])
                    search = _edge(rows, (0, 0), at)["reading_search"]
                    self.assertEqual((search["state"], search["combinations_examined"],
                                      search["termination_reason"]), (state, examined, "witness_found"), self.note)

    def test_a_failed_rebuild_is_never_counted_as_judged(self):
        # Fault injection (3PO, #641): the first of the word's two readings
        # cannot be rebuilt. Only the second is judged, so the search is
        # never `exhaustive`, whether that reading holds (witness, partial)
        # or fails (undecided, partial, rebuild_unavailable).
        z, = self.nonwords(1)
        p = self.partner(["IY1"])
        text, at = self.text(z, p)
        original = AnalysisSession._line_stream
        failed = []

        def first_fails(self, lines, combo):
            # The first-listed reading's rebuild fails; every other builds.
            if any(tuple(c[2]) == tuple(fail) for c in combo.values()):
                failed.append(self._combo_key(combo))
                return None
            return original(self, lines, combo)
        for words, verdict_ in (({z: [["Z", "IY1"], ["Z", "AH0"]]}, "undecided"),
                                ({z: [["Z", "UW1"], ["Z", "IY1"]]}, "true")):
            failed.clear()
            fail = words[z][0]
            with self.subTest(readings=words[z]), _with_words(words), \
                    patch.object(AnalysisSession, "_line_stream", first_fails):
                _, rows, _ = complete(source(text), schemas=["internal rhyme"])
                edge = _edge(rows, (0, 0), at)
                self.assertEqual(edge["verdict"], verdict_, self.note)
                self.assertEqual(edge["reading_search"]["state"], "partial")
                self.assertEqual(edge["reading_search"]["combinations_examined"], 1)
                self.assertTrue(failed)
                if verdict_ == "undecided":
                    self.assertEqual(edge["undecided_reason"], "rebuild_unavailable")
                    self.assertEqual(edge["reading_search"]["termination_reason"], "rebuild_unavailable")

    def test_a_locus_only_some_readings_have_is_never_certified(self):
        # The fixture word's readings share a syllable count (MERGED) but not
        # their stress, so its last-stressed anchor -- and its internal-rhyme
        # span -- exists under each reading and not on the knowledge set. The
        # domain must not certify its cells False or outside (3PO, #641): it
        # names the occurrence as reading-dependent. Before it stands a
        # drawn merged one-syllable word whose readings keep one stress.
        E = _entries()
        z, = self.nonwords(1)
        same_stress = lambda w: (w.isalpha() and len(E[w]) > 1 and _nsyl(E[w][0]) == 1
                                 and len({tuple(x) for x in E[w]}) > 1
                                 and len({tuple(p[-1] for p in x if p[-1].isdigit()) for x in E[w]}) == 1)
        before = self.words(1, same_stress)[0]
        after, second = self.lines(2, _clean_line)
        words = {z: [["Z", "IY1", "T", "AH0"], ["Z", "IY0", "T", "AH1"]]}
        with _with_words(words):
            session, rows, _ = complete(source(f"{before} {z} {after}\n{second}"), schemas=["internal rhyme"])
            self.assertIn((0, 1), session._merged)
            domain = next(r for r in rows if r["kind"] == "method_result")["domain"]
            self.assertIn("line:0:token:1", domain["reading_dependent_tokens"], self.note)
            # Not merely absent: the word before it is merged too, but its
            # one syllable is the anchor under every reading, so it stays
            # certified.
            self.assertIn((0, 0), session._merged, self.note)
            self.assertNotIn("line:0:token:0", domain["reading_dependent_tokens"], self.note)

    def test_a_restressed_merged_word_is_discovered_under_its_readings(self):
        # The fixture word's readings share a syllable count but not their
        # stress: its knowledge set has no last-stressed syllable, so no span
        # over it is enumerated and no pair reaches the search. Its readings
        # rebuild its line, as a disputed word's do, and the rhyme one of them
        # makes with a second fixture word is found -- inside the domain
        # (3PO's #641 fixture). Two drawn rhyming words are the other lines.
        z, b = self.nonwords(2)
        c, d = self.word_pairs(1)[0]
        words = {z: [["Z", "IY1", "T", "AH0"], ["Z", "IY0", "T", "AH1"]],
                 b: [["B", "IY1", "T", "AH0"]]}
        with _with_words(words):
            session, rows, _ = complete(source(f"{z}\n{b}\n{c}\n{d}"), schemas=["perfect rhyme"])
            self.assertIn((0, 0), session._restressed)
            edge = _edge(rows, (0, 0), (1, 0))
            self.assertEqual(edge["verdict"], "true", self.note)
            self.assertEqual(edge["reading"]["witness"], [f"{z} = Z IY1 T AH0"])
            domain = next(r for r in rows if r["kind"] == "method_result")["domain"]
            self.assertIn(("line:0:token:0", "line:1:token:0"), _domain_cells(domain))
            self.assertIn("line:0:token:0", domain["reading_dependent_tokens"])

    def test_every_undecided_edge_names_a_declared_reason(self):
        import typing
        from library.contracts import UndecidedReason
        allowed = set(typing.get_args(UndecidedReason))
        # Drawn lines, each with disputed words, the last with a rhyme pair.
        where = lambda l: _simple(l) and _short(l, 5, 9) and _n_disputed(l) >= 2
        a, b = self.lines(2, where)
        c, = self.lines(1, lambda l: _simple(l) and _short(l, 3, 7))
        _, rows, _ = complete(source(f"{a}\n{b}\n{c}"), schemas=["internal rhyme", "perfect rhyme", "multisyllabic rhyme"])
        # Whole figures too: a chain rhyme the end words leave open. (L13 left
        # cynghanedd sain open only on empty onsets, which M-323's real-
        # consonant rule now judges False.) The pair is the first of the
        # drawn line pairs, ending in a merged word, whose figure the engine
        # leaves undecided.
        E = _entries()
        merged_end = lambda l: (_simple(l) and _short(l, 4, 8) and len(E[CL.words_of(l)[-1]]) > 1
                                and not _is_disputed(CL.words_of(l)[-1]))
        pairs = self.line_pairs(12, "rhyme", merged_end)
        for first, second in pairs:
            _, chain, _ = complete(source(f"{first}\n{second}"), schemas=["chain rhyme (rap)"])
            figures = [r for r in resolve_detail_records(chain) if r["kind"] == "relation_figure"]
            if "undecided" in [r["verdict"] for r in figures]:
                break
        else:
            self.fail("no drawn pair left a chain rhyme undecided " + self.note)
        for r in figures:
            self.assertEqual(r["verdict"] == "undecided", "undecided_reason" in r, r["id"])
            if "undecided_reason" in r:
                self.assertIn(r["undecided_reason"], allowed)
        edges = [r for r in rows if r["kind"] == "relation_instance"]
        self.assertTrue(edges, self.note)
        for r in edges:
            self.assertIn(r["quantifier"], ("exists_compatible_reading", "first_listed_reading"))
            self.assertIn(r["reading_search"]["state"], ("not_needed", "exhaustive", "partial", "unavailable"))
            self.assertEqual(r["verdict"] == "undecided", "undecided_reason" in r, r["id"])
            if "undecided_reason" in r:
                self.assertIn(r["undecided_reason"], allowed)

    def test_a_domain_names_its_reading_policy(self):
        # A work with sound declarations keeps first-listed readings, so a
        # disputed word's missing record is only its first reading's False:
        # the domain says so and lists the word (3PO, #646). Searched, the
        # same word is answered for every reading.
        z, = self.nonwords(1)
        words = {z: [["Z", "AY1", "ER0"], ["Z", "AY1", "R"]]}
        first, second = self.lines(2, _clean_line)
        reading = source(f"{z} {first}\n{second}")
        declared = {"sound": {"caesura": {"source": "caller-owned empty map", "positions": {}}}}
        with _with_words(words):
            for declarations, policy, dependent in ((None, "exists_compatible_reading", False),
                                                    (declared, "first_listed_reading", True)):
                _, rows, _ = complete(reading, declarations, ["internal rhyme"])
                domain = next(r for r in rows if r["kind"] == "method_result")["domain"]
                self.assertEqual(domain["reading_policy"], policy, self.note)
                self.assertEqual("line:0:token:0" in domain["reading_dependent_tokens"], dependent, policy)

    def test_first_listed_scopes_say_so_on_the_edge(self):
        # A disputed word opens a two-word line and multisyllabic rhyme is a
        # searched rule, kept on first-listed readings: its edges over the
        # word say so. The line pair is drawn like the first-reading test's.
        (p, q), = self.word_pairs(1, "rhyme", _mono)
        for x, _, y in self.disputed_with_partner(which="tail"):
            if len({x, y, p, q}) < 4 or any(_is_disputed(w) for w in (y, p, q)):
                continue
            session, rows, _ = complete(source(f"{x} {p}\n{y} {q}"), schemas=["multisyllabic rhyme"])
            over = [r for r in rows if r["kind"] == "relation_instance"
                    and "line:0:token:0" in r["a"]["token_ids"] + r["b"]["token_ids"]]
            if sorted(session._disputed) == [(0, 0)] and over:
                break
        else:
            self.fail("no draw had an edge over the disputed word " + self.note)
        self.assertEqual({r["quantifier"] for r in over}, {"first_listed_reading"}, self.note)

    def test_compared_syllables_are_the_judged_ones(self):
        (first, second), = self.line_pairs(1, "rhyme", lambda l: _calm(l) and _short(l, 3, 6))
        _, rows, _ = complete(source(f"{first}\n{second}"), schemas=["perfect rhyme"])
        syllables = {r["unit_id"]: r["syllable"] for r in rows if r["kind"] == "syllable"}
        edges = [r for r in rows if r["kind"] == "relation_instance"]
        self.assertTrue(edges, self.note)
        for r in edges:
            if "reading" not in r:
                self.assertEqual(r["compared"]["a"], [syllables[u] for u in r["a"]["unit_ids"]])
                self.assertEqual(r["compared"]["b"], [syllables[u] for u in r["b"]["unit_ids"]])

    def test_domain_is_the_loci_the_method_binds(self):
        # Every word starts on a consonant: a vowel-initial word alliterates
        # with the others as one class and adds cells the count below leaves out.
        starts = lambda l: all(not r[0][-1].isdigit() for w in CL.words_of(l) for r in _entries()[w])
        three, = self.lines(1, lambda l: _calm(l) and starts(l) and len(l.split()) == 3)
        four, = self.lines(1, lambda l: _calm(l) and starts(l) and len(l.split()) == 4)
        _, rows, _ = complete(source(f"{three}\n{four}"), schemas=["alliteration", "perfect rhyme", "multisyllabic rhyme"])
        domains = {r["schema_name"]: r["domain"] for r in rows if r["kind"] == "method_result"}
        alliteration = _domain_cells(domains["alliteration"])
        # Same-line pairs only: three on line 0, six on line 1, none across.
        self.assertEqual(len(alliteration), 3 + 6, self.note)
        self.assertTrue(all(a.split(":")[1] == b.split(":")[1] for a, b in alliteration))
        self.assertEqual(_domain_cells(domains["perfect rhyme"]), {("line:0:token:2", "line:1:token:3")}, self.note)
        self.assertEqual(domains["alliteration"]["ordering"], "role_ordered")
        self.assertEqual(domains["multisyllabic rhyme"], {"projection": "none", "reason": "multi_token_spans"})
        # Every record of a projected method lies inside its domain, in the
        # same roles: the domain is the question the engine asked.
        for r in rows:
            if r["kind"] == "relation_instance" and r["schema_name"] in ("alliteration", "perfect rhyme"):
                pair = (r["a"]["token_ids"][0], r["b"]["token_ids"][0])
                self.assertIn(pair, _domain_cells(domains[r["schema_name"]]))

    def test_inside_the_domain_a_missing_record_is_the_engines_false(self):
        # The equality test (R2 B7.1), on the reference route's own answers:
        # every domain pair's Library verdict -- its record, or False where
        # there is none -- is what the engine's any-reading pair judge says.
        from quality.phonology.eng import _reading_scope
        reading = source("\n".join(self.lines(3, lambda l: _calm(l) and _short(l, 4, 6))))
        for name in ("alliteration", "perfect rhyme"):
            with self.subTest(schema=name):
                session, rows, _ = complete(reading, schemas=[name])
                st = session.stream
                domain = next(r for r in rows if r["kind"] == "method_result")["domain"]
                held = {(r["a"]["token_ids"][0], r["b"]["token_ids"][0]): r["verdict"]
                        for r in rows if r["kind"] == "relation_instance"}

                def rebuild(phon):
                    return RL.build_stream(st.text_lines, phon, line_status=st.line_status)

                def at(token_id):
                    parts = token_id.split(":")
                    return int(parts[1]), int(parts[3])
                # A reading-dependent cell is certified neither way.
                dependent = set(domain["reading_dependent_tokens"])
                cells = {c for c in _domain_cells(domain) if not dependent & set(c)}
                self.assertTrue(cells, self.note)
                with _reading_scope(), RL._line_read_scope():
                    for a, b in cells:
                        engine, _ = RL.pair_satisfies_any(RL.REGISTRY[name], st, at(a), at(b), rebuild)
                        self.assertEqual(held.get((a, b), "false"),
                                         {True: "true", False: "false", None: "undecided"}[engine], (a, b))


class ASungAdLibIsNotTheEndWord(unittest.TestCase):
    """FIX PASS, 2026-12-08 (R2's r16; the owner's decision 5 of 4 Dec, #665):
    the analysis reads parentheses as sung, and a parenthetical that closes a
    line after other words is sung but is not the line's end word. The
    analysis pairs each line's END word -- the word before the ad-lib, the
    one the line without it ends on (`_native_candidates`).

    Drawn: rhyming pairs of lines (`corpus_lines.draw_pairs`) and words
    whose end keys match neither line's, one closing each line in
    parentheses."""

    def test_the_analysis_pairs_the_word_before_the_ad_lib(self):
        import lyric_harness as LH
        pairs = CL.draw_pairs(4, "analysis/sung-adlib",
                              where=CL.filter_from("4-8", plain=True, is_readable=True,
                                                   keyed=True))
        words = [w["word"] for w in CL.draw_words(
            40, "analysis/sung-adlib/word",
            where=CL.filter_from(plain=True, is_readable=True, keyed=True))]
        for a, b in pairs:
            key = CL.end_key(a, "rhyme")
            first = next(w for w in words if CL.end_key(w, "rhyme") not in (None, key))
            second = next(w for w in words if CL.end_key(w, "rhyme") not in (
                None, key, CL.end_key(first, "rhyme")))
            text = f"{a} ({first})\n{b} ({second})"
            session = AnalysisSession(source(text), None, {"layers": ["sound"]}, None,
                                      load_records=lambda mid: iter(()))
            (_, wa), (_, wb) = next(iter(session._native_candidates()))
            self.assertEqual((wa, wb), (LH.raw_final_token(a, False),
                                        LH.raw_final_token(b, False)), text)


def _sound(reading, keys, batch=256, restart=False):
    """A whole traversal of the named shared-sound methods, committed as a
    worker would; restarted from each checkpoint when `restart`."""
    from library.registry import shared_sound_name
    mids = [method_id("shared_sound", shared_sound_name(k)) for k in keys]
    committed, checkpoint, session = [], None, None
    for _ in range(20000):
        if session is None or restart:
            with patch("library.analysis.runtime_identity", return_value=_FIXTURE_RUNTIME):
                session = AnalysisSession(reading, None, {"layers": ["sound"]}, checkpoint, requested_methods=mids,
                    load_records=lambda mid: (r for r in committed if r.get("method_id") == mid))
        last = session.step(batch)
        committed.extend(last["records"])
        checkpoint = last["checkpoint"]
        if last["done"]:
            return session, list(resolve_detail_records(committed)), last
    raise AssertionError("reader traversal did not exhaust")


def _sound_edges(rows, key):
    return [r for r in rows if r["kind"] == "relation_instance" and r.get("method_name") == key + "@v1"]


def _token(rows, li, ti):
    return next(r for r in rows if r["kind"] == "token" and r["token_id"] == f"line:{li}:token:{ti}")


def _rhotic_variants(word):
    """A one-syllable word the lexicon reads rhotic and non-rhotic."""
    r = _entries().get(word, [])
    return (word.isalpha() and len(r) == 2 and _nsyl(r[0]) == _nsyl(r[1]) == 1
            and (r[0] == r[1] + ["R"] or r[1] == r[0] + ["R"]))


class ReadingOutcomes(Fixtured, unittest.TestCase):
    """Item 5 (#637 6547011992, corrected 6547475463 / 6547751176 /
    6547785583; shapes BB8 6547502531): what the any-reading search already
    judged, carried on the edge as complete role-bound assignments, and the
    readings it varies, carried on the token. Only listed assignments are
    known; every other combination stays uncomputed. No new search."""

    @staticmethod
    def member(assignment, occurrence):
        return next(m for m in assignment if m["occurrence"] == occurrence)

    def rhotic(self):
        return self.words(1, _rhotic_variants)[0]

    def test_an_alternative_judged_before_the_witness_is_a_full_assignment(self):
        # The fixture word's witness is its LAST reading: the first was
        # judged and failed.
        z, = self.nonwords(1)
        p = self.partner(["IY1"])
        text, at = self.text(z, p)
        with _with_words({z: [["Z", "AH0"], ["Z", "IY1"]]}):
            _, rows, _ = complete(source(text), schemas=["internal rhyme"])
        edge = _edge(rows, (0, 0), at)
        self.assertEqual(edge["verdict"], "true", self.note)
        [judged] = edge["reading_outcomes"]
        self.assertEqual(judged["verdict"], "false")
        zea = self.member(judged["assignment"], "line:0:token:0")
        bee = self.member(judged["assignment"], f"line:{at[0]}:token:{at[1]}")
        self.assertEqual((zea["role"], zea["phones"], zea["held"], zea["display"]),
                         (["a"], "Z AH0", "varied", f"{z} = Z AH0"))
        # The fixed partner is part of the assignment, with its own reading.
        self.assertEqual((bee["role"], bee["held"]), (["b"], "only_reading"))
        # The witness is bound the same way.
        w = self.member(edge["witness_assignment"], "line:0:token:0")
        self.assertEqual((w["phones"], w["held"]), ("Z IY1", "varied"))
        # The pair's own verdict was judged on the word's merged set.
        self.assertEqual((edge["judged_under"]["basis"], edge["judged_under"]["verdict"]),
                         ("merged_set", "undecided"))
        self.assertEqual(self.member(edge["judged_under"]["assignment"], "line:0:token:0")["held"],
                         "merged_set")
        # The agreed summary keeps its shape: nothing private leaks into it.
        self.assertEqual(set(edge["reading_search"]), {"state", "combinations_examined",
                                                       "combination_limit", "termination_reason"})

    def test_a_first_reading_witness_judged_nothing_else(self):
        z, = self.nonwords(1)
        text, at = self.text(z, self.partner(["IY1"]))
        with _with_words({z: [["Z", "IY1"], ["Z", "AH0"]]}):
            _, rows, _ = complete(source(text), schemas=["internal rhyme"])
        edge = _edge(rows, (0, 0), at)
        self.assertEqual(edge["reading_outcomes"], [], self.note)
        tok = _token(rows, 0, 0)
        self.assertEqual(tok["applicable_readings"], ["Z IY1", "Z AH0"])
        self.assertEqual(tok["applicable_source"], "variants")

    def test_repeated_occurrences_of_a_word_are_never_confused(self):
        # The same fixture word on two lines, each paired with one partner:
        # every assignment names its own occurrence, so the two are told
        # apart by id.
        z, = self.nonwords(1)
        p = self.partner(["IY1"])
        first, second, third = self.lines(3, _clean_line)
        k = len(second.split())
        with _with_words({z: [["Z", "AH0"], ["Z", "IY1"]]}):
            _, rows, _ = complete(source(f"{z} {first}\n{second} {p}\n{z} {third}"),
                                  schemas=["internal rhyme"])
        for line in (0, 2):
            edge = _edge(rows, (line, 0), (1, k))
            occurrences = {m["occurrence"] for o in edge["reading_outcomes"] for m in o["assignment"]}
            self.assertIn(f"line:{line}:token:0", occurrences, self.note)
            self.assertNotIn(f"line:{2 - line}:token:0", occurrences, self.note)

    def test_a_capped_search_lists_only_what_it_judged(self):
        z, = self.nonwords(1)
        text, at = self.text(z, self.partner(["IY1", "T"]))
        with _with_words({z: [["Z", "IY1", "D"], ["Z", "UW1", "T"]]}), patch.object(AnalysisSession, "EDGE_COMBOS", 1):
            _, rows, _ = complete(source(text), schemas=["internal rhyme"])
        edge = _edge(rows, (0, 0), at)
        self.assertEqual(edge["verdict"], "undecided", self.note)
        self.assertEqual(len(edge["reading_outcomes"]), edge["reading_search"]["combinations_examined"])
        zeed = self.member(edge["reading_outcomes"][0]["assignment"], "line:0:token:0")
        self.assertEqual((zeed["phones"], zeed["held"]), ("Z IY1 D", "varied"))

    def test_an_edge_no_search_reached_carries_no_outcomes(self):
        a, b = self.rhyme_group(2)
        first, second = self.lines(2, _clean_line)
        _, rows, _ = complete(source(f"{a} {first}\n{second} {b}"), schemas=["internal rhyme"])
        edges = [r for r in rows if r["kind"] == "relation_instance" and r["reading_search"]["state"] == "not_needed"]
        self.assertTrue(edges, self.note)
        for r in edges:
            self.assertNotIn("reading_outcomes", r)
            self.assertNotIn("judged_under", r)

    def test_the_inventory_is_the_declared_row_never_the_dictionary(self):
        # A word the dictionary reads two ways, declared to its other reading.
        E = _entries()
        two = lambda w: (w.isalpha() and len(E[w]) >= 2 and len({_nsyl(r) for r in E[w]}) == 1
                         and _rime(E[w][0]) != _rime(E[w][1]))
        for x in self.words(30, two):
            try:
                y, = self.words(1, lambda w: w.isalpha() and _lone(w) and w != x
                                and _rime(E[w][0]) == _rime(E[x][0]))
                break
            except CL.PoolTooSmall:
                continue
        else:
            self.fail("no draw had a partner " + self.note)
        reading = source(f"{x}\n{y}")
        declaration = {"pronunciations": [{"line": x, "token": 1, "word": x,
            "phones": E[x][1], "basis": "dictionary", "source": "caller-owned alternate reading"}]}
        _, rows, _ = complete(reading, declaration, ["perfect rhyme"])
        tok = _token(rows, 0, 0)
        self.assertEqual(tok["applicable_source"], "declared", self.note)
        self.assertEqual(tok["applicable_readings"], [" ".join(E[x][1])], self.note)
        self.assertGreater(len(tok["reading_choices"]["dictionary_readings"]), 1)

    def test_the_shared_sound_search_keeps_its_judged_assignments(self):
        # The fixture word's first reading leaves its anchor coda open; its
        # second, closed by R as the partner's is, is the witness.
        z, = self.nonwords(1)
        p = self.rhotic()
        E = _entries()
        text, at = self.text(z, p)
        with _with_words({z: [["Z", "AY1", "ER0"], ["Z", "AY1", "R"]]}):
            _, rows, _ = _sound(source(text), ["coda"])
        edge = _edge(_sound_edges(rows, "coda"), (0, 0), at)
        self.assertEqual(edge["verdict"], "true", self.note)
        pid = f"line:{at[0]}:token:{at[1]}"
        got = [(self.member(o["assignment"], "line:0:token:0")["phones"],
                self.member(o["assignment"], pid)["phones"], o["verdict"])
               for o in edge["reading_outcomes"]]
        # The first reading was judged against EACH of the partner's readings:
        # two full assignments, never one per-reading verdict (3PO 6547475463).
        self.assertEqual(got, [("Z AY1 ER0", " ".join(r), "false") for r in E[p]], self.note)
        # The partner has two readings of one syllable (rhotic or not), so the
        # pair's own verdict was judged on its merged set.
        self.assertGreater(len(_token(rows, *at)["applicable_readings"]), 1)
        self.assertEqual(edge["judged_under"]["basis"], "merged_set")

    def test_a_pair_with_no_span_on_the_work_records_its_judged_assignments(self):
        # 3PO 6547785583 (2): the _sound_alt_pair route is instrumented too.
        # The first fixture word has no span on the work's reading; listed
        # with its AH1 reading first, that reading is judged (against the
        # second word's IY) before the IY1 witness.
        za, ba, zl = self.nonwords(3)
        first, second = self.lines(2, _clean_line)
        words = {za: [["Z", "IY0", "T", "AH1"], ["Z", "IY1", "T", "AH0"]],
                 ba: [["B", "IY1", "T", "AH0"]], zl: [["Z", "IY1", "L"]]}
        at = (1, len(second.split()))
        with _with_words(words):
            _, rows, _ = _sound(source(f"{za} {first}\n{second} {ba} {zl}"), ["vowel"])
        edge = _edge(_sound_edges(rows, "vowel"), (0, 0), at)
        self.assertEqual(edge["verdict"], "true", self.note)
        self.assertEqual(edge["judged_under"]["basis"], "no_span_on_work")
        self.assertIsNone(edge["judged_under"]["verdict"])
        [judged] = edge["reading_outcomes"]
        self.assertEqual(self.member(judged["assignment"], "line:0:token:0")["phones"], "Z IY0 T AH1")
        self.assertEqual(judged["verdict"], "false")

    def test_a_missing_span_is_outside_the_locus_never_false(self):
        # 3PO 6547785583 (3): a reading under which a member has no span was
        # not a candidate there; it is recorded outside the locus, never as a
        # predicate False. Fault injection: the fixture word's ER0 reading
        # gives no span.
        z, = self.nonwords(1)
        p = self.rhotic()
        E = _entries()
        text, at = self.text(z, p)
        original = AnalysisSession._sound_spans

        def spans(self, family, st):
            found = original(self, family, st)
            combo = getattr(st, "any_reading_combo", None) or {}
            if list(combo.get((0, 0), (None, None, []))[2]) == ["Z", "AY1", "ER0"]:
                found = {t: v for t, v in found.items() if t != (0, 0)}
            return found
        with _with_words({z: [["Z", "AY1", "ER0"], ["Z", "AY1", "R"]]}), patch.object(AnalysisSession, "_sound_spans", spans):
            _, rows, _ = _sound(source(text), ["coda"])
        edge = _edge(_sound_edges(rows, "coda"), (0, 0), at)
        self.assertEqual(edge["verdict"], "true", self.note)
        pid = f"line:{at[0]}:token:{at[1]}"
        got = [(self.member(o["assignment"], "line:0:token:0")["phones"],
                self.member(o["assignment"], pid)["phones"], o["verdict"])
               for o in edge["reading_outcomes"]]
        self.assertEqual(got, [("Z AY1 ER0", " ".join(r), "outside_locus") for r in E[p]], self.note)

    def test_a_fixed_merged_partner_is_part_of_the_schema_base_provenance(self):
        # A confident base False excludes the merged partner from the search
        # subset, but that partner was still judged as a merged set.
        z, = self.nonwords(1)
        partner = self.rhotic()
        rhotic = next(r for r in _entries()[partner] if r[-1] == "R")
        text, at = self.text(z, partner)
        # The second reading closes on the partner's own vowel and R.
        with _with_words({z: [["Z", "IY1", "ER0"], ["Z", rhotic[-2], "R"]]}):
            session, rows, _ = complete(source(text), schemas=["internal rhyme"])
        edge = _edge(rows, (0, 0), at)
        self.assertIsNotNone(edge, self.note)
        self.assertIn((0, 0), session._disputed)
        self.assertIn(at, session._merged)
        self.assertEqual(edge["verdict"], "undecided")
        under = edge["judged_under"]
        self.assertEqual(under["verdict"], "false")
        partner = self.member(under["assignment"], f"line:{at[0]}:token:{at[1]}")
        self.assertEqual((partner["role"], partner["held"]), (["b"], "merged_set"))
        self.assertEqual(under["basis"], "merged_set")

    def test_the_base_provenance_is_the_stream_it_was_judged_on(self):
        # 3PO 6547785583 (4): a rebuilt stream carries its own assignment.
        from types import SimpleNamespace
        z, = self.nonwords(1)
        text, at = self.text(z, self.partner(["IY1"]))
        with _with_words({z: [["Z", "IY1"], ["Z", "AH0"]]}):
            session, _, _ = complete(source(text), schemas=["internal rhyme"])
        roles = {(0, 0): ["a"], at: ["b"]}
        rebuilt = SimpleNamespace(any_reading_combo={(0, 0): (1, z, ["Z", "AH0"])})
        got = session._judged_under(rebuilt, roles, False, "merged_set")
        self.assertEqual((got["basis"], got["verdict"]), ("rebuilt_assignment", "false"))
        self.assertEqual(self.member(got["assignment"], "line:0:token:0")["phones"], "Z AH0")
        work = session._judged_under(session.stream, roles, None)
        self.assertEqual(work["basis"], "first_listed")


def _mono(word):
    """A one-syllable word with one reading, stressed."""
    r = _entries().get(word)
    return (word.isalpha() and r is not None and len(r) == 1 and _nsyl(r[0]) == 1
            and next(p for p in r[0] if p[-1].isdigit())[-1] == "1")


def _sounds(word):
    """(onset, nucleus, coda) of a one-syllable one-reading word, read off the
    dictionary: the oracle the engine's shared-sound records are checked on."""
    r = _entries()[word][0]
    at = next(i for i, p in enumerate(r) if p[-1].isdigit())
    return tuple(r[:at]), re.sub(r"\d", "", r[at]), tuple(r[at + 1:])


def _oracle(key, a, b):
    """Whether two such words share the sound at the compared position; an
    empty onset or coda is not a sound shared."""
    sa, sb = _sounds(a), _sounds(b)
    if key == "vowel":
        return sa[1] == sb[1]
    part = 2 if key == "coda" else 0
    return sa[part] == sb[part] and bool(sa[part])


def _mono_line(line):
    return _simple(line) and _short(line, 4, 5) and all(_mono(w) for w in CL.words_of(line))


class SharedSound(Fixtured, unittest.TestCase):
    """`namespace: "shared_sound"` (#637): what two occurrences' sounds share
    at one aligned position, read through `relations.pair_channel_reads`
    and judged with the engine's own predicates. Never a registered figure.

    The body of most tests is two drawn lines of one-syllable, one-reading
    words, so the dictionary alone says which pairs share a vowel, a coda or
    an onset; the other fixtures are drawn non-words the fixture lexicon
    reads."""

    def body(self):
        """Two drawn lines (one-syllable one-reading words): the first draw
        in which some pair shares a vowel, some a coda, and some do not."""
        drawn = self.lines(20, _mono_line)
        for i in range(0, 20, 2):
            toks = self.tokens("\n".join(drawn[i:i + 2]))
            pairs = list(itertools.combinations(toks, 2))
            if (any(_oracle("vowel", a[1], b[1]) for a, b in pairs)
                    and any(_oracle("coda", a[1], b[1]) for a, b in pairs)
                    and any(not _oracle("vowel", a[1], b[1]) for a, b in pairs)):
                return "\n".join(drawn[i:i + 2])
        raise AssertionError("no drawn body had both a hold and a miss " + self.note)

    @staticmethod
    def tokens(text):
        return [((li, ti), w) for li, line in enumerate(text.split("\n"))
                for ti, w in enumerate(CL.words_of(line))]

    def test_four_versioned_methods_none_run_by_default(self):
        from library.registry import SHARED_SOUND_METHODS, SHARED_SOUND_LAYER
        rows = [m for m in build_registry()["methods"] if m["namespace"] == "shared_sound"]
        self.assertEqual({m["name"] for m in rows}, {k + "@v1" for k in SHARED_SOUND_METHODS})
        for m in rows:
            self.assertTrue(m["reader_requestable"])
            self.assertEqual(m["layer"], SHARED_SOUND_LAYER)
            self.assertEqual(m["id"], method_id("shared_sound", m["name"]))
        # The two onsets are two families, never one "onset" read.
        self.assertEqual({m["name"]: m["family"] for m in rows if m["channel"] == "onset"},
                         {"onset@v1": "word_start", "stressed_onset@v1": "last_stressed"})
        # All pairs of a work's words is paid only on request.
        session, _, _ = complete(source(self.body()))
        self.assertFalse([t for t in session.tasks if t[0] == "shared_sound"])

    def test_a_hold_is_agreement_at_the_compared_position(self):
        # Every pair of the body's words, each channel: a record exactly where
        # the dictionary says the two share the sound, none where it says they
        # do not (a judged False is counted, not recorded).
        text = self.body()
        _, rows, _ = _sound(source(text), ["vowel", "coda"])
        part = {"vowel": "nucleus", "coda": "coda"}
        held = 0
        for (a, wa), (b, wb) in itertools.combinations(self.tokens(text), 2):
            for key in ("vowel", "coda"):
                edge = _edge(_sound_edges(rows, key), a, b)
                if not _oracle(key, wa, wb):
                    self.assertIsNone(edge, (key, a, b, self.note))
                    continue
                held += 1
                self.assertEqual(edge["verdict"], "true", (key, a, b, self.note))
                self.assertEqual((edge["namespace"], edge["layer"]),
                                 ("shared_sound", "Shared sound (not a registered figure)"))
                ca, cb = edge["compared"]["a"][0][part[key]], edge["compared"]["b"][0][part[key]]
                self.assertEqual(ca, cb, self.note)
                self.assertEqual(edge["channel_versions"]["channel_reads"], RL.CHANNEL_READ_VERSION)
                self.assertEqual(edge["same_spelling"], wa == wb, self.note)
        self.assertGreater(held, 0, self.note)

    def test_a_record_from_the_read_only_primitive_serializes(self):
        # The primitive hands out read-only mappings all the way down, so a
        # caller cannot corrupt its cache; a sound record built from one
        # serializes exactly as from plain dicts (3PO, #646).
        from types import MappingProxyType
        text = self.body()
        session, rows, _ = _sound(source(text), ["vowel"])
        a, b = next((a[0], b[0]) for a, b in itertools.combinations(self.tokens(text), 2)
                    if _oracle("vowel", a[1], b[1]))
        st = session.stream
        spans = session._sound_spans("last_stressed", st)
        read = RL.pair_channel_reads(st, spans[a][0], spans[b][0], "last_stressed")
        self.assertIsInstance(read["reading_context"], MappingProxyType)
        self.assertIsInstance(read["syllables"][0][0], MappingProxyType)
        with self.assertRaises(TypeError):
            read["versions"]["channel_reads"] = 0
        value, record, _ = session._sound_pair("vowel", spans[a][0], spans[b][0])
        self.assertTrue(value)
        self.assertEqual(json.loads(canonical_json(record)), _edge(_sound_edges(rows, "vowel"), a, b), self.note)

    def test_empty_sounds_are_not_shared(self):
        # Two fixture words with no onset and the same closed coda, a word
        # repeated across the lines, two open-coda words.
        u1, u2 = self.nonwords(2)
        E = _entries()
        opens = lambda w: _mono(w) and not _sounds(w)[2]
        cons = lambda w: _mono(w) and _sounds(w)[0]
        o1, o2 = self.words(2, opens)
        w, = self.words(1, cons)
        text = f"{w} {u1} {o1}\n{u2} {o2} {w}"
        with _with_words({u1: [["AA1", "N"]], u2: [["IH1", "N"]]}):
            _, rows, _ = _sound(source(text), ["vowel", "onset", "stressed_onset", "coda"])
        # The first two agree on an EMPTY onset: no real consonant, no hold.
        for key in ("onset", "stressed_onset"):
            self.assertIsNone(_edge(_sound_edges(rows, key), (0, 1), (1, 0)), self.note)
        self.assertIsNone(_edge(_sound_edges(rows, "vowel"), (0, 1), (1, 0)), self.note)
        self.assertEqual(_edge(_sound_edges(rows, "coda"), (0, 1), (1, 0))["verdict"], "true", self.note)
        # The open-coda words agree on an open coda: no hold either.
        self.assertIsNone(_edge(_sound_edges(rows, "coda"), (0, 2), (1, 1)), self.note)
        # Spelled alike is kept and flagged, never dropped.
        same = _edge(_sound_edges(rows, "onset"), (0, 0), (1, 2))
        self.assertEqual((same["verdict"], same["same_spelling"]), ("true", True), self.note)

    def test_a_merged_word_is_judged_under_one_whole_reading(self):
        # Two merged fixture words whose sets overlap on the vowel but cannot
        # agree as sets: the pair is judged under each whole reading, and
        # holds under one.
        m1, m2 = self.nonwords(2)
        first, second = self.lines(2, _clean_line)
        text = f"{m1} {first}\n{m2} {second}"
        words = {m1: [["Z", "IY1"], ["Z", "AH1"]], m2: [["B", "AH1"], ["B", "EY1"]]}
        with _with_words(words):
            _, rows, _ = _sound(source(text), ["vowel"])
        edge = _edge(_sound_edges(rows, "vowel"), (0, 0), (1, 0))
        self.assertEqual(edge["verdict"], "true", self.note)
        self.assertEqual(edge["reading"]["witness"], [f"{m1} = Z AH1", f"{m2} = B AH1"], self.note)
        self.assertEqual(edge["reading_search"]["termination_reason"], "witness_found")
        self.assertEqual(edge["reading_context"]["type"], "pinned")
        # What was compared is the witness reading's vowel, not the set.
        self.assertEqual(edge["compared"]["a"][0]["nucleus"], "AH")

    def test_a_disputed_first_reading_never_answers_false_for_the_others(self):
        # The fixture word's first reading is two syllables, its anchor coda
        # open; its second is one syllable closed by R, as the partner's
        # rhotic reading is.
        z, = self.nonwords(1)
        p = self.words(1, _rhotic_variants)[0]
        text, at = self.text(z, p)
        reading = source(text)
        with _with_words({z: [["Z", "AY1", "ER0"], ["Z", "AY1", "R"]]}):
            session, rows, _ = _sound(reading, ["coda"])
            self.assertIn((0, 0), session._disputed)
            edge = _edge(_sound_edges(rows, "coda"), (0, 0), at)
            self.assertEqual(edge["verdict"], "true", self.note)
            self.assertIn(f"{z} = Z AY1 R", edge["reading"]["witness"])
            self.assertEqual(edge["compared"]["a"][0]["coda"], ["R"])
            # Every pair over the word is judged under each reading, so its
            # missing records are judged Falses: not reading-dependent.
            domain = next(r for r in rows if r["kind"] == "method_result")["domain"]
            self.assertNotIn("line:0:token:0", domain["reading_dependent_tokens"])
            # With no reading to search, the first reading's False is not
            # certified: undecided, and says why.
            with patch.object(RL, "reading_combos", lambda st, toks, cap: ([], True)):
                _, unsearched, _ = _sound(reading, ["coda"])
            edge = _edge(_sound_edges(unsearched, "coda"), (0, 0), at)
            self.assertEqual((edge["verdict"], edge["undecided_reason"]), ("undecided", "no_reading_combination"))
            self.assertEqual(edge["reading_search"]["state"], "unavailable")

    def unanchored(self):
        """3PO's fixture (#646): the first word's readings share a syllable
        count and disagree on stress, so its knowledge set has no
        last-stressed anchor and no span on the work's reading. Under its
        first whole reading it stresses IY, as the second does, and starts
        with Z, as the third does. -> (words, text, second's coordinate,
        third's coordinate, the first word)."""
        za, ba, zl = self.nonwords(3)
        other = self.words(1, lambda w: _mono(w) and _sounds(w)[1] not in ("IY", "AH"))[0]
        first, second = self.lines(2, _clean_line)
        words = {za: [["Z", "IY1", "T", "AH0"], ["Z", "IY0", "T", "AH1"]],
                 ba: [["B", "IY1", "T", "AH0"]], zl: [["Z", "IY1", "L"]]}
        k = len(second.split())
        return words, f"{za} {other} {first}\n{second} {ba} {zl}", (1, k), (1, k + 1), za, other

    def test_a_word_unanchored_on_the_set_is_discovered_under_its_readings(self):
        words, text, ba, zl, za, other = self.unanchored()
        reading = source(text)
        with _with_words(words):
            session, rows, _ = _sound(reading, ["vowel", "stressed_onset"])
            self.assertIn((0, 0), session._merged)
            self.assertNotIn((0, 0), session._sound_spans("last_stressed", session.stream))
            for key, partner in (("vowel", ba), ("stressed_onset", zl)):
                edge = _edge(_sound_edges(rows, key), (0, 0), partner)
                self.assertEqual(edge["verdict"], "true", key)
                self.assertIn(f"{za} = Z IY1 T AH0", edge["reading"]["witness"])
                # Only the first word is pinned; its partner keeps its own reading.
                self.assertEqual(edge["reading_context"]["type"], "partial")
                result = next(r for r in rows if r["kind"] == "method_result"
                              and r["method_name"] == key + "@v1")
                # Inside the domain, and nothing left reading-dependent: every
                # pair over the word was judged under its readings.
                self.assertIn(("line:0:token:0", "line:%d:token:%d" % partner), _domain_cells(result["domain"]))
                self.assertEqual(result["domain"]["reading_dependent_tokens"], [])
            # The word against the one after it: IY or AH against another
            # vowel under either reading -- judged, and counted False.
            self.assertIsNone(_edge(_sound_edges(rows, "vowel"), (0, 0), (0, 1)), self.note)
            # The discovered cells live in the method's counts, so a
            # restarted traversal keeps them.
            _, resumed, _ = _sound(reading, ["vowel", "stressed_onset"], batch=1, restart=True)
            self.assertEqual(canonical_json(resumed), canonical_json(rows))

    def test_a_domain_names_its_reading_policy(self):
        # A work with sound declarations keeps first-listed readings, so a
        # disputed word's missing record is only its first reading's False:
        # the domain says so, and lists the word, for both namespaces (3PO,
        # #646). Searched, the same word is answered for every reading.
        z, = self.nonwords(1)
        p = self.words(1, _rhotic_variants)[0]
        text, at = self.text(z, p)
        reading = source(text)
        declared = {"sound": {"caesura": {"source": "caller-owned empty map", "positions": {}}}}
        with _with_words({z: [["Z", "AY1", "ER0"], ["Z", "AY1", "R"]]}):
            for declarations, policy, dependent in ((None, "exists_compatible_reading", False),
                                                    (declared, "first_listed_reading", True)):
                with patch("library.analysis.runtime_identity", return_value=_FIXTURE_RUNTIME):
                    _, schema_rows, _ = complete(reading, declarations, ["internal rhyme"])
                    from library.registry import shared_sound_name
                    session = AnalysisSession(reading, declarations, {"layers": ["sound"]},
                        requested_methods=[method_id("shared_sound", shared_sound_name("coda"))])
                rows = []
                while True:
                    last = session.step(256)
                    rows += last["records"]
                    if last["done"]:
                        break
                for row in (schema_rows, list(resolve_detail_records(rows))):
                    domain = next(r for r in row if r["kind"] == "method_result")["domain"]
                    self.assertEqual(domain["reading_policy"], policy, self.note)
                    self.assertEqual("line:0:token:0" in domain["reading_dependent_tokens"], dependent, policy)
                # The hold under the word's second reading exists only when searched.
                held = _edge(_sound_edges(list(resolve_detail_records(rows)), "coda"), (0, 0), at)
                self.assertEqual(held is not None and held["verdict"] == "true", not dependent, self.note)

    def test_inside_the_domain_a_missing_record_is_a_judged_false(self):
        session, rows, last = _sound(source(self.body()), ["vowel"])
        result = next(r for r in rows if r["kind"] == "method_result")
        counts = next(m for m in last["summary"]["methods"] if m["method_id"] == result["method_id"])
        domain = result["domain"]
        self.assertEqual((domain["projection"], domain["ordering"]), ("exact_token_pair", "unordered"))
        self.assertEqual(domain["pair_count"], counts["true"] + counts["false"] + counts["undecided"])
        cells = _domain_cells(domain)
        edges = _sound_edges(rows, "vowel")
        recorded = {(e["a"]["token_ids"][0], e["b"]["token_ids"][0]) for e in edges}
        self.assertLessEqual(recorded, cells)
        # Independently: every unrecorded pair whose vowels are both settled
        # has different vowels, read straight off the work's syllables.
        st = session.stream
        nucleus = {}
        for tok, ids in st.tokens.items():
            anchor = [i for i in ids if st.units[i].syl.prominence == 1]
            nucleus[f"line:{tok[0]}:token:{tok[1]}"] = st.units[anchor[-1]].syl.nucleus if anchor else None
        for a, b in cells - recorded:
            if isinstance(nucleus[a], str) and isinstance(nucleus[b], str):
                self.assertNotEqual(nucleus[a], nucleus[b], (a, b))

    def test_a_restart_from_any_checkpoint_is_identical(self):
        keys = ["vowel", "onset"]
        text = self.body()
        _, whole, _ = _sound(source(text), keys)
        for batch in (1, 7):
            _, resumed, _ = _sound(source(text), keys, batch=batch, restart=True)
            self.assertEqual(canonical_json(resumed), canonical_json(whole), self.note)

    def test_past_the_pair_cap_the_method_is_refused_not_truncated(self):
        with patch.object(AnalysisSession, "SOUND_PAIR_CAP", 10):
            _, rows, last = _sound(source(self.body()), ["vowel"])
        self.assertFalse(_sound_edges(rows, "vowel"))
        result = next(r for r in rows if r["kind"] == "method_result")
        self.assertEqual((result["coverage"], result["domain"]), ("refused", {"projection": "none", "reason": "refused"}))
        self.assertFalse(last["summary"]["coverage"]["certified"])

    def test_the_pair_cap_counts_pairs_over_words_without_a_span(self):
        # 3PO's probe (#637 6534358951): the first fixture word has no span on
        # the work's reading, so its pairs were added after the cap was
        # checked, and a cap of 1 answered over 3 pairs.
        za, ba, zl = self.nonwords(3)
        c, = self.words(1, str.isalpha)
        words = {za: [["Z", "IY1", "T", "AH0"], ["Z", "IY0", "T", "AH1"]],
                 ba: [["B", "IY1", "T", "AH0"]], zl: [["Z", "IY1", "L"]]}
        with _with_words(words), patch.object(AnalysisSession, "SOUND_PAIR_CAP", 1):
            _, rows, _ = _sound(source(f"{za} {ba} {c}"), ["vowel"])
        result = next(r for r in rows if r["kind"] == "method_result")
        self.assertEqual((result["coverage"], result["domain"]), ("refused", {"projection": "none", "reason": "refused"}))
        self.assertFalse(_sound_edges(rows, "vowel"))
        # Exactly at the cap it answers, over all three pairs.
        with _with_words(words), patch.object(AnalysisSession, "SOUND_PAIR_CAP", 3):
            _, rows, _ = _sound(source(f"{za} {ba} {c}"), ["vowel"])
        result = next(r for r in rows if r["kind"] == "method_result")
        self.assertEqual((result["coverage"], result["domain"]["pair_count"]), ("answered", 3))


class DomainOutcomes(Fixtured, unittest.TestCase):
    """`domain.listed_pairs_by_state` (#637, BB8's counts inventory, as 3PO narrowed it in 6545638972): a pair-projecting
    domain carries its listed pairs by state, counted where the verdicts were
    reached, because `counts` counts bucket candidates and disagrees with the
    domain (29 of 40 pair-projecting schemas on this poem). Every count is
    checked against the committed records cell by cell, on a whole run and on
    one restarted from every checkpoint. The poem is four drawn lines, two
    rhyming pairs in two stanzas."""

    SCHEMAS = ["internal rhyme", "cross rhyme", "perfect rhyme", "amphisbaenic rhyme",
               "internal consonance", "alliteration"]

    def pairs(self, n):
        return self.line_pairs(n, "rhyme", lambda l: _calm(l) and _short(l, 5, 8))

    @staticmethod
    def stanzas(two):
        (a, b), (c, d) = two
        return f"{a}\n{b}\n\n{c}\n{d}"

    def body(self):
        return self.stanzas(self.pairs(2))

    def _check(self, rows):
        edges = {}
        for r in rows:
            if r["kind"] == "relation_instance":
                edges.setdefault(r["method_id"], []).append(r)
        seen = 0
        for r in rows:
            if r["kind"] != "method_result":
                continue
            d = r["domain"]
            if d["projection"] != "exact_token_pair":
                self.assertNotIn("listed_pairs_by_state", d)
                continue
            seen += 1
            cells = _domain_cells(d)
            states = {}
            for e in edges.get(r["method_id"], []):
                a, b = e["a"]["token_ids"], e["b"]["token_ids"]
                if len(a) == 1 and len(b) == 1 and a[0] != b[0]:
                    cell = (a[0], b[0])
                    if d["ordering"] == "unordered" and cell not in cells:
                        cell = (b[0], a[0])
                    # A recorded single-token pair is a listed pair.
                    self.assertIn(cell, cells, r["method_id"])
                    # One state per listed pair: true if any record of it
                    # is, else undecided (several spans can name one pair).
                    if states.get(cell) != "true":
                        states[cell] = e["verdict"]
            holds = sum(v == "true" for v in states.values())
            undecided = sum(v == "undecided" for v in states.values())
            o = d["listed_pairs_by_state"]
            self.assertEqual((o["listed"], o["true_pairs"], o["undecided_pairs"]),
                             (len(cells), holds, undecided), r["method_id"])
            self.assertEqual(o["listed"], d["pair_count"])
            unsure = o["reading_dependent_pairs"] or r["coverage"] != "answered"
            self.assertEqual(o["judged_false"], None if unsure else len(cells) - holds - undecided)
            self.assertNotIn("domain_true", r["counts"])
            self.assertNotIn("domain_undecided", r["counts"])
        return seen

    def test_schema_outcomes_match_the_records_cell_by_cell(self):
        # Every drawn poem's counts are checked cell by cell; the first whose
        # cross rhyme shows the defect the field exists for (counts and
        # domain disagree) is the one that must.
        pairs = self.pairs(8)
        for i in range(0, 8, 2):
            _, rows, _ = complete(source(self.stanzas(pairs[i:i + 2])), schemas=self.SCHEMAS)
            self.assertEqual(self._check(rows), len(self.SCHEMAS), self.note)
            cross = next(r for r in rows if r["kind"] == "method_result" and r.get("schema_name") == "cross rhyme")
            if cross["counts"]["candidates"] != cross["domain"]["pair_count"]:
                break
        else:
            self.fail("no drawn poem showed counts and domain disagreeing " + self.note)

    def test_outcomes_survive_a_restart_from_every_checkpoint(self):
        text = self.body()
        _, whole, _ = complete(source(text), schemas=self.SCHEMAS)
        _, resumed, _ = complete(source(text), schemas=self.SCHEMAS, batch=7, restart=True)
        pick = lambda rows: {r["method_id"]: r["domain"].get("listed_pairs_by_state") for r in rows if r["kind"] == "method_result"}
        self.assertEqual(pick(whole), pick(resumed), self.note)

    def test_an_unanswered_method_judges_nothing_false(self):
        # An unread member refuses the method's coverage: a listed pair with
        # no record there was never shown False, so `judged_false` is null
        # while the record counts still stand.
        (a, b), = self.pairs(1)
        unread = self.nonwords(1)[0]
        head, last = a.rsplit(None, 1)
        text = f"{head} {unread} {last}\n{b}"
        _, rows, _ = complete(source(text), schemas=["perfect rhyme", "cross rhyme"])
        results = [r for r in rows if r["kind"] == "method_result"
                   and r["domain"].get("projection") == "exact_token_pair"]
        self.assertTrue(results, self.note)
        for r in results:
            self.assertNotEqual(r["coverage"], "answered", r["method_id"])
            self.assertIsNone(r["domain"]["listed_pairs_by_state"]["judged_false"], r["method_id"])
        self.assertEqual(self._check(rows), len(results))

    def test_several_spans_on_one_pair_count_it_once(self):
        # A merged word is one token whose syllables are each a span, so two
        # candidates can name one word pair: the pair counts once, on a whole
        # run and on one restarted from every checkpoint (3PO, #637 6547517269).
        # Two drawn lines at a time; every draw is checked, and the first
        # where one pair has several spans is the one that must show it.
        names = ["internal rhyme", "internal assonance", "internal consonance"]
        # A merged word whose readings stress different syllables (a noun and
        # a verb, `eighteen`) has a span for each reading's anchor on the same
        # syllables, so two candidates can name one word pair. One such word
        # opens the first line, another closes the second.
        E = _entries()
        stress = lambda r: tuple(i for i, p in enumerate(p for p in r if p[-1].isdigit()) if p[-1] == "1")
        restressed = lambda w: (w.isalpha() and len(E[w]) > 1 and _nsyl(E[w][0]) >= 2
                                and len({_nsyl(r) for r in E[w]}) == 1
                                and len({stress(r) for r in E[w]}) > 1)
        # The pool of such words is small (32 at main's dictionary after
        # #998); take up to 60, as many as it holds.
        for n in (60, 40, 30, 20):
            try:
                words = self.words(n, restressed)
                break
            except CL.PoolTooSmall:
                continue
        around = self.lines(60, _clean_line)
        for i in range(len(words) // 2):
            a, b = words[2 * i:2 * i + 2]
            first, second = around[2 * i:2 * i + 2]
            text = f"{a} {first}\n{second} {b}"
            _, rows, _ = complete(source(text), schemas=names)
            self.assertEqual(self._check(rows), len(names), self.note)
            singles = [r for r in rows if r["kind"] == "relation_instance"
                       and r["schema_name"] == "internal assonance"
                       and len(r["a"]["token_ids"]) == len(r["b"]["token_ids"]) == 1]
            pairs = {(r["a"]["token_ids"][0], r["b"]["token_ids"][0]) for r in singles}
            if len(singles) > len(pairs):
                break
        else:
            self.fail("no drawn pair of lines gave one pair several spans " + self.note)
        _, resumed, _ = complete(source(text), schemas=names, batch=7, restart=True)
        pick = lambda rows: {r["method_id"]: r["domain"].get("listed_pairs_by_state") for r in rows if r["kind"] == "method_result"}
        self.assertEqual(pick(rows), pick(resumed), self.note)

    def test_outcomes_count_distinct_listed_pairs(self):
        out = AnalysisSession._outcomes
        domain = lambda ordering="role_ordered": {
            "projection": "exact_token_pair", "ordering": ordering, "tokens": ["t0", "t1", "t2"],
            "pairs": {"0": [[1, 2]], "1": [[2, 2]]}, "pair_count": 3, "reading_dependent_tokens": []}
        state = lambda d: d["listed_pairs_by_state"]
        # Duplicate notes, and a pair noted both true and undecided: true wins,
        # the populations are disjoint, and the rest is judged False.
        o = state(out(domain(), ([["t0", "t1"], ["t0", "t1"]], [["t0", "t1"], ["t1", "t2"], ["t1", "t2"]])))
        self.assertEqual((o["listed"], o["true_pairs"], o["undecided_pairs"], o["judged_false"]), (3, 1, 1, 1))
        # A replayed note (a restarted traversal) is the same pair again.
        self.assertEqual(state(out(domain(), ([["t0", "t2"]] * 5, [])))["judged_false"], 2)
        # Unordered: either order of a listed pair is that pair.
        o = state(out(domain("unordered"), ([["t1", "t0"], ["t0", "t1"]], [])))
        self.assertEqual((o["true_pairs"], o["judged_false"]), (1, 2))
        # Role-ordered: the reverse of a listed pair is not listed, so the
        # rest is not known to be False.
        o = state(out(domain(), ([["t1", "t0"]], [])))
        self.assertEqual((o["true_pairs"], o["judged_false"]), (0, None))
        # Unanswered, or a reading-dependent pair: no judged False.
        self.assertIsNone(state(out(domain(), ([], []), answered=False))["judged_false"])
        d = domain()
        d["reading_dependent_tokens"] = ["t2"]
        o = state(out(d, ([], [])))
        self.assertEqual((o["reading_dependent_pairs"], o["judged_false"]), (2, None))
        # A domain that projects nothing carries no outcomes.
        self.assertNotIn("listed_pairs_by_state", out({"projection": "none", "reason": "domain_cap"}, ([], [])))

    def test_shared_sound_outcomes_match_the_records(self):
        _, rows, _ = _sound(source(self.body()), ["vowel", "coda", "onset", "stressed_onset"])
        self.assertEqual(self._check(rows), 4, self.note)

    def _terminal_restart(self, requested, extra):
        """An uninterrupted traversal, and one restored from the checkpoint
        taken after each terminal method_result header, and after each of
        its detail parts but the last (3PO, #673): the domain is padded past
        the detail threshold, so the terminal record is emitted in parts and
        a restore must rebuild exactly the record whose header it already
        committed. -> (whole, restored, boundaries)."""
        text = self.body()
        pad = lambda real: lambda self, *a: {**real(self, *a), "pad": "x" * 20000}
        def run(restart):
            committed, cp, session, at, boundaries = [], None, None, False, 0
            for _ in range(20000):
                if session is None or (restart and at):
                    with patch("library.analysis.runtime_identity", return_value=_FIXTURE_RUNTIME):
                        session = AnalysisSession(source(text), None, requested, cp,
                            load_records=lambda mid: (r for r in committed if r.get("method_id") == mid), **extra)
                # One record per step, so a checkpoint falls at every boundary.
                last = session.step(4096, deadline=0)
                tail = last["records"][-1] if last["records"] else None
                at = bool(tail and last["checkpoint"]["emission"] and (
                    (tail["kind"] == "method_result" and "$detail_ref" in tail["domain"])
                    or (tail["kind"] == "detail_part" and tail["parent_id"].startswith("method_result")
                        and tail["part"] + 1 < tail["total"])))
                boundaries += at
                committed.extend(last["records"])
                cp = last["checkpoint"]
                if last["done"]:
                    return list(resolve_detail_records(committed)), last, boundaries
            raise AssertionError("reader traversal did not exhaust")
        with patch.object(AnalysisSession, "_domain", pad(AnalysisSession._domain)), \
                patch.object(AnalysisSession, "_sound_domain", pad(AnalysisSession._sound_domain)):
            return run(False), run(True)

    def _assert_terminal_restart_is_exact(self, whole, restored, expected):
        (rows, last, _), (again, again_last, boundaries) = whole, restored
        self.assertGreater(boundaries, 0, "no checkpoint fell inside a terminal emission")
        self.assertEqual(again, rows)
        self.assertEqual(again_last["summary"], last["summary"])
        self.assertEqual(again_last["checkpoint"]["methods"], last["checkpoint"]["methods"])
        self.assertEqual(self._check(again), expected)
        for m in again_last["checkpoint"]["methods"].values():
            for key in ("domain_true", "domain_undecided", "alt_cells"):
                self.assertNotIn(key, m)

    def test_a_schema_terminal_emission_survives_a_restore_inside_it(self):
        names = ["internal rhyme", "perfect rhyme"]
        whole, restored = self._terminal_restart({"layers": ["sound"], "schemas": names}, {})
        self._assert_terminal_restart_is_exact(whole, restored, len(names))

    def test_a_shared_sound_terminal_emission_survives_a_restore_inside_it(self):
        from library.registry import shared_sound_name
        keys = ["vowel", "coda"]
        mids = [method_id("shared_sound", shared_sound_name(k)) for k in keys]
        whole, restored = self._terminal_restart({"layers": ["sound"]}, {"requested_methods": mids})
        self._assert_terminal_restart_is_exact(whole, restored, len(keys))


if __name__ == "__main__":
    unittest.main()
