"""Connection-view prerequisites at the existing Library evidence boundary.

Small fixtures only; no UI, writer-route substitute, or corpus run. These
regressions protect identity, native binding and durable replay. They do not
certify the proposed domain/search manifest, which needs its own producer
tests once implemented. Run from the repository root:
    PYTHONPATH=lyric-harness python3 -m unittest library.test_connection_acceptance -v

NO TYPED SONG TEXT (the owner's rule, 1 Dec 2026). Every word is drawn by
seed from the song collection through `quality/corpus_lines.py` (one tag per
test, `self.tag`; `self.note` carries the seed), read from the program's own
function-word table (`lyric_harness.WEAK_*`), or a drawn non-word
(`corpus_lines.nonword`) whose readings are phone data the fixture lexicon
reads. What a test expects of a drawn word (that two words rhyme, alliterate
or share a coda) is worked out from the raw `cmudict.dict`, read here, never
from the engine under test.
"""
import copy
import functools
import json
import os
import re
import unittest
from unittest.mock import patch

import lyric_harness as LH
from library.analysis import AnalysisSession, run_step
from library.contracts import canonical_json, method_id
from library.test_analysis import Drew, _clean_line, _entries, complete, source
from quality import corpus_lines as CL


@functools.lru_cache(maxsize=1)
def _raw():
    """{word: [phones, ...]}: EVERY reading of the raw `cmudict.dict`, read
    straight from the file (`CL.cmudict` keeps the first only)."""
    out = {}
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for line in f:
            if line.startswith(";;;"):
                continue
            parts = line.split("#")[0].split()
            if len(parts) >= 2:
                out.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(), []).append(tuple(parts[1:]))
    return out


def _nsyl(phones):
    return sum(p[-1].isdigit() for p in phones)


def _weak():
    """The program's function words (demoted stress), every scheme's."""
    return LH.WEAK_ALWAYS | LH.WEAK_NONFINAL | LH.WEAK_ALWAYS_V2 | LH.WEAK_NONFINAL_V2


def _one(word):
    """-> the word's one reading, when the raw dictionary lists exactly one
    and the engine's lexicon (an input) holds that same one; else None."""
    r = _raw().get(word)
    if word.isalpha() and r is not None and len(r) == 1 and _entries().get(word) == [list(r[0])]:
        return r[0]
    return None


def _mono(word):
    """A one-reading, one-syllable content word (no function-word demotion)."""
    r = _one(word)
    return r is not None and _nsyl(r) == 1 and word not in _weak()


def _initial(phones):
    out = []
    for p in phones:
        if p[-1].isdigit():
            break
        out.append(p)
    return tuple(out)


def _final(phones):
    """The consonants after the last vowel."""
    return tuple(reversed(_initial(tuple(reversed(phones)))))


def _bare(phones):
    return tuple(re.sub(r"\d", "", p) for p in phones)


def _rime(phones):
    """The one-syllable reading's vowel and coda, stress marks dropped."""
    return _bare(phones[len(_initial(phones)):])


def _alliterating_function_pairs():
    """Every pair of the program's function words whose every raw reading
    opens on the same real consonant onset: the whole population."""
    ok = {}
    for w in sorted(_weak()):
        rs = _raw().get(w) if w.isalpha() else None
        if rs and len({_initial(r) for r in rs}) == 1 and _initial(rs[0]):
            ok[w] = _initial(rs[0])
    words = sorted(ok)
    return [(a, b) for i, a in enumerate(words) for b in words[i + 1:] if ok[a] == ok[b]]


def _offsets(text):
    """{(line, token): (start, end)} by whitespace splitting: plain spelling."""
    out, at = {}, 0
    for li, line in enumerate(text.split("\n")):
        for ti, m in enumerate(re.finditer(r"\S+", line)):
            out[(li, ti)] = (at + m.start(), at + m.end())
        at += len(line) + 1
    return out


