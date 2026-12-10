"""Offline report serialization tests using explicit fixture readings, not CMUdict."""
import copy
import dataclasses
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import lyric_harness as LH
from library.contracts import canonical_json
from quality import corpus_lines as CL
from quality import relations as R
from quality import schema_instance_evidence as E
from quality.phonology import Phonology, Syllable
from quality.schema_instance_evidence import from_stream, for_grade, _Serializer


class FixturePhonology(Phonology):
    language = "eng"
    reader_scheme = "v2"
    def tokens_for_line(self, text):
        return tuple(t.text for t in LH.reader_line(text, strip_parens=False, scheme="v2").tokens)
    def syllabify(self, word):
        return [Syllable(text=word, onset=(word[0],), nucleus="a", coda=("t",), prominence=1)]
    def declaration(self):
        return {"language": "eng", "reader_scheme": "v2", "fixture": True, "voices": True}


def _fixture_words():
    """-> ten drawn words for the fixture lines (the owner's ruling of 1 Dec
    2026: no typed lines). Under `FixturePhonology` a word is only a label:
    its first letter is its onset, and every word rhymes on "at". So each
    is three plain letters, as the words typed here before were, and the
    ten first letters differ. The fixture lines then keep every byte length,
    UTF-16 range and onset pattern they had. A word whose first letter is
    already taken is passed over and printed."""
    words, firsts = [], set()
    for row in CL.draw_words(60, "schema_instance_evidence/fixture-words",
                             where=lambda w: len(w) == 3 and w.isascii() and w.isalpha()):
        word = row["word"]
        if word[0] in firsts:
            # To stderr: scripts/test_lyrics_evidence.js parses this module's stdout.
            print(f"passed over (draw seed {CL.seed()}): {word!r}: its first letter is taken",
                  file=sys.stderr)
            continue
        words.append(word)
        firsts.add(word[0])
        if len(words) == 10:
            break
    if len(words) != 10 or any(len(w) != 3 for w in words) or len({w[0] for w in words}) != 10:
        raise CL.PoolTooSmall("schema_instance_evidence/fixture-words: no ten three-letter "
                              f"words with ten first letters in 60 drawn: {words!r}")
    return tuple(words)


#: The drawn fixture words, by role. `scripts/test_lyrics_evidence.js` reads
#: them from the report it generates, so the two never draw apart.
W = _fixture_words()


