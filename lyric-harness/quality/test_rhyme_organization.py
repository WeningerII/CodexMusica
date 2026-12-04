#!/usr/bin/env python3
"""Exact-orbit, power, refusal, text-path and temporal-consumer regressions."""

import io
import copy
import functools
import itertools
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from dataclasses import replace
from unittest.mock import patch

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import lyric_harness as LH  # noqa: E402
from lyric_harness import Lexicon  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402
from quality.audit_rhyme_organization import gates, synthetic  # noqa: E402
from quality.rhyme_organization import (OrganizationDeclaration, STRATA,  # noqa: E402
                                        WordGraph, analyze_graph, layout,
                                        main, summarize, tail_p)
from quality.time_layer import TimeDeclaration, analyse  # noqa: E402


# THE WORDS AND LINES ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed
# lines). Words are judged on the dictionary (`corpus_lines.cmudict`), never
# on the relation under test; a drawn pair passed over is printed with the
# property of its words that passed it over. A relation holds only when it
# holds under every reading of both words. The lexicon gives accent readings
# per word, not per accent, so a pair that rhymes in every accent can come
# back "cannot tell": measured on main, wait/fate, rose/blows and last/past
# are each RHYME -1 under unanimity. That is an engine fault (the owner
# finding "accent readings leave identity unknown"), and the pass-over below
# routes these checks around it rather than testing it: a word the pair
# checks need is one the lexicon reads one way only (one end reading, and
# not a small word sung weak or stressed). Those are the graph's inputs,
# read before it runs, never its verdict.
@functools.lru_cache(maxsize=1)
def _lexicon():
    return Lexicon()


def _one_reading(word):
    lex = _lexicon()
    return (len(LH.end_word_readings(lex, word)) == 1
            and not LH.weak_token(lex, word, phrase_final=True))


def _one_syllable(word):
    """A dictionary word of one syllable, stressed, that is not a small word
    the lexicon may sing weak inside a line (an unstressed syllable takes no
    grid slot)."""
    phones = CL.cmudict().get(word)
    return (word.isalpha() and bool(phones)
            and [p[-1] for p in phones if p[-1].isdigit()] == ["1"]
            and not LH.weak_token(_lexicon(), word, phrase_final=False))


def _closed(word):
    """A dictionary word of one syllable that ends on a consonant, which the
    lexicon reads one way only."""
    phones = CL.cmudict().get(word)
    return (word.isalpha() and bool(phones)
            and sum(p[-1].isdigit() for p in phones) == 1
            and bool(CL.final_coda(word)) and _one_reading(word))


def _rhyme_pair(tag):
    """-> (a, b): two closed one-syllable words the dictionary rhymes."""
    return CL.draw_word_pairs(1, tag, "rhyme", where=_closed)[0]


_STOP_VOICING = {"P": 0, "T": 0, "K": 0, "B": 1, "D": 1, "G": 1}


def _ends_on_one_stop(word):
    coda = CL.final_coda(word)
    return _closed(word) and len(coda) == 1 and coda[0] in _STOP_VOICING


def _assonance_pair(tag, n=40):
    """-> (a, b): two closed one-syllable words on the same vowel, each
    ending on one stop consonant, the two stops of the same voicing and a
    different place. That is the shape of the pair this test typed before,
    and a safe subset of what the engine holds as assonance. The engine's
    own boundary is wider and is not explained by the final consonants
    alone: of the pairs measured on main it refuses kiss/sing and
    pressed/well outright while holding others with unlike endings. A drawn
    pair whose stops differ in voicing, or are the same stop, is passed
    over."""
    for a, b in CL.draw_word_pairs(n, tag, "assonance", where=_ends_on_one_stop):
        ca, cb = CL.final_coda(a)[0], CL.final_coda(b)[0]
        if ca != cb and _STOP_VOICING[ca] == _STOP_VOICING[cb]:
            return a, b
        why = "the same last stop, so they rhyme" if ca == cb else "last stops of different voicing"
        print(f"passed over (draw seed {CL.seed()}): {(a, b)!r}: {why}")
    raise CL.PoolTooSmall(f"{tag}: no assonance pair on two stops of one voicing in {n}")