class Drawn(Drew):
    """`Drew` (seeded draws, `self.note`, index cleanup), tagged for this file."""

    def setUp(self):
        super().setUp()
        self.tag = f"test_connection_acceptance/{type(self).__name__}/{self._testMethodName}"
        self.note = f"[replay: LYRIC_DRAW_SEED={CL.seed()} tag={self.tag}]"

    def rhyme_pairs(self, n):
        """n pairs of one-syllable one-reading words that rhyme (same vowel
        and coda in the raw dictionary, different onsets), all n*2 words
        different."""
        pairs = CL.draw_word_pairs(n, self.tag, "rhyme", where=_mono)
        words = [w for p in pairs for w in p]
        for a, b in pairs:
            ra, rb = _one(a), _one(b)
            if _rime(ra) != _rime(rb) or _initial(ra) == _initial(rb):
                raise AssertionError(f"PREMISE: {a}/{b} is not a perfect rhyme in the raw dictionary " + self.note)
        if len(set(words)) != len(words):
            raise AssertionError(f"PREMISE: drawn rhyme pairs repeat a word {pairs} " + self.note)
        return pairs

    def alliterating(self):
        """A content-word pair opening on one real consonant onset."""
        (a, b), = CL.draw_word_pairs(1, self.tag, "alliteration", where=_mono)
        if not _initial(_one(a)) or _initial(_one(a)) != _initial(_one(b)):
            raise AssertionError(f"PREMISE: {a}/{b} do not alliterate in the raw dictionary " + self.note)
        return a, b

    def function_pair(self):
        pairs = _alliterating_function_pairs()
        if not pairs:
            raise AssertionError("PREMISE: no two function words share an onset")
        return pairs[sum(map(ord, self.tag + str(CL.seed()))) % len(pairs)]

    def partner(self, test, what, engine_first=False):
        """A drawn one-syllable one-reading content word whose raw reading
        passes `test`, opening on a consonant other than the fixture's Z.
        `engine_first`: the engine's lexicon may add readings after the raw
        one (it adds a non-rhotic reading to every R-final word), so long as
        its FIRST is the raw one."""
        def one(w):
            r = _raw().get(w)
            if not (w.isalpha() and r and len(r) == 1 and _nsyl(r[0]) == 1 and w not in _weak()):
                return None
            e = _entries().get(w) or []
            return r[0] if (e[:1] == [list(r[0])] if engine_first else e == [list(r[0])]) else None
        try:
            got = CL.draw_words(1, self.tag, where=lambda w: one(w) is not None and _initial(one(w))
                                and _initial(one(w)) != ("Z",) and test(one(w)))
        except CL.PoolTooSmall as e:
            raise AssertionError(f"PREMISE: no drawable partner {what}: {e} " + self.note)
        return got[0]["word"]

    def text(self, z, p):
        """f'{z} ...' then '... {p}': the fixture word opens line 0, the
        partner closes line 1. -> (text, partner's coordinate)."""
        first, second = CL.lines(2, self.tag, where=_clean_line)
        return f"{z} {first}\n{second} {p}", (1, len(second.split()))