class EvidenceTests(unittest.TestCase):
    WORDS = W

    def setUp(self):
        self.phon = FixturePhonology()
        self.lines = [f"{W[0]} {W[1]} {W[0]}", W[2]]
        self.stream = R.build_stream(self.lines, self.phon, declaration={"language": "eng"})
    def report(self, **kw):
        return from_stream(self.stream, self.phon, declarations={"voices": True},
                           provenance={"reader_scheme": "v2"}, **kw)
    def test_actual_instances_and_same_line_population(self):
        # Pick the registered pair-local schemas with same-line matches, not a
        # synthesized word-pair or a Cartesian product of a declaration group.
        got = self.report()
        self.assertTrue(got["records"])
        same = [r for r in got["records"] if r["a"]["line_ids"] == r["b"]["line_ids"]]
        self.assertTrue(same)
        for record in got["records"]:
            expected = R.realise(R.REGISTRY[record["schema_name"]], self.stream)
            self.assertTrue(any(list(i.a.idx) == [int(x.split(':')[1]) for x in record['a']['unit_ids']]
                                and list(i.b.idx) == [int(x.split(':')[1]) for x in record['b']['unit_ids']]
                                for i in expected))
        self.assertFalse(got['population']['mandate_satisfaction'])
        self.assertTrue(got['population']['excluded_schemas'])
    def test_multisyllabic_census_nested_phone_and_provider_changes(self):
        from enum import Enum
        from quality.phonology.eng import English
        from quality.quotients import manner

        class Phone(str, Enum):
            T = "T"

        schema = R.REGISTRY["multisyllabic rhyme"]
        lines = [" ".join(W[start:start + 3]) for start in (0, 3, 6)]
        self.phon.quotients = {"manner": manner}
        self.stream = R.build_stream(lines, self.phon, declaration={"language": "eng"})
        for unit, phone in zip(self.stream.units, ("T", "P", "T") * 2 + (Phone.T,) * 3):
            unit.syl.coda = (phone,)
        self.assertIsNone(E._multisyllabic_reads(schema, self.stream))
        options = {"schemas": [schema.name]}
        native = self.report(_fast=False, **options)
        self.assertEqual(self.report(**options), native)

        # Exercise these same structural units through the eligible binder.
        self.stream.phon = English()
        reads = E._multisyllabic_reads(schema, self.stream)
        self.assertIsNotNone(reads)
        native = self.report(_fast=False, **options)
        counts = native["coverage"]["methods"][0]["counts"]
        self.assertGreater(counts["true"], 0)
        self.assertGreater(counts["undecided"], 0)
        self.assertEqual(self.report(**options), native)
        capped = self.report(_fast=False, max_candidates=1, **options)
        self.assertEqual(capped["coverage"]["methods"][0]["reason"], "candidate_limit")
        self.assertEqual(self.report(max_candidates=1, **options), capped)

        rule = schema.channels[1]
        def bind():
            return R._bind_quotient(rule.predicate, self.stream, _census_reads=reads)
        self.assertIs(bind()(("T",), ("T",)).value, True)
        self.assertIsNone(bind()((Phone.T,), ("T",)).value)
        self.assertIsNone(bind()(None, []).value)
        self.assertIs(bind()(("T",), ("P",)).value, True)
        self.stream.phon.quotients["manner"] = lambda value: value
        self.assertIs(bind()(("T",), ("P",)).value, False)
        self.assertEqual(R.realise(schema, self.stream, keep="all", _census_reads=reads),
                         R.realise(schema, self.stream, keep="all"))

    def test_repeated_words_keep_occurrence_coordinates(self):
        serializer = _Serializer(self.stream, self.phon, {"hash": "fixture"})
        first, _ = serializer._token_ranges(0, 0)
        second, _ = serializer._token_ranges(0, 2)
        self.assertEqual(first[0]['utf16_range'], [0, 3])
        self.assertEqual(second[0]['utf16_range'], [8, 11])
    def test_discontinuous_parts_and_utf16(self):
        st = R.build_stream(["😀 There ’s cat"], self.phon, declaration={"language": "eng"})
        serializer = _Serializer(st, self.phon, {"hash": "fixture"})
        parts, normalized = serializer._token_ranges(0, 0)
        self.assertEqual([p['utf16_range'] for p in parts], [[3, 8], [9, 11]])
        self.assertEqual([p['codepoint_range'] for p in normalized['parts']], [[2, 7], [8, 10]])
    def test_cache_hits_do_not_supply_or_mutate_report_endpoints(self):
        first = R.whole_vocabulary_pairs(self.lines, self.phon, schemas=['perfect rhyme'])
        again = R.whole_vocabulary_pairs(self.lines, self.phon, schemas=['perfect rhyme'])
        self.assertEqual(first, again)
        before = copy.deepcopy(R._WVP_MEMO)
        a = self.report(schemas=['perfect rhyme'])
        b = self.report(schemas=['perfect rhyme'])
        self.assertEqual(a, b)
        self.assertEqual(before, R._WVP_MEMO)
        with patch.object(R, 'whole_vocabulary_pairs', side_effect=AssertionError('name cache used')):
            self.assertEqual(a, self.report(schemas=['perfect rhyme']))
    def test_no_candidate_cap_and_the_time_guard_names_what_it_did_not_count(self):
        # 2026-10-27 (end-of-day plan, #519): no type is capped by candidate
        # count; a count that runs out of time names every type it did not
        # reach and says the coverage is incomplete.
        full = self.report()
        self.assertIsNone(full["limits"]["candidates_per_schema"])
        self.assertFalse([m for m in full["coverage"]["methods"]
                          if m.get("reason") == "candidate_limit"])
        ticks = iter([0.0, 0.0] + [10.0] * 1000)
        cut = self.report(time_budget_s=5, clock=lambda: next(ticks))
        methods = cut["coverage"]["methods"]
        self.assertEqual(methods[0]["status"], "answered")
        self.assertTrue(methods[1:])
        self.assertTrue(all(m["status"] == "partial" and m["reason"] == "time_budget"
                            for m in methods[1:]))
        self.assertEqual(cut["coverage"]["status"], "partial")
        self.assertIsNone(cut["coverage"]["total_records"])
        self.assertEqual(cut["limits"]["count_time_budget_s"], 5)
    def test_counts_past_the_old_4096_cap(self):
        # #519 finding a (2026-10-27): the boundary itself. 92 lines give
        # 4,186 line-end pairs (perfect rhyme) and 12,650 token pairs
        # (internal rhyme), both past the 4,096 that capped every type before;
        # uncapped they are counted in full, and an explicit 4,096 still
        # refuses each by name.
        words = list(W)
        lines = [f"{words[i % 10]} {words[(i + 3) % 10]}" for i in range(92)]
        st = R.build_stream(lines, self.phon, declaration={"language": "eng"})
        names = ["internal rhyme", "perfect rhyme"]

        def run(**kw):
            return from_stream(st, self.phon, declarations={"voices": True},
                               provenance={"reader_scheme": "v2"}, schemas=names, **kw)
        full = run()
        totals = {m["schema_name"]: sum(m["counts"].values())
                  for m in full["coverage"]["methods"]}
        self.assertEqual(totals, {"internal rhyme": 12650, "perfect rhyme": 4186})
        self.assertTrue(all(m["status"] in ("answered", "partial")
                            and m.get("reason") != "candidate_limit"
                            for m in full["coverage"]["methods"]))
        self.assertIsNone(full["limits"]["candidates_per_schema"])
        capped = run(max_candidates=4096)
        self.assertEqual([(m["schema_name"], m["status"], m.get("reason"))
                          for m in capped["coverage"]["methods"]],
                         [(n, "partial", "candidate_limit") for n in names])
        self.assertIsNone(capped["coverage"]["total_records"])
        self.assertEqual(capped["limits"]["candidates_per_schema"], 4096)

    def test_the_census_streams_instances_and_holds_none(self):
        # 2026-10-28 (#519, the capacity matrix on #626): the census collected
        # every instance of a type (`keep="all"`) only to count verdicts and
        # serialize a bounded few, and one type's 297,102 instances on a
        # 31-line draft took the grade past its 2 GiB envelope. A `sink`
        # receives exactly what the collected list held, in the same order,
        # and the call accumulates nothing.
        for name in ("internal rhyme", "perfect rhyme", "assonance"):
            listed = R.realise(R.REGISTRY[name], self.stream, keep="all")
            seen = []
            self.assertEqual(R.realise(R.REGISTRY[name], self.stream,
                                       keep="all", sink=seen.append), [])
            self.assertEqual([(i.a.idx, i.b.idx, i.verdict) for i in seen],
                             [(i.a.idx, i.b.idx, i.verdict) for i in listed])
        calls = []
        real = R.realise

        def spy(*args, **kwargs):
            calls.append(kwargs.get("sink"))
            return real(*args, **kwargs)
        with patch.object(R, "realise", spy):
            got = self.report(schemas=["internal rhyme", "perfect rhyme"])
        self.assertTrue(calls and all(callable(c) for c in calls))
        want = {n: len(real(R.REGISTRY[n], self.stream, keep="all"))
                for n in ("internal rhyme", "perfect rhyme")}
        self.assertEqual({m["schema_name"]: sum(m["counts"].values())
                          for m in got["coverage"]["methods"]}, want)

    def test_byte_limit_admits_what_the_collecting_census_admitted(self):
        # #519 6459690813: streaming must not move the byte boundary. Before
        # streaming, a type's complete counts sat in the envelope
        # `_report_bytes` sizes when its records were admitted; they still
        # must. Checked two ways over limits that cut through the records:
        # every admission is sized with the type's FINAL counts present, and
        # the report equals the collecting one (`realise` returning its whole
        # list, no sink), held-instance path and second-pass path alike.
        lines = [f"{W[0]} {W[1]} {W[0]} {W[2]} {W[3]}", f"{W[2]} {W[4]} {W[5]}",
                 f"{W[6]} {W[7]} {W[8]} {W[9]}", W[0]]
        st = R.build_stream(lines, self.phon, declaration={"language": "eng"})
        names = ["assonance", "internal rhyme", "perfect rhyme"]
        real = R.realise

        def run(**kw):
            return from_stream(st, self.phon, declarations={"voices": True},
                               provenance={"reader_scheme": "v2"}, schemas=names, **kw)

        def collecting(schema, stream, *a, sink=None, **kw):
            return real(schema, stream, *a, **kw)
        full = run(max_bytes=1 << 22)
        full_bytes = len(canonical_json(full).encode())
        final = {m["schema_name"]: dict(m["counts"]) for m in full["coverage"]["methods"]}
        seen = []
        size = E._report_bytes

        def spy(result, record_bytes, *fixed):
            m = result["coverage"]["methods"][-1]
            seen.append(m["counts"] == final[m["schema_name"]])
            return size(result, record_bytes, *fixed)
        cuts = sorted({max(1024, full_bytes - 32768 + d) for d in
                       range(-full_bytes // 2, 2048, max(1, full_bytes // 40))})
        omitted = set()
        for cut in [b + 32768 for b in cuts]:
            with patch.object(E, "_report_bytes", spy):
                got = run(max_bytes=cut)
            with patch.object(R, "realise", collecting):
                want = run(max_bytes=cut)
            with patch.object(E, "MAX_PENDING_INSTANCES", 0):
                second = run(max_bytes=cut)
            self.assertEqual(got, want, cut)
            self.assertEqual(second, want, cut)
            omitted.add(got["coverage"]["omitted_records"])
        self.assertTrue(seen and all(seen))
        self.assertGreater(len(omitted), 2, "the limits never cut through the records")

    def test_limits_are_honest(self):
        got = self.report(max_records=0)
        self.assertFalse(got['coverage']['complete'])
        self.assertGreater(got['coverage']['omitted_records'], 0)
        self.assertEqual(got['records'], [])
        limited = self.report(max_candidates=0)
        self.assertFalse(limited['coverage']['complete'])
        self.assertTrue(limited['coverage']['remaining_records_unknown'])
        self.assertIsNone(limited['coverage']['total_records'])
        tiny = self.report(max_bytes=2048)
        self.assertLessEqual(len(canonical_json(tiny).encode()), 2048)
        self.assertFalse(tiny['coverage']['complete'])
    def test_refused_and_unrequested_populations_never_claim_known_zero(self):
        got = self.report()
        self.assertTrue(any(m['status'] == 'refused' for m in got['coverage']['methods']))
        self.assertIsNone(got['coverage']['total_records'])
        self.assertGreater(got['coverage']['observed_records'], 0)
        empty = self.report(schemas=[])
        self.assertEqual(empty['coverage']['status'], 'not_requested')
        self.assertFalse(empty['coverage']['complete'])

    def test_identity_changes_with_text_and_reading_declaration(self):
        a = self.report(schemas=['perfect rhyme'])
        b = from_stream(self.stream, self.phon, declarations={'voices': False},
                        provenance={'reader_scheme': 'v2'}, schemas=['perfect rhyme'])
        self.assertNotEqual(a['identity']['hash'], b['identity']['hash'])
        self.stream = R.build_stream([f'{W[0]} {W[0]} {W[1]}', W[2]], self.phon, declaration={'language': 'eng'})
        self.assertNotEqual(a['identity']['hash'], self.report(schemas=['perfect rhyme'])['identity']['hash'])
    def assert_reference_bytes(self, **kwargs):
        # The pre-optimization check serialized the whole growing result for
        # every candidate. Keep that independent oracle, not a second copy of
        # the arithmetic being tested. All other enumeration behavior is shared.
        # `fixed_bytes` (the constant part of the envelope) is passed through
        # to the optimized arithmetic and ignored by the oracle.
        def previous_size(result, _record_bytes, *_fixed):
            return len(canonical_json(result).encode("utf-8"))
        with patch.object(E, '_report_bytes', side_effect=previous_size):
            expected = self.report(_fast=False, **kwargs)
        measured = []
        optimized_size = E._report_bytes
        def checked_size(result, record_bytes, *fixed):
            got = optimized_size(result, record_bytes, *fixed)
            self.assertEqual(got, previous_size(result, None))
            measured.append(got)
            return got
        with patch.object(E, '_report_bytes', side_effect=checked_size):
            actual = self.report(**kwargs)
        self.assertEqual(canonical_json(actual).encode("utf-8"),
                         canonical_json(expected).encode("utf-8"))
        return actual, measured

    def test_byte_accounting_matches_previous_full_serialization(self):
        self.stream = R.build_stream([f'😀 {W[0]} “{W[1]}” {W[0]}', f'{W[2]} {W[0]}é'], self.phon,
                                     declaration={'language': 'eng'})
        # Real registry instances, refused methods, and candidate exhaustion.
        for limits in ({}, {'max_records': 0}, {'max_records': 1},
                       {'max_records': 2}, {'max_candidates': 0},
                       {'max_candidates': 1}, {'max_bytes': 1024}, {'max_bytes': 2048},
                       {'max_bytes': 36000}, {'schemas': []}):
            with self.subTest(limits=limits):
                self.assert_reference_bytes(**limits)
        # Find exact admission boundaries using the old full-serialization
        # oracle. The limit itself is serialized, so don't assume its digit width.
        for count in (1, 2):
            low, high = 32768, 262144
            while low < high:
                mid = (low + high) // 2
                with patch.object(E, '_report_bytes', side_effect=lambda r, _, *__: len(canonical_json(r).encode('utf-8'))):
                    report = self.report(schemas=['internal rhyme'], max_records=count, max_bytes=mid)
                if len(report['records']) >= count:
                    high = mid
                else:
                    low = mid + 1
            for budget in (low - 1, low, low + 1):
                got, measured = self.assert_reference_bytes(
                    schemas=['internal rhyme'], max_records=count, max_bytes=budget)
                self.assertTrue(measured)
                self.assertEqual(len(got['records']) >= count, budget >= low)

    def test_rejected_record_bytes_do_not_accumulate(self):
        names = sorted(n for n, schema in R.REGISTRY.items()
                       if R.pair_scope_representable(schema))[:2]
        records = [{'verdict': True, 'text': '😀é"\\' * 5000}]
        records += [{'verdict': True, 'text': f'{W[0]} {i}'} for i in range(105)]
        instances = [SimpleNamespace(verdict=True, record=r) for r in records]
        # Reject the large first record, admit later small ones, cross decimal
        # counter boundaries, and update the envelope with a later refusal.
        def realise(schema, *_args, **_kwargs):
            if schema is R.REGISTRY[names[0]]:
                return instances
            return R.Refusal(names[1], 'beat', 'fixture missing beat', missing=('beat',))
        with patch.object(R, 'realise', side_effect=realise), patch.object(
                E._Serializer, '_edge_record', side_effect=lambda inst, _st: copy.deepcopy(inst.record)):
            for budget in (36000, 40000, 262144):
                got, measured = self.assert_reference_bytes(schemas=names, max_bytes=budget)
                self.assertTrue(measured)
                self.assertTrue(got['records'])
                if budget < 262144:
                    self.assertFalse(any(r == records[0] for r in got['records']))
                self.assertEqual(got['coverage']['methods'][-1]['status'], 'refused')
            for limit in (0, 1, 9, 10, 99, 100):
                self.assert_reference_bytes(schemas=names, max_records=limit, max_bytes=40000)
            instances[:1] = [instances[0]] * 105
            got, measured = self.assert_reference_bytes(schemas=names, max_bytes=40000)
            self.assertGreaterEqual(got['coverage']['omitted_records'], 105)
            self.assertTrue(got['records'])
            self.assertGreater(len(measured), 105)

    def test_byte_accounting_does_not_reserialize_admitted_records(self):
        original = E.canonical_json
        full_calls = []
        def tracked(value):
            if isinstance(value, dict) and value.get('records'):
                full_calls.append(len(value['records']))
            return original(value)
        with patch.object(E, 'canonical_json', side_effect=tracked):
            got = self.report(schemas=['internal rhyme'])
        self.assertGreater(len(got['records']), 1)
        self.assertEqual(full_calls, [len(got['records'])],
                         'only the unchanged final full-size guard walks admitted records')

    def test_a_closed_report_rejects_without_building(self):
        # #649 (2026-10-31): a grade built 2,254 records to keep 161. Once the
        # envelope, the held records, their commas and the smallest record
        # (`{}`) pass the byte limit, nothing more can be admitted, so
        # `from_stream` stops building records and replaces a type's second
        # enumeration by the count it would add. Held to the original path
        # (`_fast=False`), byte for byte, at every limit that closes the
        # report part-way, with and without the second enumeration.
        self.stream = R.build_stream([f'{W[0]} {W[1]} {W[0]} {W[2]} {W[3]}', f'{W[2]} {W[0]} {W[1]} {W[5]}',
                                      f'{W[1]} {W[3]} {W[0]} {W[2]}'], self.phon,
                                     declaration={'language': 'eng'})
        built = []
        original = E._Serializer._edge_record
        def counted(serializer, inst, st, *a, **k):
            built.append(inst.schema)
            return original(serializer, inst, st, *a, **k)
        full = self.report(_fast=False)
        self.assertGreater(len(full['records']), 3, 'the fixture must hold records')
        closed_any = False
        for pending in (E.MAX_PENDING_INSTANCES, 0):
            for cut in (1024, 33800, 34500, 36000, 40000, 1 << 22):
                for records in (E.MAX_RECORDS, 2):
                    kw = dict(max_bytes=cut, max_records=records)
                    with self.subTest(pending=pending, **kw), \
                            patch.object(E, 'MAX_PENDING_INSTANCES', pending), \
                            patch.object(E._Serializer, '_edge_record', counted):
                        built.clear()
                        want = self.report(_fast=False, **kw)
                        slow = len(built)
                        built.clear()
                        got = self.report(**kw)
                        self.assertEqual(canonical_json(got).encode('utf-8'),
                                         canonical_json(want).encode('utf-8'))
                        self.assertLessEqual(len(built), slow)
                        closed_any = closed_any or len(built) < slow
        self.assertTrue(closed_any, 'no limit closed the report, so nothing '
                        'above exercised the shortcut')
        # Small records of uneven size, so a later, smaller one fits where a
        # larger one did not: a report closed even a little early would drop
        # one. Swept through the limits where the records stop fitting.
        names = sorted(n for n, schema in R.REGISTRY.items()
                       if R.pair_scope_representable(schema))[:2]
        small = [SimpleNamespace(verdict=True if i % 3 else None,
                                 record={'n': i, 'text': 'x' * (5 + (i * 37) % 61)})
                 for i in range(150)]
        def realise(schema, *_a, sink=None, **_k):
            got = small if schema is R.REGISTRY[names[0]] else small[:40]
            if sink is None:
                return got
            for inst in got:
                sink(inst)
            return []
        with patch.object(R, 'realise', side_effect=realise), patch.object(
                E._Serializer, '_edge_record',
                side_effect=lambda inst, _st: copy.deepcopy(inst.record)):
            open_at = len(canonical_json(self.report(
                schemas=names, max_records=0, _fast=False)).encode('utf-8'))
            dropped = set()
            for cut in range(open_at + 32768 - 100, open_at + 32768 + 2500, 13):
                for pending in (E.MAX_PENDING_INSTANCES, 0):
                    with self.subTest(cut=cut, pending=pending), \
                            patch.object(E, 'MAX_PENDING_INSTANCES', pending):
                        want = self.report(schemas=names, max_bytes=cut, _fast=False)
                        got = self.report(schemas=names, max_bytes=cut)
                        self.assertEqual(canonical_json(got).encode('utf-8'),
                                         canonical_json(want).encode('utf-8'))
                        dropped.add(want['coverage']['omitted_records'])
            self.assertGreater(len(dropped), 20, 'the sweep never cut through '
                               'the small records')

    def test_report_failure_does_not_replace_grade(self):
        with patch('quality.schema_instance_evidence._for_grade', side_effect=ValueError('fixture')):
            got = for_grade(None, self.lines, None)
        self.assertEqual(got['coverage']['status'], 'unavailable')
        self.assertFalse(got['coverage']['complete'])
        self.assertNotIn('hash', got['identity'])

    def test_report_rebuild_uses_grade_basis_without_checkpoint_mutation(self):
        from quality.schemes import Mandate
        from quality.revise import Brief, SlotField
        from quality.floor import Finding
        before = {c: dataclasses.fields(c) for c in (Brief, SlotField, Finding)}
        mandate = Mandate(n_lines=2, groups=((1, 2),), labels=('A',))
        from quality.loop import _menu_encode, _menu_decode
        finding = Finding('FIXTURE', 'note', 'fixture', 'fixture', [1])
        brief = Brief(1, self.lines[0], findings=[finding])
        field = SlotField(None, ('A',), (W[2],), W[0], [], [], False, False)
        checkpoint = {'menus': [brief, field], 'draft': self.lines[:]}
        original = json.dumps(_menu_encode(checkpoint), sort_keys=True)
        rv = SimpleNamespace(_relation_phonology=lambda: self.phon, decl=LH.Declaration())
        got = for_grade(rv, self.lines, mandate, provenance={'reader_scheme': 'v2'})
        self.assertTrue(got['records'])
        self.assertEqual(original, json.dumps(_menu_encode(checkpoint), sort_keys=True))
        self.assertEqual(original, json.dumps(_menu_encode(_menu_decode(json.loads(original))), sort_keys=True))
        self.assertEqual(before, {c: dataclasses.fields(c) for c in before})

    def test_the_census_basis_names_the_scorer_by_its_bytes(self):
        # 2026-11-29, with the comparator fingerprint's deletion. The grade
        # census once put `comparator_fingerprint()` in its basis, inside
        # `for_grade`'s try. Deleting the fingerprint and leaving that call
        # would have turned every grade's census into "unavailable" with no
        # other test red. So: the census is built, its basis no longer
        # carries the fingerprint, and it names the harness and the feature
        # extractor (the two files the fingerprint hashed whole) by their
        # current bytes.
        import hashlib
        from pathlib import Path
        from quality.schemes import Mandate
        mandate = Mandate(n_lines=2, groups=((1, 2),), labels=('A',))
        rv = SimpleNamespace(_relation_phonology=lambda: self.phon, decl=LH.Declaration())
        got = for_grade(rv, self.lines, mandate)
        self.assertNotEqual(got.get('coverage', {}).get('status'), 'unavailable', got.get('coverage'))
        basis = got['identity']['provenance']
        self.assertNotIn('comparator_fingerprint', basis)
        here = Path(__file__).resolve().parent
        for name, path in (('lyric_harness.py', here.parent / 'lyric_harness.py'),
                           ('features.py', here / 'features.py')):
            self.assertEqual(basis['implementation'].get(name),
                             hashlib.sha256(path.read_bytes()).hexdigest(), name)



class DisownedTypesTests(unittest.TestCase):
    """#671 row 7 (BB8 6670984213, under #627 D6): a schema the registry
    disowns is never written onto the writer's pair, selected by its
    `normative` field and never by its name."""

    def test_the_field_selects_the_disowned_rows(self):
        from quality import plan as P
        got = sorted(n for n in R.REGISTRY if R.disowned(n))
        self.assertEqual(got, sorted(n for n, s in R.REGISTRY.items()
                                     if s.normative in ("forbidden", "deprecated")))
        # Today the planner's stricter `== "attested"` selects the same rows.
        self.assertEqual(got, sorted(n for n, s in R.REGISTRY.items()
                                     if s.normative != "attested"))
        self.assertIs(P.DISOWNED_NORMATIVE, R.DISOWNED_NORMATIVE)
        self.assertFalse(R.disowned("RHYME"))
        # The selection reads the field: flip one row and the answer follows.
        name = "perfect rhyme"
        flipped = dataclasses.replace(R.REGISTRY[name], normative="deprecated")
        with patch.dict(R.REGISTRY, {name: flipped}):
            self.assertTrue(R.disowned(name))
            self.assertEqual(LH.relation_label({"RHYME", name}), "RHYME")

    def test_the_relation_label_leaves_disowned_types_out(self):
        # REPINNED 2026-11-22: ~~`"trite rhyme"`~~ left this fixture when
        # the schema came out of the registry (owner's ruling);
        # `homoioteleuton` still carries the disowned case.
        self.assertEqual(LH.relation_label(
            {"relations": frozenset({"RHYME", "perfect rhyme",
                                     "homoioteleuton"})}), "RHYME+perfect rhyme")
        self.assertEqual(LH.relation_label({"homoioteleuton"}), "NO_ATTESTED_RELATION")
        self.assertEqual(LH.relation_label(set()), "NO_RELATION")
        self.assertEqual(LH.relation_label({"relations": frozenset()}), "NO_RELATION")

    def test_the_grade_census_asks_no_disowned_schema(self):
        from quality.schemes import Mandate
        lines = [f"{W[0]} {W[1]} {W[0]}", W[2]]
        phon = FixturePhonology()
        rv = SimpleNamespace(_relation_phonology=lambda: phon, decl=LH.Declaration())
        got = for_grade(rv, lines, Mandate(n_lines=2, groups=((1, 2),), labels=("A",)),
                        provenance={"reader_scheme": "v2"})
        disowned = sorted(n for n in R.REGISTRY if R.disowned(n))
        self.assertTrue(disowned)
        self.assertEqual(sorted(got["population"]["not_requested_schemas"]), disowned)
        self.assertFalse(set(got["population"]["requested_schemas"]) & set(disowned))
        self.assertFalse({r["schema_name"] for r in got["records"]} & set(disowned))


if __name__ == '__main__':
    unittest.main()