def _plain_lines(n, tag, words):
    """-> n drawn plain lines of exactly `words` words, all read by the
    dictionary."""
    return CL.lines(n, tag, CL.filter_from(str(words), plain=True, is_readable=True))


class OrganizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lex = Lexicon()

    def test_exact_joint_orbit_error_control(self):
        # Full product of two S4 orbits, 576 layouts, with paired/dependent
        # edges and ties. For each observed layout enumerate the conditional
        # null appropriate to EACH stratum, not an unconditional surrogate.
        a = np.zeros((8, 8), dtype=np.int8)
        for x, y in ((0, 1), (2, 3), (4, 5), (6, 7), (1, 3), (5, 7)):
            a[x, y] = a[y, x] = 1
        pairs, pools = layout([2] * 4, end_window=1)
        perms = {s: list(itertools.permutations(pools[s])) for s in STRATA}
        hits = Counter()
        for interior, finals in itertools.product(perms["internal"], perms["end"]):
            order = np.arange(8)
            order[pools["internal"]] = interior
            order[pools["end"]] = finals
            ps = []
            for s in STRATA:
                def count(o):
                    return sum(a[o[x], o[y]] for x, y in pairs[s])
                obs = count(order)
                null = []
                for perm in perms[s]:
                    draw = order.copy()
                    draw[pools[s]] = perm
                    null.append(count(draw))
                null.remove(obs)  # tail_p supplies the observed permutation
                p = tail_p(obs, null)
                ps.append(p)
                for alpha in (0.05, 0.2, 0.5):
                    hits[s, alpha] += p <= alpha
            for alpha in (0.05, 0.2, 0.5):
                hits["family", alpha] += min(ps) * len(STRATA) <= alpha
        for (scope, alpha), n in hits.items():
            self.assertLessEqual(n / 576, alpha, (scope, alpha, n))
        self.assertGreater(hits["family", 0.5], 0, "exact check must exercise rejection")

    def test_ties_resolution_and_full_family(self):
        self.assertEqual(tail_p(4, [4] * 999), 1)
        self.assertEqual(tail_p(4, [0] * 999), 0.001)
        d = OrganizationDeclaration()
        row = summarize(4, [0] * 975 + [4] * 24, 10, 0, d)
        self.assertEqual(row["p_adjusted"], 0.05)
        self.assertTrue(row["discovery"])
        self.assertEqual(summarize(0, [0] * 999, 10, 0, d)["status"], "cannot_tell")
        a, lengths = synthetic()
        res = analyze_graph(a, lengths, replace(d, n_perm=38))
        self.assertTrue(all("resolution" in r["refusal"] for r in res["strata"].values()))
        # An empty end stratum must not halve the correction on internal.
        res = analyze_graph(a, [sum(lengths)], d)
        self.assertEqual(res["family_size"], 2)
        self.assertEqual(res["strata"]["end"]["status"], "cannot_tell")

    def test_positive_controls_and_reproducibility(self):
        a, lengths = synthetic()
        first = analyze_graph(a, lengths)
        self.assertEqual(first, analyze_graph(a, lengths))
        self.assertTrue(all(r["discovery"] for r in first["strata"].values()))
        self.assertIsNone(first["certified_positions"])
        self.assertIn("unsupported", first["temporal_inference"])
        # Erase rhyme while preserving all line positions. Form cannot fire.
        no_signal = analyze_graph(np.zeros_like(a), lengths)
        self.assertFalse(no_signal["any_discovery"])
        self.assertTrue(all(r["status"] == "cannot_tell" for r in no_signal["strata"].values()))

    def test_null_preserves_stratum_roles(self):
        a, lengths = synthetic()
        # Alter only final/final edges; the internal result must be identical,
        # under EVERY shuffle and in the observation, not just in direction.
        original = analyze_graph(a, lengths)
        _, pools = layout(lengths)
        a[np.ix_(pools["end"], pools["end"])] = 0
        changed = analyze_graph(a, lengths)
        self.assertEqual(original["strata"]["internal"], changed["strata"]["internal"])
        self.assertFalse(changed["strata"]["end"]["discovery"])

    def test_spacing_search_is_repeated_inside_the_null(self):
        a = np.zeros((6, 6), dtype=np.int8)
        for x, y in ((0, 1), (2, 3), (4, 5)):
            a[x, y] = a[y, x] = 1
        permutations = list(itertools.permutations(range(6)))

        def oracle(order):
            return max(sum(int(a[order[i], order[i + lag]]) for i in range(6 - lag))
                       for lag in range(1, 5))

        values = [oracle(order) for order in permutations]
        expected = sum(v >= values[0] for v in values) / len(values)
        draws = iter(permutations[1:])

        class Exhaustive:
            def shuffle(self, draw):
                draw[:] = next(draws)

        with patch("quality.rhyme_organization.random.Random", return_value=Exhaustive()):
            res = analyze_graph(a, [1] * 6, OrganizationDeclaration(n_perm=719))
        self.assertEqual(res["strata"]["end"]["p"], expected)
        self.assertEqual(res["strata"]["end"]["null_mean"], sum(values[1:]) / 719)
        self.assertEqual(res["strata"]["end"]["p_adjusted"], min(1, 2 * expected))
        self.assertEqual(res["strata"]["end"]["statistic"], "max_edges_at_one_line_distance")

    def test_end_inventory_alone_cannot_be_a_discovery(self):
        a, lengths = synthetic()
        _, pools = layout(lengths)
        a[:] = 0
        a[np.ix_(pools["end"], pools["end"])] = 1
        np.fill_diagonal(a, 0)
        res = analyze_graph(a, lengths)
        self.assertFalse(res["any_discovery"])
        self.assertEqual(res["strata"]["end"]["status"], "cannot_tell")

    def test_unknown_repetition_and_pronunciation_consensus(self):
        graph = WordGraph(self.lex)
        a, b = _rhyme_pair("rhyme_organization/unknown-rhyme")
        other = CL.draw_words(1, "rhyme_organization/unknown-other", where=lambda w: (
            _closed(w) and CL.end_key(w, "rhyme") != CL.end_key(a, "rhyme")))[0]["word"]
        unread = CL.nonword("rhyme_organization/unread")
        self.assertEqual(graph.relation(a, b), 1)
        self.assertEqual(graph.relation(a, a), 0)
        self.assertEqual(graph.relation(unread, a), -1)
        with patch("quality.rhyme_organization.coarse_relation_consensus", return_value=None) as consensus:
            self.assertEqual(graph.relation(CL.nonword("rhyme_organization/unread-a"),
                                            CL.nonword("rhyme_organization/unread-b")), -1)
            consensus.assert_called_once()
        result = graph.analyze([f"{a} {unread} {b}", f"{a} {b} {other}"])
        self.assertEqual(result["line_token_counts"], [3, 3])
        self.assertEqual(result["unreadable_occurrences"], [1])
        self.assertGreater(result["strata"]["internal"]["unresolved_pairs"], 0)
        json.dumps(result)  # the complete declaration must be serializable

    def test_one_edge_carries_every_relation(self):
        # A perfect rhyme is also assonance and consonance: the edge carries
        # all three, and each relation has its own graph. No score threshold
        # decides membership; each relation is judged at its own cut.
        graph = WordGraph(self.lex)
        r1, r2 = _rhyme_pair("rhyme_organization/edge-rhyme")
        s1, s2 = _assonance_pair("rhyme_organization/edge-assonance")
        held, unresolved = graph.relations(r1, r2)
        self.assertTrue({"RHYME", "ASSONANCE", "CONSONANCE"} <= held, (r1, r2, held))
        self.assertNotIn("RHYME", graph.relations(s1, s2)[0])
        self.assertEqual(graph.relation(s1, s2, "ASSONANCE"), 1)
        self.assertEqual(graph.relation(s1, s2, "RHYME"), 0)
        a, _, _ = graph.build([f"{s1} {s2}"], relation="ASSONANCE")
        self.assertEqual(int(a[0, 1]), 1)
        a, _, _ = graph.build([f"{s1} {s2}"], relation="RHYME")
        self.assertEqual(int(a[0, 1]), 0)
        self.assertEqual(graph.relations(r1, r1), (frozenset(), frozenset()))

    def test_validation(self):
        for kw in ({"alpha": True}, {"alpha": float("nan")},
                   {"n_perm": 0}, {"seed": -1}, {"end_window": 0}):
            with self.assertRaises(ValueError):
                OrganizationDeclaration(**kw)
        for matrix, lengths in (([[0, 1], [0, 0]], [2]), ([[0, 2], [2, 0]], [2]),
                                ([[1]], [1]), ([[0]], [0]), ([[0]], [2])):
            with self.assertRaises(ValueError):
                analyze_graph(matrix, lengths)

    def test_acceptance_gates_keep_the_failed_design_failed(self):
        here = os.path.dirname(__file__)
        with open(os.path.join(here, "results", "rhyme_organization_2026-09-15.json")) as f:
            first = json.load(f)
        self.assertEqual(gates(first), ["real-versus-scrambled end organization separation"])
        with open(os.path.join(here, "results", "rhyme_organization_v2_2026-09-15.json")) as f:
            second = json.load(f)
        self.assertEqual(gates(second), [])
        # A receipt cannot pass merely because its stored failures say [].
        for path, value in (
            (("synthetic", 0, "null", "null_excess_tail"), 0.001),
            (("synthetic", 0, "positive", "strata", "internal", "detection_rate"), 0),
            (("corpus", "real", "strata", "end", "detection_rate"), 0.49),
            (("corpus", "scrambled", "null_excess_tail"), 0.001),
            (("replication", "scrambled", "null_excess_tail"), 0.001),
            (("replication", "separation", "p"), 0.02),
        ):
            mutated = copy.deepcopy(second)
            target = mutated
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            self.assertTrue(gates(mutated), path)

    def test_legacy_detected_events_cannot_license_timing(self):
        # Two lines of four drawn one-syllable words, so syllables 0, 4, 8
        # and 12 open the first four lines, as the events below assume.
        words = [w["word"] for w in CL.draw_words(8, "rhyme_organization/legacy",
                                                  where=_one_syllable)]
        lines = [" ".join(words[:4]), " ".join(words[4:])] * 4
        # Force a usable nonsaturated event set past the old detector's
        # sample-size/refusal branches. The new guard must still refuse.
        with patch("quality.time_layer.rhyme_events", return_value={0, 4, 8, 12}):
            result = analyse(self.lex, lines, tdecl=TimeDeclaration(n_perm=39))
        self.assertIsNone(result["p"])
        self.assertEqual(result["refused_by"], "analyse:unsupported_event_inference")
        supplied = analyse(self.lex, lines, events={0, 4, 8, 12},
                           tdecl=TimeDeclaration(n_perm=39))
        self.assertIn("research control", supplied["inference_scope"])
        self.assertIsNotNone(supplied["p"])
        # line_final_control forwards positions, but cannot relabel their origin.
        forwarded = analyse(self.lex, lines, events={0, 4, 8, 12}, legacy_detected=True,
                            tdecl=TimeDeclaration(n_perm=39))
        self.assertIsNone(forwarded["p"])

    def test_cli_refusal_and_single_item_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "lyric.txt")
            with open(path, "w") as out:
                out.write("".join(f"{line}\n" for line in _plain_lines(
                    2, "rhyme_organization/cli", 3)))
            output = io.StringIO()
            with redirect_stdout(output):
                rc = main([path, "--permutations=1"])
            self.assertEqual(rc, 2)
            self.assertFalse(json.loads(output.getvalue())["any_discovery"])
            with open(path, "w") as out:
                one, two = _plain_lines(2, "rhyme_organization/cli-items", 2)
                out.write(f"--- TITLE: One\n{one}\n--- TITLE: Two\n{two}\n")
            p = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__),
                               "rhyme_organization.py"), path], capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertIn("one lyric item", json.loads(p.stdout)["refusal"])


if __name__ == "__main__":
    unittest.main()