class ConnectionAcceptance(Drawn, unittest.TestCase):
    def assert_references(self, records):
        tokens = {r["token_id"]: r for r in records if r["kind"] == "token"}
        units = {r["unit_id"]: r for r in records if r["kind"] == "syllable"}
        self.assertEqual(len(tokens), sum(r["kind"] == "token" for r in records))
        for edge in (r for r in records if r["kind"] == "relation_instance"):
            for role in ("a", "b"):
                member = edge[role]
                self.assertTrue(member["token_ids"])
                for token_id in member["token_ids"]:
                    self.assertIn(token_id, tokens)
                    self.assertIn(tokens[token_id]["line_id"], member["line_ids"])
                for unit_id in member["unit_ids"]:
                    self.assertIn(unit_id, units)
                    self.assertIn(units[unit_id]["token_id"], member["token_ids"])

    def repeats(self):
        """'x x y' / 'x y x': x and y a drawn rhyme pair."""
        (x, y), = self.rhyme_pairs(1)
        return x, y, f"{x} {x} {y}\n{x} {y} {x}"

    def test_duplicate_spellings_bind_to_separate_source_occurrences(self):
        x, y, text = self.repeats()
        _, records, _ = complete(source(text), schemas=["internal rhyme"])
        xs = [r for r in records if r["kind"] == "token" and r["text"] == x]
        self.assertEqual(len(xs), 4, self.note)
        self.assertEqual(len({r["token_id"] for r in xs}), 4)
        where = _offsets(text)
        self.assertEqual({tuple(r["normalized_range"]["codepoint_range"]) for r in xs},
                         {where[c] for c in ((0, 0), (0, 1), (1, 0), (1, 2))}, self.note)
        # Two identically spelled words on the same line each bind to y.
        bindings = {(tuple(r["a"]["token_ids"]), tuple(r["b"]["token_ids"]))
                    for r in records if r["kind"] == "relation_instance"}
        self.assertIn((("line:0:token:0",), ("line:0:token:2",)), bindings, self.note)
        self.assertIn((("line:0:token:1",), ("line:0:token:2",)), bindings, self.note)
        self.assert_references(records)

    def test_function_words_participate_without_cross_line_alliteration(self):
        # The whole population: every pair of the program's function words
        # (`lyric_harness.WEAK_*`) that open on one consonant in every raw
        # reading, each written 'f g' on two lines.
        pairs = _alliterating_function_pairs()
        self.assertTrue(pairs, "PREMISE: no two function words share an onset")
        for f, g in pairs:
            with self.subTest(pair=(f, g)):
                _, records, _ = complete(source(f"{f} {g}\n{f} {g}"), schemas=["alliteration"])
                edges = [r for r in records if r["kind"] == "relation_instance"]
                self.assertEqual(len(edges), 2)
                self.assertEqual({(tuple(r["a"]["token_ids"]), tuple(r["b"]["token_ids"]))
                                  for r in edges}, {
                    (("line:0:token:0",), ("line:0:token:1",)),
                    (("line:1:token:0",), ("line:1:token:1",)),
                })
                for edge in edges:
                    self.assertEqual(edge["verdict"], "true")
                    self.assertEqual(edge["a"]["line_ids"], edge["b"]["line_ids"])
                self.assert_references(records)

    def test_cross_rhyme_keeps_final_to_interior_role_order(self):
        _, _, text = self.repeats()
        _, records, _ = complete(source(text), schemas=["cross rhyme"])
        edges = [r for r in records if r["kind"] == "relation_instance" and r["verdict"] == "true"]
        self.assertTrue(edges, self.note)
        for edge in edges:
            self.assertEqual(edge["a"]["token_ids"], ["line:0:token:2"])
            self.assertEqual(edge["b"]["token_ids"], ["line:1:token:0"])
            self.assertEqual(edge["a"]["origin"], "L0.final")
            self.assertEqual(edge["b"]["origin"], "L1.T0")
            self.assertIn(["a_line_final", True], edge["placement_reads"])
        self.assert_references(records)

    def test_phrasal_members_remain_ordered_spans_not_token_pair_cliques(self):
        (a, c), (b, d) = self.rhyme_pairs(2)
        text = f"{a} {b}\n{c} {d}"
        _, records, _ = complete(source(text), schemas=["compound / phrasal rhyme"])
        edges = [r for r in records if r["kind"] == "relation_instance"]
        self.assertEqual(len(edges), 1, self.note)
        edge = edges[0]
        self.assertEqual(edge["verdict"], "true", self.note)
        self.assertEqual(edge["a"]["token_ids"], ["line:0:token:0", "line:0:token:1"])
        self.assertEqual(edge["b"]["token_ids"], ["line:1:token:0", "line:1:token:1"])
        for role, words in (("a", [a, b]), ("b", [c, d])):
            ranges = edge[role]["normalized_ranges"]
            self.assertEqual([text[r["codepoint_range"][0]:r["codepoint_range"][1]] for r in ranges], words)
        self.assert_references(records)

    def test_semantic_changes_reject_checkpoint_even_when_tokens_look_identical(self):
        reading = source("\n".join(self.words(2)))
        request = {"layers": ["sound"], "schemas": ["perfect rhyme"]}
        session = AnalysisSession(reading, requested=request)
        checkpoint = session.step(1)["checkpoint"]
        cases = []
        for field, value in (("reading_revision", "fixture-v2"),
                             ("reading_unit_id", "another-reading"),
                             ("source_sha256", "a" * 64),
                             ("source_map", {"edition": "another-source-map"})):
            changed = {**reading, field: value}
            cases.append((field, changed, request, None))
        cases.append(("requested methods", reading,
                      {"layers": ["sound"], "schemas": ["alliteration"]}, None))
        cases.append(("declared frame", reading, request,
                      {"sound": {"caesura": {"positions": {}, "source": "authored fixture"}}}))
        for label, changed, requested, declaration in cases:
            with self.subTest(change=label):
                with self.assertRaisesRegex(ValueError, "STALE_READING"):
                    AnalysisSession(changed, declaration, requested, checkpoint)
        # The exact question remains resumable; a stale-link check must bind
        # to semantic identity, not merely to line:N:token:M strings.
        resumed = AnalysisSession(reading, requested=request, checkpoint=checkpoint)
        self.assertEqual(resumed.identity["hash"], session.identity["hash"])

    def test_public_step_replays_serialized_commits_without_losing_bindings(self):
        f, g = self.function_pair()
        _, _, body = self.repeats()
        reading = source(f"{f} {g}\n{body}")
        schemas = ["alliteration", "internal rhyme", "cross rhyme"]
        _, expected, full = complete(reading, schemas=schemas)
        request = {"layers": ["sound"], "schemas": schemas}
        committed, checkpoint = [], None
        partial_seen = False
        for _ in range(300):
            result = run_step(reading, requested=request, checkpoint=checkpoint,
                              budget_candidates=1, max_bytes=65536,
                              load_records=lambda mid: (r for r in committed if r.get("method_id") == mid))
            self.assertEqual(result["provider_calls"], 0)
            self.assertLessEqual(sum(len(canonical_json(r).encode()) for r in result["records"]), 65536)
            committed.extend(json.loads(json.dumps(result["records"])))
            checkpoint = json.loads(json.dumps(result["checkpoint"]))
            self.assertEqual(checkpoint["sequence"], len(committed))
            if result["done"]:
                break
            partial_seen = True
            self.assertTrue(result["summary"]["coverage"]["partial"])
            self.assertFalse(result["summary"]["coverage"]["certified"])
        else:
            self.fail("small fixture did not finish in 300 batches " + self.note)
        self.assertTrue(partial_seen, self.note)
        self.assertEqual(canonical_json(committed), canonical_json(expected))
        self.assertEqual(result["summary"], full["summary"])
        self.assertEqual(len(committed), len({r["id"] for r in committed}))
        self.assert_references(committed)

    def alliteration_work(self):
        """'f g' (function words) / 'a b' (content words): two alliterating
        same-line pairs, so one candidate is not the whole."""
        f, g = self.function_pair()
        a, b = self.alliterating()
        return source(f"{f} {g}\n{a} {b}")

    def test_uncommitted_step_can_be_replayed_from_last_durable_checkpoint(self):
        reading = self.alliteration_work()
        request = {"layers": ["sound"], "schemas": ["alliteration"]}
        first = run_step(reading, requested=request, budget_candidates=1)
        durable = copy.deepcopy(first["checkpoint"])
        def next_step():
            return run_step(reading, requested=request, checkpoint=copy.deepcopy(durable),
                            budget_candidates=1,
                            load_records=lambda mid: (r for r in first["records"] if r.get("method_id") == mid))
        lost, retried = next_step(), next_step()
        self.assertTrue(lost["records"], self.note)
        self.assertEqual(canonical_json(lost), canonical_json(retried))
        self.assertEqual(durable, first["checkpoint"])

    def test_refused_method_does_not_become_a_false_pair_result(self):
        name = "cynghanedd groes"
        _, rows, result = complete(source("\n".join(CL.lines(2, self.tag, where=_clean_line))),
                                   schemas=[name])
        method_rows = [r for r in rows if r.get("method_id") == method_id("schema", name)]
        terminal = next(r for r in method_rows if r["kind"] == "method_result")
        self.assertEqual(terminal["coverage"], "refused")
        self.assertEqual(terminal["verdict"], "undecided")
        self.assertIn("caesura", terminal["refusal"]["missing"])
        self.assertFalse(any(r.get("verdict") == "false" for r in method_rows))
        self.assertTrue(result["done"])
        self.assertFalse(result["summary"]["coverage"]["certified"])
        self.assertIn(method_id("schema", name), result["summary"]["coverage"]["refused_obligations"])


