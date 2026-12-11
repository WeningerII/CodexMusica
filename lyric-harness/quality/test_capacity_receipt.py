"""Actual pair-proof controls and strict runtime receipt admission.

The tiny receipt exercises the protocol only; it does not claim to establish
the81-family qualification, which verify_all measures separately.
"""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality import capacity as C
from quality import corpus_lines as CL
from quality.plan import make_plan, PlanRefused
from quality.revise import Reviser
from quality.verify_capacity import verify_witness, main as verify_main


def _attested_pair(reviser):
    """-> (family label, word, word): two words READ from one certified row
    of the committed capacity table, drawn by seed. `verify_all` attested
    every pair of a certified witness clean through the real grader, so any
    two of its words are an attested pair; they are taken from two different
    spelled-rime classes, as a two-class row needs. PREMISE named when no
    certified row gives two such words."""
    import random
    rows = sorted((r for r in C.read_table(C.TABLE_PATH, verify_runtime=False)
                   if r['certified'] and len(r['witness'].split()) >= 2),
                  key=lambda r: r['family'])
    rng = random.Random(f"{CL.seed()}/capacity-receipt/witness")
    rng.shuffle(rows)
    for row in rows:
        words = row['witness'].split()
        rng.shuffle(words)
        for i, a in enumerate(words):
            for b in words[i + 1:]:
                if reviser._spelled_rime(a) != reviser._spelled_rime(b):
                    return row['family'], a, b
    raise AssertionError("PREMISE: no certified row of the committed capacity "
                         "table holds two witness words in different classes")


def _one_reading(reviser, w):
    return len(reviser.lex.pronunciation_variants(w)) == 1


def _refusal_witnesses(reviser):
    """-> {count name: witness string}, one witness per way a pair fails to
    attest, all DRAWN by seed: `banned`, a rhyme pair spelled alike from
    the vowel on (what the grader's same-spelled-ending ban forbids);
    `refused`, a drawn word beside a generated non-word (unreadable, so the
    pair is refused unjudged); `violated`, a pair that shares neither a
    rhyme nor a stressed vowel (the declared RHYME relation fails). Words
    have one reading each, so the answer is not the two-reading effect.
    PREMISE named when a pool gives none."""
    keep = lambda w: w.isalpha() and len(w) >= 3 and _one_reading(reviser, w)  # noqa: E731
    try:
        (ba, bb), = CL.draw_word_pairs(1, "capacity-receipt/banned",
                                       relation="rhyme", like_spelling=True,
                                       where=keep)
        (va, vb), = CL.draw_word_pairs(1, "capacity-receipt/violated",
                                       relation="none", where=keep)
    except (CL.PoolTooSmall, ValueError) as exc:
        raise AssertionError(f"PREMISE: capacity-receipt: a failing pool gave "
                             f"no pair ({exc})") from exc
    return {"banned": f"{ba} {bb}",
            "refused": f"{va} {CL.nonword('capacity-receipt/refused')}",
            "violated": f"{va} {vb}"}


class CapacityReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reviser = Reviser()
        # READ (2026-12-11; was the typed `bone sown`): two words of one
        # certified witness of the committed table, and that row's family.
        fam, a, b = _attested_pair(cls.reviser)
        cls.family_key = tuple(fam.split('-'))
        cls.classes = {cls.reviser._spelled_rime(a): [a],
                       cls.reviser._spelled_rime(b): [b]}
        cls.rows = [{'family': fam, 'relation': 'RHYME', 'words': 2,
                     'classes': 2, 'chain_hi': 2, 'certified': 1, 'chain_lo': 2,
                     'witness': f'{a} {b}', 'examples': f'{a} {b}'}]
        measured = verify_witness(cls.reviser, cls.rows[0])
        cls.receipt = {'version': 1, 'status': 'verified',
                       'scope': 'all_certified_capacity_witnesses', 'relation': 'RHYME',
                       'python': sys.version, 'source_identity': 'source-a', 'table_sha256': 'table-a',
                       'families_total': 1, 'witnesses_required': 1, 'witnesses_verified': 1,
                       'construction_attempt_cap': C.CERTIFY_ATTEMPT_CAP,
                       'summary': json.loads(json.dumps(C.summarize(cls.rows))),
                       'witnesses': [measured]}

    def validate(self, receipt, **overrides):
        args = dict(table_sha256='table-a', source_identity='source-a', python_version=sys.version)
        args.update(overrides)
        return C.validate_receipt(receipt, self.rows, **args)

    def test_actual_pair_measured_and_valid_unit_receipt(self):
        self.assertEqual(self.receipt['witnesses'][0]['pairs_judged'], 1)
        self.assertEqual(self.validate(copy.deepcopy(self.receipt)), self.receipt)

    def test_actual_producer_writes_then_admits_its_json_receipt(self):
        # This is an actual two-word judge and producer/write/read/admission
        # round trip over a deliberately tiny population, not the81-family proof.
        summary = C.summarize(self.rows)
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(C, 'ADOPTED', summary), \
             patch.object(C, 'ADOPTED_MAX_GROUP', 2), \
             patch.object(C, 'CERTIFY_MIN_CLASSES', 2), \
             patch.object(C, 'families', return_value={
                 self.family_key: self.classes}):
            table, receipt = Path(temp, 'table.tsv'), Path(temp, 'receipt.json')
            rows = C.CertifiedRows(C.certification_identity(self.reviser))
            rows.extend(self.rows)
            C.emit_table(rows, str(table))
            argv = ['--table', str(table), '--output', str(receipt), '--workers=1']
            self.assertEqual(verify_main(argv), 0)
            wire = json.loads(receipt.read_text())
            self.assertEqual(wire['summary']['chain_hi_at_least']['2'], 1)
            self.assertEqual(wire['witnesses'][0]['pairs_judged'], 1)
            self.assertEqual(verify_main([*argv, '--check']), 0)
            # --reuse-valid ADMITS the receipt this runtime would admit at boot
            # and does not measure again: the bytes stay, and verify_all is not
            # reached. The same flag over a receipt the runtime would refuse
            # measures, and what it writes is admitted afresh.
            before = receipt.read_bytes()
            import quality.verify_capacity as V
            with patch.object(V, 'verify_all', side_effect=AssertionError('measured a receipt it should have admitted')):
                self.assertEqual(verify_main([*argv, '--reuse-valid']), 0)
            self.assertEqual(receipt.read_bytes(), before)
            for wrong in (True, 1.0):
                changed = copy.deepcopy(wire)
                changed['summary']['chain_hi_at_least']['2'] = wrong
                receipt.write_text(json.dumps(changed))
                self.assertEqual(verify_main([*argv, '--check']), 2)
            self.assertEqual(verify_main([*argv, '--reuse-valid']), 0)
            self.assertEqual(receipt.read_bytes(), before)
            self.assertEqual(verify_main([*argv, '--check']), 0)
            receipt.unlink()
            self.assertEqual(verify_main([*argv, '--reuse-valid']), 0)
            self.assertEqual(receipt.read_bytes(), before)

    def test_wrong_runtime_source_table_and_incomplete_records_refuse(self):
        for overrides in ({'python_version': 'another Python build'},
                          {'source_identity': 'source-b'}, {'table_sha256': 'table-b'}):
            with self.subTest(overrides=overrides), self.assertRaisesRegex(ValueError, 'CAPACITY_UNVERIFIED'):
                self.validate(self.receipt, **overrides)
        for replacement in ([], self.receipt['witnesses'] * 2):
            changed = copy.deepcopy(self.receipt)
            changed['witnesses'] = replacement
            with self.assertRaisesRegex(ValueError, 'CAPACITY_UNVERIFIED'):
                self.validate(changed)
        changed = copy.deepcopy(self.receipt)
        changed['witnesses'][0]['pairs_judged'] = True
        with self.assertRaisesRegex(ValueError, 'CAPACITY_UNVERIFIED'):
            self.validate(changed)

    def test_actual_hidden_ban_refusal_and_wrong_relation_cannot_attest(self):
        # DRAWN (2026-12-11; was hair chair / wind find / bone bin). Each
        # witness fails for its OWN reason, and the refusal's message counts
        # it: the typed `wind find` was banned, not refused, so the refusal
        # case had never been tested.
        for count, words in _refusal_witnesses(self.reviser).items():
            row = dict(self.rows[0], witness=words)
            with self.subTest(count=count, words=words), \
                    self.assertRaisesRegex(ValueError,
                                           rf'CAPACITY_UNVERIFIED.*{count}=1'):
                verify_witness(self.reviser, row)

    def test_boot_admission_identity_is_the_full_reviser_identity(self):
        # The boot check admits the receipt without building a Lexicon
        # (`capacity._identity_reviser`); it must name exactly the identity a
        # default Reviser() does, or a valid receipt would be refused.
        self.assertEqual(C.certification_identity(C._identity_reviser()),
                         C.certification_identity(Reviser()))
        # A Lexicon that gained a supplement would make the two differ.
        self.assertIsNone(getattr(Reviser().lex, 'supplement_path', None))

    def test_missing_receipt_blocks_installed_lookup_not_planning(self):
        # Lookup reads the capacity table and still needs its proof. Planning
        # no longer reads the capacity bound (owner, 2026-09-28: no rhyme-
        # family cap), so it has nothing to prove and plans without it.
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {
                'LYRIC_RELEASE_ASSETS_REQUIRED': '1',
                'LYRIC_CAPACITY_ATTESTATION': str(Path(temp, 'missing.json'))}):
            with self.assertRaisesRegex(ValueError, 'CAPACITY_UNVERIFIED'):
                C.read_table()
            self.assertEqual(make_plan(seed=1, lines=12)['total_lines'], 12)

    def test_changed_adopted_bound_invalidates_admission_and_its_cache(self):
        with tempfile.TemporaryDirectory() as temp:
            receipt = Path(temp, 'receipt.json')
            receipt.write_text(json.dumps({}))
            before = C._proof_epoch(C.TABLE_PATH, receipt)
            with patch.object(C, 'ADOPTED_MAX_GROUP', C.ADOPTED_MAX_GROUP + 1):
                self.assertNotEqual(C._proof_epoch(C.TABLE_PATH, receipt), before)
                with self.assertRaisesRegex(ValueError, 'adopted generator capacity'):
                    C.require_current_proof(receipt_path=str(receipt))


if __name__ == '__main__':
    unittest.main()