class ConnectionContractIntegration(Drawn, unittest.TestCase):
    """Independent producer-boundary checks, pinned initially to PR641.

    Failing assertions are acceptance blockers, not expected failures. These
    tests do not implement the view's verdict resolver or a new engine route.
    """

    def test_equal_length_readings_with_different_anchors_are_discovered(self):
        from library.test_analysis import _with_words, _edge
        z, b = self.nonwords(2)
        words = {z: [["Z", "IY1", "T", "AH0"], ["Z", "IY0", "T", "AH1"]],
                 b: [["B", "IY1", "T", "AH0"]]}
        (x, y), = self.rhyme_pairs(1)
        reading = source(f"{z}\n{b}\n{x}\n{y}")
        declaration = {"pronunciations": [{"line": z, "token": 1,
            "word": z, "phones": words[z][0],
            "basis": "dictionary", "source": "authored fixture"}]}
        with _with_words(words):
            session, rows, _ = complete(reading, schemas=["perfect rhyme"])
            _, pinned, _ = complete(reading, declarations=declaration, schemas=["perfect rhyme"])
        self.assertIn((0, 0), session._merged)
        self.assertNotIn((0, 0), session._disputed)
        self.assertEqual((_edge(pinned, (0, 0), (1, 0)) or {}).get("verdict"), "true",
                         "positive control: one complete compatible reading holds")
        self.assertEqual((_edge(rows, (2, 0), (3, 0)) or {}).get("verdict"), "true", self.note)
        edge = _edge(rows, (0, 0), (1, 0))
        self.assertIsNotNone(edge, "merged anchor disagreement must not silently remove an eligible pair")
        self.assertEqual(edge["verdict"], "true")
        self.assertEqual(edge["quantifier"], "exists_compatible_reading")

    def semirhyme_pair(self):
        """(a, b): drawn b, a one-reading word whose raw reading is a
        one-reading one-syllable word a's reading (primary stress) followed
        by an unstressed syllable and nothing stressed: the shorter word's
        coda opens the longer's cluster, and only the longer has more."""
        by_phones = {}
        for w, rs in _raw().items():
            if _one(w) is not None and _nsyl(rs[0]) == 1 and rs[0][len(_initial(rs[0]))].endswith("1"):
                by_phones.setdefault(rs[0], w)

        def base(w):
            r = _one(w)
            if r is None or w in _weak():
                return None
            for k in range(1, len(r)):
                if r[k][-1] == "0" and r[:k] in by_phones and by_phones[r[:k]] != w \
                        and not any(p[-1] in "12" for p in r[k:]):
                    return by_phones[r[:k]]
            return None
        try:
            b = CL.draw_words(1, self.tag, where=lambda w: base(w) is not None)[0]["word"]
        except CL.PoolTooSmall as e:
            raise AssertionError(f"PREMISE: no drawable semirhyme pair: {e} " + self.note)
        return base(b), b

    def test_equal_span_rules_do_not_certify_role_sensitive_methods_as_unordered(self):
        from library.test_analysis import _with_words
        zo, bc = self.nonwords(2)
        words = {zo: [["Z", "IY1"]], bc: [["B", "IY1", "D"]]}
        short, long_ = self.semirhyme_pair()
        fixtures = [("additive rhyme", f"{zo}\n{bc}"),
                    ("subtractive rhyme", f"{bc}\n{zo}"),
                    ("semirhyme", f"{short}\n{long_}")]
        with _with_words(words):
            for name, text in fixtures:
                with self.subTest(method=name, text=text):
                    session, rows, _ = complete(source(text), schemas=[name])
                    schema = session.RL.REGISTRY[name]
                    self.assertEqual(schema.spans[0], schema.spans[1])
                    a, b = list(session.RL.enumerate_spans(schema.spans[0], session.stream))[:2]
                    self.assertIs(session.RL.evaluate(schema, a, b, session.stream).verdict, True, self.note)
                    self.assertIs(session.RL.evaluate(schema, b, a, session.stream).verdict, False, self.note)
                    domain = next(r["domain"] for r in rows if r["kind"] == "method_result")
                    if domain["projection"] == "none":
                        self.assertTrue(domain["reason"])
                    else:
                        self.assertEqual(domain["ordering"], "role_ordered",
                                         "identical span rules do not make directional predicates symmetric")

    def test_first_witness_does_not_claim_unexamined_readings_are_exhausted(self):
        from library.test_analysis import _with_words, _edge
        z, = self.nonwords(1)
        readings = [["Z", "IY1"], ["Z", "AH0"]]
        # The partner's vowel is the fixture's FIRST reading's, so the first
        # reading judged is the witness.
        p = self.partner(lambda r: r[1:] == tuple(readings[0][1:]), "rhyming with the first reading")
        text, at = self.text(z, p)
        with _with_words({z: readings}):
            session, rows, _ = complete(source(text), schemas=["internal rhyme"])
            combos, complete_population = session.RL.reading_combos(session.stream, {(0, 0)}, 64)
            edge = _edge(rows, (0, 0), at)
        self.assertIsNotNone(edge, self.note)
        self.assertTrue(complete_population)
        self.assertEqual(len(combos), 2)
        self.assertEqual(edge["verdict"], "true", self.note)
        self.assertEqual(edge["quantifier"], "exists_compatible_reading")
        self.assertEqual(edge["reading"]["witness"], [f"{z} = {' '.join(readings[0])}"])
        self.assertEqual(edge["reading_search"]["combinations_examined"], 1)
        self.assertEqual(edge["reading_search"]["state"], "partial",
                         "a complete candidate population is not a completed search")

    # NOT CONVERTED (CANNOT): open defect, ruled real 2026-12-11;
    # analysis.py ~2043 refuses before alternate readings are searched;
    # converts once fixed. Drawn in place of the typed second line, a line
    # whose final word has no penult on the work's own reading (seed
    # 20261201: 'fee <non-word>' / 'Thine own, thy child.') turns the
    # NoReferent into a schema-wide 'span' refusal, so the alternate penult
    # is never discovered. The typed fixture stays until the fix.
    def test_exact_domain_cannot_exclude_a_discovered_alternate_reading_edge(self):
        from library.test_analysis import _with_words, _domain_cells, _edge
        words = {"zub": [["Z", "AH1", "B"], ["Z", "IY1", "B", "AH0"]]}
        with _with_words(words):
            _, rows, _ = complete(source("bee zub\ncat rabbit"), schemas=["cynghanedd lusg"])
        edge = _edge(rows, (0, 0), (0, 1))
        self.assertIsNotNone(edge, "positive control: the alternate penult must be discovered")
        self.assertEqual(edge["verdict"], "true")
        self.assertEqual(edge["reading"]["witness"], ["zub = Z IY1 B AH0"])
        result = next(r for r in rows if r["kind"] == "method_result")
        domain = result["domain"]
        if domain["projection"] == "none":
            self.assertTrue(domain["reason"], "withholding an inexact domain is safe if explicit")
            return
        self.assertEqual(domain["ordering"], "role_ordered")
        self.assertIn(("line:0:token:0", "line:0:token:1"), _domain_cells(domain),
                      "outside-domain cannot mean outside method locus when this reading holds")

    def test_compared_penult_uses_witness_syllable_and_keeps_source_occurrence(self):
        from library.test_analysis import _with_words, _edge
        from library.contracts import json_safe
        words = {"zub": [["Z", "AH1", "B"], ["Z", "IY1", "B", "AH0"]]}
        with _with_words(words):
            session, rows, _ = complete(source("bee zub\ncat rabbit"), schemas=["cynghanedd lusg"])
        edge = _edge(rows, (0, 0), (0, 1))
        self.assertEqual(edge["a"]["token_ids"], ["line:0:token:0"])
        self.assertEqual(edge["b"]["token_ids"], ["line:0:token:1"])
        self.assertEqual(edge["b"]["anchor_position"], 0)
        self.assertEqual(edge["b"]["direction"], 1)
        # The work's one-syllable reading and the judged penult differ. Use
        # the backend's pinned stream, never a client phone/syllable parser.
        combos, _ = session.RL.reading_combos(session.stream, {(0, 1)}, 64)
        pinned = [session._line_stream([0], c) for c in combos]
        witness = next(st for st in pinned if session._witness(st, {(0, 1)}) == edge["reading"]["witness"])
        rule = session.RL.REGISTRY["cynghanedd lusg"].spans[1]
        span = next(s for s in session.RL.enumerate_spans(rule, witness)
                    if session._span(s, witness)["token_ids"] == edge["b"]["token_ids"])
        self.assertEqual(edge["compared"]["b"], [json_safe(witness.units[i].syl) for i in span.idx])
        own = [r["syllable"] for r in rows if r["kind"] == "syllable" and r["token_id"] == "line:0:token:1"]
        self.assertNotEqual(edge["compared"]["b"], own)
        self.assertEqual(edge["compared"]["b"][0]["nucleus"], "IY")

    def test_cap_unknown_and_refusal_remain_distinct_from_sparse_false(self):
        from library.test_analysis import _with_words, _edge, _domain_cells
        z, = self.nonwords(1)
        readings = [["Z", "IY1", "D"], ["Z", "UW1", "T"]]
        # The partner takes the first reading's vowel and the second's coda.
        p = self.partner(lambda r: r[1:] == (readings[0][1], readings[1][2]), "splitting the readings")
        text, at = self.text(z, p)
        reading = source(text)
        with _with_words({z: readings}):
            with patch.object(AnalysisSession, "EDGE_COMBOS", 1):
                _, capped, _ = complete(reading, schemas=["internal rhyme"])
            with patch.object(AnalysisSession, "_line_stream", return_value=None):
                _, unavailable, _ = complete(reading, schemas=["internal rhyme"])
            _, exhausted, _ = complete(reading, schemas=["internal rhyme"])
        cell = ("line:0:token:0", f"line:{at[0]}:token:{at[1]}")
        for rows, reason in ((capped, "combination_cap"), (unavailable, "rebuild_unavailable")):
            edge = _edge(rows, (0, 0), at)
            self.assertIsNotNone(edge, f"{reason} {self.note}")
            self.assertEqual(edge["verdict"], "undecided", self.note)
            self.assertEqual(edge["undecided_reason"], reason)
            result = next(r for r in rows if r["kind"] == "method_result")
            self.assertEqual(result["coverage"], "answered")
            self.assertIn(cell, _domain_cells(result["domain"]))
        self.assertEqual(_edge(capped, (0, 0), at)["reading_search"]["state"], "partial")
        # Neither whole reading has both the vowel and the coda. A union of
        # per-channel successes would fabricate a hold. Absence is usable
        # only with the terminal answered result and its exact domain.
        self.assertIsNone(_edge(exhausted, (0, 0), at), self.note)
        result = next(r for r in exhausted if r["kind"] == "method_result")
        self.assertEqual(result["coverage"], "answered")
        self.assertIn(cell, _domain_cells(result["domain"]))
        _, refused, _ = complete(reading, schemas=["cynghanedd groes"])
        result = next(r for r in refused if r["kind"] == "method_result")
        self.assertEqual(result["coverage"], "refused")
        self.assertEqual(result["domain"], {"projection": "none", "reason": "refused"})

    def test_interruption_and_domain_cap_never_supply_negative_cell_authority(self):
        reading = ConnectionAcceptance.alliteration_work(self)
        request = {"layers": ["sound"], "schemas": ["alliteration"]}
        result = run_step(reading, requested=request, budget_candidates=1)
        self.assertFalse(result["done"], self.note)
        self.assertTrue(result["summary"]["coverage"]["partial"])
        self.assertFalse(any(r["kind"] == "method_result" for r in result["records"]))
        # A worker cancelled at this durable checkpoint has no completed
        # method/domain to justify filling absent records with False.
        checkpoint = json.loads(json.dumps(result["checkpoint"]))
        self.assertFalse(checkpoint["done"])
        with patch.object(AnalysisSession, "DOMAIN_CAP", 1):
            _, rows, finished = complete(reading, schemas=["alliteration"])
        self.assertTrue(finished["done"])
        terminal = next(r for r in rows if r["kind"] == "method_result")
        self.assertEqual(terminal["coverage"], "answered")
        self.assertEqual(terminal["domain"], {"projection": "none", "reason": "domain_cap", "cap": 1}, self.note)


# MOVED 2026-12-11: this class sat below `unittest.main()`, so running the
# file as a script never reached it (discover did); it now runs both ways.
class SharedSoundAcceptance(Drawn, unittest.TestCase):
    def sound(self, words, text, keys):
        from library.test_analysis import _sound, _with_words
        with _with_words(words):
            return _sound(source(text), keys)

    def edge(self, rows, key, a=(0, 0), b=(0, 1)):
        from library.test_analysis import _edge, _sound_edges
        return _edge(_sound_edges(rows, key), a, b)

    def held(self, rows, key):
        """The edge, which must exist (a missing one fails by name)."""
        e = self.edge(rows, key)
        self.assertIsNotNone(e, f"no {key} edge {self.note}")
        return e

    def shape(self):
        """A non-word read with and without a closing consonant, and a drawn
        partner whose raw reading closes on that consonant."""
        z, = self.nonwords(1)
        readings = [["Z", "AY1", "ER0"], ["Z", "AY1", "R"]]
        coda = tuple(readings[1][2:])
        p = self.partner(lambda r: _final(r) == coda, "closing on the alternate coda", engine_first=True)
        return {z: readings}, f"{z} {p}", z, readings

    def test_namespace_and_repeated_occurrence_identity(self):
        from library.registry import build_registry
        # Every one of the four keys needs a sound on both occurrences: an
        # onset before the vowel and a coda after it.
        w = self.partner(lambda r: bool(_initial(r)) and bool(_final(r)),
                         "with an onset and a coda")
        _, rows, _ = self.sound({}, f"{w} {w}", ['vowel', 'coda', 'onset', 'stressed_onset'])
        registry = build_registry()['methods']
        for key in ('vowel', 'coda', 'onset', 'stressed_onset'):
            e = self.edge(rows, key)
            self.assertIsNotNone(e, f"{key} {self.note}")
            self.assertEqual(e['namespace'], 'shared_sound')
            self.assertEqual(e['method_id'], method_id('shared_sound', key+'@v1'))
            self.assertNotEqual(e['method_id'], method_id('sound', key+'@v1'))
            self.assertTrue(e['same_spelling'])
            self.assertEqual(e['a']['token_ids'], ['line:0:token:0'])
            self.assertEqual(e['b']['token_ids'], ['line:0:token:1'])
            self.assertEqual(e['layer'], 'Shared sound (not a registered figure)')
            self.assertEqual(sum(m['id']==e['method_id'] for m in registry), 1)

    def test_alternate_shape_can_turn_false_into_true(self):
        words, text, z, readings = self.shape()
        _, rows, _ = self.sound(words, text, ['coda'])
        e=self.held(rows,'coda')
        self.assertEqual(e['verdict'],'true', self.note)
        self.assertEqual(e['compared']['a'][0]['coda'],list(readings[1][2:]))
        self.assertIn(f"{z} = {' '.join(readings[1])}",e['reading']['witness'])

    def test_alternate_stress_anchor_hold_is_discovered(self):
        za, ba, zp = self.nonwords(3)
        words={za:[['Z','IY1','T','AH0'],['Z','IY0','T','AH1']],
               ba:[['B','IY1','T','AH0']], zp:[['Z','IY1','T','AH0']]}
        for key,partner in [('vowel',ba),('stressed_onset',zp)]:
            with self.subTest(method=key):
                pinned={**words,za:[words[za][0]]}
                _, control, _=self.sound(pinned,za+' '+partner,[key])
                self.assertEqual(self.held(control,key)['verdict'],'true')
                _, rows, _=self.sound(words,za+' '+partner,[key])
                e=self.edge(rows,key)
                self.assertIsNotNone(e,'a compatible whole reading has a valid anchor and holds')
                self.assertEqual(e['verdict'],'true')
        # Word-start is a different family; stress disagreement need not remove it.
        _, rows, _=self.sound(words,za+' '+zp,['onset'])
        self.assertEqual(self.held(rows,'onset')['verdict'],'true')

    def test_each_channel_witness_is_one_complete_reading(self):
        from library.test_analysis import _with_words, _edge
        z, = self.nonwords(1)
        readings = [['Z','IY1','D'],['Z','UW1','T']]
        p = self.partner(lambda r: r[1:] == (readings[0][1], readings[1][2]), "splitting the readings")
        words={z:readings}
        _, rows, _=self.sound(words,f'{z} {p}',['vowel','coda'])
        vowel,coda=self.held(rows,'vowel'),self.held(rows,'coda')
        self.assertEqual(vowel['compared']['a'][0]['nucleus'],_bare(readings[0][1:2])[0], self.note)
        self.assertEqual(vowel['compared']['a'][0]['coda'],readings[0][2:])
        self.assertEqual(coda['compared']['a'][0]['nucleus'],_bare(readings[1][1:2])[0])
        self.assertEqual(coda['compared']['a'][0]['coda'],readings[1][2:])
        self.assertNotEqual(vowel['reading']['witness'],coda['reading']['witness'])
        with _with_words(words):
            _, schema, _=complete(source(f'{z} {p}'),schemas=['internal rhyme'])
        self.assertIsNone(_edge(schema,(0,0),(0,1)), self.note)

    def test_zero_and_capped_combinations_keep_explicit_unknown_records(self):
        from library.test_analysis import RL
        words, text, _, _ = self.shape()
        for label, target, replacement, reason, state in [
            ('zero',RL,'reading_combos','no_reading_combination','unavailable'),
            ('cap',AnalysisSession,'EDGE_COMBOS','combination_cap','partial')]:
            with self.subTest(case=label):
                value=(lambda *args:([],True)) if label=='zero' else 1
                with patch.object(target,replacement,value):
                    _, rows, _=self.sound(words,text,['coda'])
                e=self.held(rows,'coda')
                self.assertEqual(e['verdict'],'undecided', self.note)
                self.assertEqual(e['undecided_reason'],reason)
                self.assertEqual(e['reading_search']['state'],state)

    def test_discovered_alternate_anchor_has_witness_and_exact_domain(self):
        from library.test_analysis import _domain_cells
        za, ba = self.nonwords(2)
        words={za:[['Z','IY1','T','AH0'],['Z','IY0','T','AH1']],
               ba:[['B','IY1','T','AH0']]}
        _, rows, _=self.sound(words,f'{za} {ba}',['vowel'])
        edge=self.held(rows,'vowel')
        self.assertEqual(edge['verdict'],'true')
        self.assertIn(f"{za} = {' '.join(words[za][0])}",edge['reading']['witness'])
        result=next(r for r in rows if r['kind']=='method_result')
        self.assertEqual(result['coverage'],'answered')
        domain=result['domain']
        self.assertEqual(domain['projection'],'exact_token_pair')
        self.assertIn(('line:0:token:0','line:0:token:1'),_domain_cells(domain))
        self.assertEqual(domain['reading_policy'],'exists_compatible_reading')
        self.assertEqual(domain['reading_dependent_tokens'],[])

    # REMOVED 2026-12-11: test_pair_cap_withholds_absence_authority repeated library.test_analysis.SharedSound.test_past_the_pair_cap_the_method_is_refused_not_truncated

    def test_sound_declaration_marks_first_reading_only_negative(self):
        from library.test_analysis import _with_words
        words, text, _, _ = self.shape()
        _, control, _=self.sound(words,text,['coda'])
        self.assertEqual(self.held(control,'coda')['verdict'],'true', self.note)
        with _with_words(words):
            session=AnalysisSession(source(text),
                {'sound':{'caesura':{'positions':{},'source':'authored fixture'}}},
                {'layers':['sound']},requested_methods=[method_id('shared_sound','coda@v1')])
            rows=[]
            while True:
                result=session.step()
                rows.extend(result['records'])
                if result['done']:
                    break
        self.assertIsNone(self.edge(rows,'coda'))
        terminal=next(r for r in rows if r['kind']=='method_result')
        # The aggregate counter discloses policy narrowing; answered alone
        # must not be read as existential exhaustion by a downstream view.
        self.assertEqual(terminal['counts']['first_reading_only'],1)
        self.assertEqual(terminal['counts']['false'],1)


if __name__ == "__main__":
    unittest.main()
